"""Offline nested bridge tests; no market data, no orders."""
import sys,unittest
from datetime import datetime as DT,date,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import multi_level_confirm as m
import nested_bridge as n

def bar(t,lo=9):
    return m.Bar(DT.fromisoformat(t) if isinstance(t,str) else t,10,11,lo,10,100)

def point(t,kind="1",sure=True,price=9):
    return m.Point(DT.fromisoformat(t),True,(kind,),sure,price,None,False)

class NestedTests(unittest.TestCase):
    def test_fine_child_must_match_both_parents_and_live(self):
        p=point("2026-07-30 13:30")
        b30=bar(p.pivot); b5=bar("2026-07-30 13:05");b1=bar("2026-07-30 13:04")
        short=[(b5.ts,9,.7)]; fine=[(b1.ts,9,2)]
        args=(short,fine,{b5.ts:b5},{b1.ts:b1},{b30.ts:b30},lambda t,v:True)
        self.assertIsNotNone(n.candidate_join(p,*args))
        self.assertIsNone(n.candidate_join(point("2026-07-30 13:30",kind="1p"),*args))
        self.assertIsNone(n.candidate_join(point("2026-07-30 13:30",sure=False),*args))
        self.assertIsNone(n.candidate_join(p,short,[(b1.ts,9,0)],*args[2:]))
        self.assertIsNone(n.candidate_join(p,short,[(b1.ts,9.1,2)],*args[2:]))
        self.assertIsNone(n.candidate_join(p,*args[:-1],lambda t,v:False))
        wrong=bar("2026-07-30 13:06")
        self.assertIsNone(n.candidate_join(p,short,[(wrong.ts,9,2)],{b5.ts:b5},{wrong.ts:wrong},{b30.ts:b30},lambda t,v:True))

    def test_missing_or_conflicting_child(self):
        parent=bar("2026-07-30 13:05")
        seq=[bar(parent.ts-timedelta(minutes=i)) for i in range(4,-1,-1)]
        idx={b.ts:b for b in seq}
        self.assertTrue(n.parent_children_agree(parent,idx,{}))
        idx.pop(seq[0].ts)
        self.assertFalse(n.parent_children_agree(parent,idx,{}))
        idx[seq[0].ts]=bar(seq[0].ts,lo=8)
        self.assertFalse(n.parent_children_agree(parent,idx,{}))

    def test_prefix_and_auction(self):
        d=date(2026,7,30)
        m1=[bar(t) for t in m.session_ends(d,1)]
        m5=[bar(t) for t in m.session_ends(d,5)]
        daily=[bar(m.session_ends(d,5)[-1])]
        start=DT(2026,7,30); end=DT(2026,7,30,14)
        a=n.replay_nested(daily,m5,m1,start,end,"derived_5m")
        b=n.replay_nested([], [x for x in m5 if x.ts<=end],
                          [x for x in m1 if x.ts<=end],start,end,"derived_5m")
        self.assertEqual(a,b)
        self.assertTrue(a["complete_prefix_at_end"])
        bad=n.replay_nested(daily,m5,m1[:8]+m1[9:],start,end,"derived_5m")
        self.assertFalse(bad["complete_prefix_at_end"])
        self.assertTrue(bad["price_or_child_conflicts"])
        auction=bar("2026-07-30 09:30",lo=8)
        bad=n.replay_nested(daily,m5,[auction]+m1,start,end,"independent_5m")
        self.assertFalse(bad["complete_prefix_at_end"])

if __name__=="__main__": unittest.main()