"""Opt-in nested 30m / 5m / 1m research evidence. Not an order signal.

A confirmed 30m ordinary B1 may have only a short, centre-less 5m down
segment. Require the same 5m endpoint to be a sure hidden 1p with
divergence under the unchanged engine threshold, then independently
require a completed 1m down segment with an ordinary B1 and centre(s).
Never relabel that 5m segment as an ordinary B1 or change daily classes.
"""
from __future__ import annotations
import argparse, csv, json, hashlib
from collections import defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path
import multi_level_confirm as m
from minute_source_audit import aggregate30, read_source

class MinuteStream(m.Stream):
    def __init__(self):
        super().__init__("5m", kl_type=m.KL_TYPE.K_1M)
        self.level = "1m"

def read_minutes(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows=[m.Bar(datetime.fromisoformat(r["timestamp"]),
                    *(float(r[k]) for k in ("open","high","low","close")),
                    float(r.get("volume") or 0)) for r in csv.DictReader(f)]
    if not rows or any(a.ts>=b.ts for a,b in zip(rows,rows[1:])):
        raise ValueError("1m timestamps must be strictly increasing")
    for b in rows:
        if b.ts.tzinfo or (b.ts.time()!=time(9,30) and b.ts not in m.session_ends(b.ts.date(),1)):
            raise ValueError(f"invalid 1m end: {b.ts}")
    return rows

def contains(parent, child, minutes):
    return (parent.ts-timedelta(minutes=minutes)<child.ts<=parent.ts
            and abs(parent.low-child.low)<=m.PRICE_EPS)

def hidden_short_points(stream):
    """Current engine candidates screened out only from ordinary B1.
    Check the existing 1p feature and segment identity rather than label alone."""
    out=[]
    cfg=stream.kl.bs_point_lst.config.GetBSConfig(True)
    for p in stream.kl.bs_point_lst.bsp1_list:
        bi=p.bi
        seg=bi.parent_seg
        ratio=dict(p.features.items()).get("divergence_rate")
        if (p.is_buy and "1p" in {x.value for x in p.type}
            and bi.is_sure and seg is not None and seg.is_down()
            and seg.end_bi.idx==bi.idx and seg.get_multi_bi_zs_cnt()==0
            and ratio is not None and 0<=ratio<=cfg.divergence_rate):
            ts=m.stamp(p.klu.time)
            if ts in stream.points and "1" in stream.points[ts].types: continue
            out.append((ts,float(bi.get_end_val()),float(ratio)))
    return out

def completed_1m_points(stream):
    for p in stream.kl.bs_point_lst.getSortedBspList():
        bi=p.bi; seg=bi.parent_seg
        if (p.is_buy and "1" in {x.value for x in p.type} and bi.is_sure
            and seg is not None and seg.is_down() and seg.is_sure
            and seg.end_bi.idx==bi.idx and seg.get_multi_bi_zs_cnt()>=1):
            yield m.stamp(p.klu.time),float(bi.get_end_val()),seg.get_multi_bi_zs_cnt()

def children_1m(parent, index, auction):
    times=[parent.ts-timedelta(minutes=i) for i in range(4,-1,-1)]
    children=[index.get(t) for t in times]
    if any(b is None for b in children): return []
    if parent.ts.time()==time(9,35) and parent.ts.date() in auction:
        children.insert(0,auction[parent.ts.date()])
    return children

def parent_children_agree(parent,index,auction):
    ch=children_1m(parent,index,auction)
    return bool(ch and m.ohlc_matches(parent,ch))

def candidate_join(p30, short, fine, by5, by1, by30, live):
    """Only nested constituent bars, same low, and no known break."""
    parent=by30.get(p30.pivot)
    if not parent or "1" not in p30.types or not p30.sure or not live(p30.pivot,p30.price):return None
    for t5,price5,ratio in short:
        b5=by5.get(t5)
        if not b5 or abs(price5-p30.price)>m.PRICE_EPS or not contains(parent,b5,30):continue
        for t1,price1,zones in fine:
            b1=by1.get(t1)
            if (b1 and zones>=1 and abs(price1-price5)<=m.PRICE_EPS
                and contains(b5,b1,5) and live(t1,price1)):
                return {"pivot_30m":p30.pivot,"pivot_5m":t5,"pivot_1m":t1,
                        "price":price1,"m5_divergence_ratio":ratio,"m1_centres":zones}
    return None

def replay_nested(daily,m5,m1,start,end,provenance):
    # Always cut inputs at observation boundary, and derive closed 30m from 5m.
    daily=[b for b in daily if b.ts<=end]
    m5=[b for b in m5 if b.ts<=end]; m1=[b for b in m1 if b.ts<=end]
    m30,_=aggregate30(m5)
    if not m1 or not m5: return {"events":[],"reason":"missing_minute_data"}
    s1,s5,s30,sd=MinuteStream(),m.Stream("5m"),m.Stream("30m"),m.Stream("day")
    first=m1[0].ts.date()
    if m1[0].ts.time() not in (time(9,30),time(9,31)):
        return {"events":[],"reason":"partial_first_1m_day"}
    # 1m should start inside the 5m history, not before it. No missing days.
    if first<m5[0].ts.date():return {"events":[],"reason":"1m_before_5m_history"}
    timeline=defaultdict(dict); auction={}
    for level,seq in (("1m",m1),("5m",m5),("30m",m30),("day",daily)):
        for b in seq:
            if level=="1m" and b.ts.time()==time(9,30):
                auction[b.ts.date()]=b
            else:timeline[b.ts][level]=b
    events=[]; previous={}; prior_daily={}; conflicts=[]; daily_conflicts=[]; seen1={}; seen5={}
    checked=0; coverage=False
    def live(ts,price):
        return not any(b.low<price-m.PRICE_EPS for b in reversed(s1.bars) if b.ts>ts)
    for clock,batch in sorted(timeline.items()):
        for lev,stream in (("1m",s1),("5m",s5),("30m",s30),("day",sd)):
            if lev in batch:stream.add(batch[lev])
        # Only consult the optional auction at or after the first 5m close.
        if "5m" in batch and clock.date()>=first:
            checked+=1
            if not parent_children_agree(batch["5m"],s1.by_time,auction): conflicts.append(clock)
        if "day" in batch and m5[0].ts.date()<=clock.date():
            if not m.ohlc_matches(batch["day"],s5.by_day[clock.date()]):daily_conflicts.append(clock)
        if clock<start or (clock not in m.session_ends(clock.date(),5) and "day" not in batch):continue
        # Evidence is first published at a closed 5m boundary, when all
        # constituents have been reconciled. 30m and day may be older.
        known=set(sd.by_day)|set(s5.by_day)|set(s1.by_day)|set(s30.by_day)
        known1={d for d in known if first<=d<=clock.date()}
        coverage=(bool(s1.bars) and not conflicts and not daily_conflicts
                  and m.complete_prefix(s5,known,clock)
                  and m.complete_prefix(s30,known,clock)
                  and all(t in s1.by_time for d in known1
                          for t in m.session_ends(d,1) if t<=clock))
        current={}
        if coverage:
            short=hidden_short_points(s5); fine=list(completed_1m_points(s1))
            seen5={t:seen5.get(t,clock) for t,_,_ in short}
            seen1={t:seen1.get(t,clock) for t,_,_ in fine}
            for p in s30.points.values():
                if p.pivot<start or not s30.live(p):continue
                q=candidate_join(p,short,fine,s5.by_time,s1.by_time,s30.by_time,live)
                if not q:continue
                if (sum(b.ts<=q["pivot_1m"] for b in s1.bars)<m.MIN_WARMUP
                    or sum(b.ts<=q["pivot_5m"] for b in s5.bars)<m.MIN_WARMUP
                    or sum(b.ts<=q["pivot_30m"] for b in s30.bars)<m.MIN_WARMUP):continue
                current[p.pivot]=dict(q,known_1m=seen1[q["pivot_1m"]],
                                      known_5m=seen5[q["pivot_5m"]],
                                      known_30m=s30.since[p.pivot],provenance=provenance)
        if not coverage: seen1={};seen5={}
        for k,v in current.items():
            if previous.get(k)!=v: events.append(dict(kind="nested_intraday",state="observed",observed_at=clock,**v))
        for k,v in previous.items():
            if k not in current:events.append(dict(kind="nested_intraday",state="withdrawn",observed_at=clock,**v))
        previous=current
        day_now={}
        for p in sd.points.values():
            if not p.sure or p.pivot<start or not sd.live(p):continue
            for v in current.values():
                if (v["pivot_30m"].date()==p.pivot.date() and abs(v["price"]-p.price)<=m.PRICE_EPS
                    and m.ohlc_matches(sd.by_time[p.pivot],s30.by_day[p.pivot.date()])):
                    # No daily type is promoted. Strictness remains independently visible.
                    tag=("strict_stack_nested_research" if p.strict_stack_proxy else
                         "stack_labels_nested_research" if "2" in p.types and any(t in p.types for t in ("3a","3b"))
                         else "single_class_nested_research")
                    day_now[p.pivot]=dict(v,point=m.asdict(p),status=tag)
        for k,v in day_now.items():
            if prior_daily.get(k)!=v:events.append(dict(kind="nested_daily",state="observed",observed_at=clock,**v))
        for k,v in prior_daily.items():
            if k not in day_now:events.append(dict(kind="nested_daily",state="withdrawn",observed_at=clock,**v))
        prior_daily=day_now
    diagnostics=[]
    short=hidden_short_points(s5)
    fine=list(completed_1m_points(s1))
    for p in sd.points.values():
        if not p.sure or p.pivot<start:continue
        thirty=[q for q in s30.points.values() if q.sure and "1" in q.types
                and q.pivot.date()==p.pivot.date() and abs(q.price-p.price)<=m.PRICE_EPS]
        five=[(t,ratio) for t,px,ratio in short if abs(px-p.price)<=m.PRICE_EPS
              and any(contains(s30.by_time[q.pivot],s5.by_time[t],30) for q in thirty)]
        one=[(t,z) for t,px,z in fine if abs(px-p.price)<=m.PRICE_EPS
             and any(contains(s5.by_time[f],s1.by_time[t],5) for f,_ in five)]
        diagnostics.append({"pivot":p.pivot,"types":p.types,"price":p.price,
                            "ordinary_30m":len(thirty),"short_5m":len(five),
                            "completed_1m":len(one),"pivot_still_live":sd.live(p),
                            "nested_active":p.pivot in prior_daily})
    return {"events":events,"daily_diagnostics":diagnostics,"checked_5m":checked,"price_or_child_conflicts":conflicts,
            "daily_price_conflicts":daily_conflicts,
            "complete_prefix_at_end":coverage and max(timeline)>=end,
            "last_observed":max(timeline),"provenance":provenance}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--daily",type=Path,required=True); p.add_argument("--m5",type=Path,required=True)
    p.add_argument("--m1",type=Path,required=True);p.add_argument("--start",required=True);p.add_argument("--asof",required=True)
    p.add_argument("--provenance",choices=["independent_5m","derived_5m"],required=True)
    p.add_argument("--daily-price-scale",type=float,default=100);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    start=datetime.fromisoformat(a.start);end=datetime.fromisoformat(a.asof+(" 15:00" if len(a.asof)==10 else ""))
    if start>end or start.tzinfo or end.tzinfo:p.error("use naive market time")
    if a.out.exists():p.error("new output only")
    result=replay_nested(m.parse_rows(a.daily,"day",a.daily_price_scale),read_source(a.m5),read_minutes(a.m1),start,end,a.provenance)
    result.update(schema="nested_bridge_research_v1",config_hash=m.core.CONFIG_HASH,
                  sources={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in (("daily",a.daily),("m5",a.m5),("m1",a.m1))})
    a.out.write_text(json.dumps(result,default=m.serial,ensure_ascii=False,indent=2),encoding="utf8")
if __name__=="__main__": main()