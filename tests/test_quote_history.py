import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
import json

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from quote_history import extract, update, fair


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.g=dict(id='1',date='2099-01-02T01:00Z',status='pre',home='SA',away='BOS')
        self.s=dict(event_id='1',date=self.g['date'],home='SAS',away='BOS',
                    captured_at_utc='2026-01-01T00:00Z',provider='test',
                    moneyline=dict(home_decimal=2,away_decimal=2),
                    spread=dict(home_line=0),total=dict(line=215.5))
        self.now=datetime(2026,1,1,1,tzinfo=timezone.utc)

    def test_observed_fixture_and_no_imputation(self):
        r=extract(self.s,self.g,self.now)
        self.assertIsNone(r['fair_over'])
        self.assertEqual(r['home_line'],0)
        self.assertEqual(fair(-110,-110),.5)
        for kwargs in [dict(home='CLE'),dict(date='2099-01-02T02:00Z'),dict(event_id='2'),
                       dict(captured_at_utc='2026-01-01T02:00Z'),dict(total=dict(line=214.25))]:
            self.assertIsNone(extract({**self.s,**kwargs},self.g,self.now))
        self.assertIsNone(extract(self.s,dict(self.g,status='post'),self.now))

    def test_retry_and_changed_quote(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for minute in (0,0,1):
                s=dict(self.s,captured_at_utc=f'2024-01-01T00:0{minute}Z',total=dict(line=210+minute))
                (root/'games.json').write_text(json.dumps(dict(games=[self.g],market_snapshots=[s])))
                update(root)
            records=json.loads((root/'quote-history.json').read_text())['records']
            self.assertEqual([r['total_line'] for r in records],[210,211])
