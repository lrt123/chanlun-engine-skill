"""Regression checks, no network and no real account data."""
import sys
import unittest
import tempfile
import struct
from datetime import datetime as DT, date, timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import multi_level_confirm as m

def p(t, price=97.51, sure=True, kind="1"):
    return m.Point(DT.fromisoformat(t),True,(kind,),sure,price,None,False)

def bar(t, o=10, h=11, l=9, c=10):
    return m.Bar(t,o,h,l,c,100)

class EvidenceTests(unittest.TestCase):
    def test_exact_constituent_and_price(self):
        a=p("2026-07-30 13:30")
        b=p("2026-07-30 13:05")
        self.assertEqual(m.match_dual(a,[b]),b)
        self.assertIsNone(m.match_dual(a,[p("2026-07-30 11:30")]))
        self.assertIsNone(m.match_dual(a,[p("2026-07-30 13:05",price=97.52)]))
        self.assertIsNone(m.match_dual(a,[p("2026-07-30 13:35")]))
        self.assertIsNone(m.match_dual(a,[p("2026-07-30 13:05",sure=False)]))
        self.assertIsNone(m.match_dual(a,[p("2026-07-30 13:05",kind="1p")]))
        self.assertIsNone(m.match_dual(p("2026-07-30 13:30",sure=False),[b]))
        self.assertIsNone(m.match_dual(a,[]))

    def test_session_grid_and_coverage(self):
        d=date(2026,7,30)
        ends=m.session_ends(d,5)
        self.assertEqual(len(ends),48)
        self.assertEqual(len(m.session_ends(d,30)),8)
        self.assertEqual(str(ends[24].time()),"13:05:00")
        s=m.Stream("5m")
        s.add(bar(ends[0]))
        self.assertTrue(m.complete_prefix(s,{d},ends[0]))
        self.assertFalse(m.complete_prefix(s,{d},ends[1]))
        self.assertFalse(m.complete_prefix(s,{d},ends[-1]))

    def test_ohlc_consistency(self):
        t=DT(2026,7,30,13,30)
        a=bar(t,10,12,8,11)
        children=[bar(t-timedelta(minutes=5),10,12,9,10),bar(t,10,11,8,11)]
        self.assertTrue(m.ohlc_matches(a,children))
        self.assertFalse(m.ohlc_matches(bar(t,10,12,7,11),children))
        self.assertFalse(m.ohlc_matches(a,[]))

    def test_pivot_break_not_hidden_by_close(self):
        s=m.Stream("5m"); a=p("2026-07-30 13:05",price=9)
        s.add(bar(a.pivot,10,11,9,10))
        self.assertTrue(s.live(a))
        s.add(bar(a.pivot+timedelta(minutes=5),10,12,8,11))
        self.assertFalse(s.live(a))

    def test_tdx_etf_thousandth_price_and_unsigned_volume(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"sh588000.day"
            p.write_bytes(struct.pack("<5If2I",20260617,1828,1940,1819,1939,6500000000.0,3474306997,0))
            b=m.parse_rows(p,"day",price_scale=1000)[0]
            self.assertAlmostEqual(b.close,1.939)
            self.assertEqual(b.volume,3474306997)

    def test_prefix_invariance(self):
        days=[date(2026,7,i) for i in (20,21,22,23,24,27,28,29,30,31)]
        rows={k:[] for k in m.LEVELS}
        for i,d in enumerate(days):
            # synthetic, not a stock or a market-performance test
            val=10+(i%4)
            rows["day"].append(bar(DT.combine(d,DT.strptime("15:00","%H:%M").time()),val,val+1,val-1,val))
            for level,size in m.MINUTES.items():
                rows[level].extend(bar(t,val,val+1,val-1,val) for t in m.session_ends(d,size))
        end=DT(2026,7,29,14)
        short={k:[x for x in v if x.ts<=end] for k,v in rows.items()}
        self.assertEqual(m.replay(rows,DT(2026,7,20),end),m.replay(short,DT(2026,7,20),end))

if __name__=="__main__":
    unittest.main()
