"""Mobile browser integration on the runner's Chrome using only the checkout."""
import http.server
import functools
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]


class MobileQuoteTests(unittest.TestCase):
    def test_quote_identity_time_and_provider_in_browser_helper(self):
        subprocess.run(['node','-e',"""
const {lineStudy,quoteSeries}=require('./platform.js');
const a=require('node:assert/strict');
const game={id:1,home:'GSW',away:'CLE',date:'2027-01-02T00:00Z'};
const quote={event_id:'1',home:'GS',away:'CLE',date:game.date,home_decimal:2,
 away_decimal:2,home_line:0,total_line:225.5,provider:'A',captured_at_utc:'2027-01-01T16:00Z'};
const old={...quote,captured_at_utc:'2027-01-01T15:00Z'};
const series=quoteSeries(game,[quote,old,{...quote,away:'NYK'},{...quote,event_id:'2'},
 {...quote,captured_at_utc:'2027-01-01T18:00Z'}, {...old,provider:'B'},
 {...quote,home_line:null}],Date.parse('2027-01-01T17:00Z'));
a.deepEqual(series,[old,quote]);
a.equal(quoteSeries(game,[{...old,provider:'DraftKings'},{...quote,provider:'Draft Kings'}],
 Date.parse('2027-01-01T17:00Z')).length,2);
const row={...quote,market_kind:'spread',market:{...quote,home_line:1.5},frozen_at_utc:'2027-01-01T17:00Z',
 settlement:{actual_margin:-2,observed_at_utc:'2027-01-02T05:00Z'}};
a.deepEqual(lineStudy([row,row,{...row,event_id:'3',market:{...row.market,home_line:-1.5}},
 {...row,market_kind:'total'},{...row,event_id:'2',frozen_at_utc:row.date}]),
 [{size:1.5,n:2,win:1,cover:1,push:0}]);
a.deepEqual(lineStudy([row,{...row,away:'BOS'}]),[]);
"""],cwd=ROOT,check=True)

    @unittest.skipUnless(shutil.which('google-chrome'),'Chrome runner required')
    def test_mobile_apex(self):
        handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(ROOT))
        with http.server.ThreadingHTTPServer(('127.0.0.1',0),handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with tempfile.TemporaryDirectory() as temp:
                    response=subprocess.run(['google-chrome','--headless','--disable-gpu',
                        '--disable-background-networking','--disable-dev-shm-usage',
                        '--window-size=390,844','--virtual-time-budget=10000','--dump-dom',
                        '--user-data-dir='+temp,
                        f'http://127.0.0.1:{server.server_port}/index.html?model=apex'],
                        capture_output=True,timeout=60,text=True)
                    self.assertEqual(response.returncode,0,response.stderr[-800:])
                    doc=BeautifulSoup(response.stdout,'html.parser')
                    panel=doc.select_one('#apex-summary')
                    self.assertTrue(panel and not panel.has_attr('hidden'))
                    self.assertIn('可評估獨贏',panel.get_text())
                    self.assertTrue(panel.select_one('a')['href'].endswith('/APEX.md'))
            finally:
                server.shutdown()
                thread.join()
