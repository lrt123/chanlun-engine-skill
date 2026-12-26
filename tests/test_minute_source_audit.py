import unittest,sys,struct,tempfile
from datetime import datetime as DT,date,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import minute_source_audit as a
from multi_level_confirm import Bar,session_ends

def b(t,price=10):return Bar(t,price,price+.5,price-.5,price+.1,100)
class SourceAuditTests(unittest.TestCase):
 def test_lc5_price_timestamp_volume(self):
  d=22*2048+730
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/"sh600183.lc5"
   p.write_bytes(struct.pack("<HHfffffII",d,13*60+5,98.3,98.3,97.51,97.84,10.0,3474306997,0))
   x=a.read_lc5(p)[0]
   self.assertEqual(x.ts,DT(2026,7,30,13,5))
   self.assertAlmostEqual(x.low,97.51,places=4)
   self.assertEqual(x.volume,3474306997)
 def test_invalid_partial_native_record(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/"x.lc5"
   p.write_bytes(b"bad")
   with self.assertRaises(ValueError):a.read_lc5(p)
 def test_complete_and_incomplete_aggregation(self):
  ts=session_ends(date(2026,7,30),5)
  bars=[b(t) for t in ts]
  agg,gap=a.aggregate30(bars)
  self.assertEqual(len(agg),8)
  self.assertEqual(gap,[])
  self.assertEqual(agg[0].volume,600)
  agg,gap=a.aggregate30(bars[1:])
  self.assertEqual(len(agg),7)
  self.assertEqual(gap[0]["missing_children"],[ts[0]])
 def test_source_disagreement_not_silently_filled(self):
  t=DT(2026,7,30,13,5)
  z=a.compare([b(t),b(t+timedelta(minutes=5))],[b(t,10.02)])
  self.assertEqual(z["different_ohlc"],1)
  self.assertEqual(z["left_only"],[t+timedelta(minutes=5)])
  self.assertEqual(z["field_mismatch_count"]["close"],1)
 def test_daily_mismatch_and_gaps(self):
  d=date(2026,7,30);end=DT(2026,7,30,15)
  minute=[b(t) for t in session_ends(d,5)]
  self.assertEqual(a.daily_check(minute,[b(end)],DT(2026,7,30),end)["validated"],["2026-07-30"])
  self.assertTrue(a.daily_check(minute,[b(end,11)],DT(2026,7,30),end)["price_conflicts"])
  self.assertTrue(a.daily_check(minute[1:],[b(end)],DT(2026,7,30),end)["missing_or_incomplete"])
if __name__=="__main__":unittest.main()
