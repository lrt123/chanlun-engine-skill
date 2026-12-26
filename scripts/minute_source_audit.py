#!/usr/bin/env python3
"""Read-only minute OHLC audit and TDX native .lc5 preparation.

No source is deemed authoritative from its profitability; no timestamp shift,
gap filling or price substitution. The audit reports differences including
complete-day consistency against independently supplied daily bars.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import struct

from multi_level_confirm import Bar, parse_rows, session_ends, ohlc_matches, serial, PRICE_EPS

FIELDS=("open","high","low","close")

def read_lc5(path: Path):
    data=path.read_bytes()
    if not data or len(data)%32:
        raise ValueError("TDX .lc5 file must contain complete 32-byte records")
    out=[]
    for encoded, minute, o,h,l,c,amount,vol,reserved in struct.iter_unpack("<HHfffffII",data):
        y=encoded//2048+2004
        mo,day=divmod(encoded%2048,100)
        hh,mm=divmod(minute,60)
        ts=datetime(y,mo,day,hh,mm)
        # Store floating yuan prices; don't divide .lc5 ETF prices by 1000.
        b=Bar(ts,*[round(float(v),6) for v in (o,h,l,c)],float(vol))
        if ts not in session_ends(ts.date(),5):
            raise ValueError(f"Invalid five-minute end label: {ts}")
        if out and out[-1].ts>=ts:
            raise ValueError(f"TDX minute records out of order or duplicate at {ts}")
        out.append(b)
    return out

def read_source(path):
    return read_lc5(path) if path.suffix.lower()==".lc5" else parse_rows(path,"5m")

def aggregate30(rows):
    """Only emit a 30-minute bar when exactly six constituent 5-minute bars exist."""
    index={r.ts:r for r in rows}
    if len(index)!=len(rows):
        raise ValueError("Duplicate 5-minute timestamp")
    out,missing=[],[]
    for d in sorted({r.ts.date() for r in rows}):
        for t in session_ends(d,30):
            expected=[t-timedelta(minutes=5*i) for i in range(5,-1,-1)]
            children=[index.get(x) for x in expected]
            if any(x is None for x in children):
                missing.append({"parent_end":t,"missing_children":[x for x in expected if x not in index]})
                continue
            out.append(Bar(t,children[0].open,max(b.high for b in children),
                          min(b.low for b in children),children[-1].close,
                          sum(b.volume for b in children)))
    return out, missing

def compare(left,right,eps=PRICE_EPS):
    a,b={x.ts:x for x in left},{x.ts:x for x in right}
    if len(a)!=len(left) or len(b)!=len(right):
        raise ValueError("Duplicate timestamps in source")
    shared=sorted(a.keys()&b.keys())
    mismatch=[]; field_count={k:0 for k in FIELDS}; error_sum=dict(field_count); worst=dict(field_count)
    all_equal=0
    for t in shared:
        errors={k:abs(getattr(a[t],k)-getattr(b[t],k)) for k in FIELDS}
        for k,v in errors.items():
            field_count[k]+=int(v>eps);error_sum[k]+=v;worst[k]=max(worst[k],v)
        if all(v<=eps for v in errors.values()):all_equal+=1
        else:mismatch.append({"end":t,"left":{k:getattr(a[t],k) for k in FIELDS},
                              "right":{k:getattr(b[t],k) for k in FIELDS}})
    return {"same_timestamp":len(shared),"identical_ohlc":all_equal,"different_ohlc":len(mismatch),
            "field_mismatch_count":field_count,
            "mean_absolute_price_difference":{k:error_sum[k]/len(shared) if shared else None for k in FIELDS},
            "maximum_absolute_price_difference":worst if shared else None,
            "left_only":sorted(a.keys()-b.keys()),"right_only":sorted(b.keys()-a.keys()),
            "mismatch_examples":mismatch[:40]}

def daily_check(minutes,daily,start,end):
    days=defaultdict(list)
    for b in minutes:days[b.ts.date()].append(b)
    good,missing,bad=[],[],[]
    for d in daily:
        if d.ts<start or d.ts>end:continue
        children=days[d.ts.date()]
        if tuple(x.ts for x in children)!=session_ends(d.ts.date(),5):
            missing.append({"date":d.ts.date().isoformat(),"minute_bars":len(children)})
        elif not ohlc_matches(d,children):
            bad.append({"date":d.ts.date().isoformat(),"daily":[getattr(d,k) for k in FIELDS],
                        "minute_aggregate":[children[0].open,max(b.high for b in children),
                                            min(b.low for b in children),children[-1].close]})
        else:good.append(d.ts.date().isoformat())
    return {"validated":good,"missing_or_incomplete":missing,"price_conflicts":bad}

def write_csv(path,rows):
    if path.exists():raise FileExistsError(f"Refusing to overwrite {path}")
    with path.open("x",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f);w.writerow(["timestamp","open","high","low","close","volume"])
        for b in rows:w.writerow([b.ts.isoformat(" "),b.open,b.high,b.low,b.close,b.volume])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--left",type=Path,required=True,help="TDX .lc5 or normalized 5m CSV/JSON")
    ap.add_argument("--right",type=Path,help="independent 5m CSV/JSON/.lc5 (optional)")
    ap.add_argument("--daily",type=Path,help="independent raw daily .day or CSV/JSON")
    ap.add_argument("--daily-price-scale",type=float,default=100)
    ap.add_argument("--start",required=True)
    ap.add_argument("--asof",required=True)
    ap.add_argument("--out-dir",type=Path,required=True,help="new output folder only")
    a=ap.parse_args()
    start=datetime.fromisoformat(a.start)
    end=datetime.fromisoformat(a.asof+"T15:00" if len(a.asof)==10 else a.asof)
    if start>end or start.tzinfo or end.tzinfo:ap.error("use China-market naive time, start<=asof")
    if a.out_dir.exists():ap.error("use a new output directory; existing files not overwritten")
    sides={"left":a.left}
    if a.right:sides["right"]=a.right
    daily=parse_rows(a.daily,"day",price_scale=a.daily_price_scale) if a.daily else []
    data={side:[b for b in read_source(p) if start<=b.ts<=end] for side,p in sides.items()}
    report={"schema":"chanlun_minute_source_audit_v1","start":start,"asof":end,
            "interpretation":"source comparison, not a buy signal; failure does not establish which source is correct",
            "sources":{}}
    agg={}
    for side,p in sides.items():
        rows=data[side]; agg[side],missing=aggregate30(rows)
        report["sources"][side]={"name":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"bars_5m":len(rows),
                                  "bars_30m":len(agg[side]),"incomplete_30m_groups":missing,
                                  "daily_check":daily_check(rows,daily,start,end) if a.daily else None}
    if a.right:
        report["compare_5m"]=compare(data["left"],data["right"])
        report["compare_30m"]=compare(agg["left"],agg["right"])
    a.out_dir.mkdir(parents=True,exist_ok=False)
    for side in sides:
        write_csv(a.out_dir/f"{side}_5m.csv",data[side]);write_csv(a.out_dir/f"{side}_30m.csv",agg[side])
    (a.out_dir/"audit.json").write_text(json.dumps(report,default=serial,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("sources",)},default=serial,ensure_ascii=False))

if __name__=="__main__":
    main()
