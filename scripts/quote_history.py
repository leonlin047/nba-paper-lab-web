"""Timestamped observations only. No rewrites of predictions or ledger entries."""
from datetime import datetime, timezone, timedelta
import json
import math
from pathlib import Path
import sys
from zoneinfo import ZoneInfo
from analyst_factors import when
from collect_scoreboard import ESPN, get
from result_ledger import same_event, write
from espn_odds import compact_market, validate_quote
from market_model import build_market, american_to_decimal, no_vig_probabilities


def fair(a, b):
    result = no_vig_probabilities(american_to_decimal(a), american_to_decimal(b))
    return result['home'] if result else None


def extract(snapshot, game, now):
    at, tip = when(snapshot.get('captured_at_utc')), when(game.get('date'))
    if not at or not tip or not at <= now < tip or game.get('status') != 'pre':
        return None
    if not same_event(snapshot,game) or not snapshot.get('provider'):
        return None
    ml = snapshot.get('moneyline') or {}
    home,away = ml.get('home_decimal'),ml.get('away_decimal')
    spread = (snapshot.get('spread') or {}).get('home_line')
    total = (snapshot.get('total') or {}).get('line')
    if any(type(x) not in (float,int) or not math.isfinite(x) for x in [home,away,spread,total]):
        return None
    if (not no_vig_probabilities(home,away) or abs(spread)>70 or not 100<=total<=350
            or (spread*2)%1 or (total*2)%1):
        return None
    p = snapshot.get('observed_prices') or {}
    return dict(event_id=str(game['id']),date=game['date'],home=game['home'],away=game['away'],
                provider=snapshot['provider'],captured_at_utc=at.isoformat(),
                home_decimal=home,away_decimal=away,home_line=spread,total_line=total,
                fair_home=no_vig_probabilities(home,away)['home'],
                fair_cover=fair(p.get('spread_home_american'),p.get('spread_away_american')),
                fair_over=fair(p.get('total_over_american'),p.get('total_under_american')))


def live(raw):
    for event in raw.get('events',[]):
        if event.get('status',{}).get('type',{}).get('state')!='pre':
            continue
        comp=event['competitions'][0]
        teams={r['homeAway']:r['team']['abbreviation'] for r in comp['competitors']}
        game=dict(id=str(event['id']), date=event['date'],home=teams['home'],away=teams['away'])
        for item in comp.get('odds') or []:
            stamp=datetime.now(timezone.utc).isoformat()
            q=compact_market(item,game['id'],stamp,'ESPN scoreboard embedded odds')
            if not q:
                continue
            s=build_market(validate_quote(q,game['home'],game['away']),game,None)
            s['observed_prices']=dict(spread_home_american=q['home_spread_american'],
                                      spread_away_american=q['away_spread_american'],
                                      total_over_american=q['over_american'],total_under_american=q['under_american'])
            yield s


def update(root, refresh=False):
    path=root/'quote-history.json'
    doc=json.loads(path.read_text()) if path.exists() else {'schema_version':1,'records':[]}
    if doc.get('schema_version')!=1 or not isinstance(doc['records'],list):
        raise ValueError('invalid history')
    source=json.loads((root/'games.json').read_text())
    games={str(g['id']):g for g in source['games']}
    snapshots=list(source.get('market_snapshots') or [])
    if refresh:
        start=datetime.now(timezone.utc)
        dates={tip.astimezone(ZoneInfo('America/New_York')).strftime('%Y%m%d')
               for g in games.values() if g.get('status')=='pre' and (tip:=when(g['date']))
               and start<tip<start+timedelta(hours=24)}
        for date in sorted(dates)[:2]:
            try:
                snapshots.extend(live(get(ESPN+'?dates='+date+'&limit=100')))
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
                print('Incomplete quote feed. Retaining verified observations.')
    now=datetime.now(timezone.utc)
    seen={(r['event_id'],r['provider'],r['captured_at_utc']) for r in doc['records']}
    for s in snapshots:
        g=games.get(str(s.get('event_id')))
        if not g:
            continue
        r=extract(s,g,now)
        if not r:
            continue
        key=r['event_id'],r['provider'],r['captured_at_utc']
        if key not in seen:
            doc['records'].append(r)
            seen.add(key)
    # Git commits retain past snapshots. Bound mobile data on the active site.
    doc['records']=[r for r in doc['records'] if when(r['date'])>=now-timedelta(days=10)]
    doc['rights_status']='review'
    write(path,doc)


if __name__=='__main__':
    update(Path('data'), '--refresh' in sys.argv)
