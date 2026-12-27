#!/usr/bin/env python3
"""Point-in-time multi-timeframe evidence for Chan candidates, not trading advice.

Standalone, opt-in diagnostic. Existing daily/weekly engine stays unchanged.
Inputs: complete bar END timestamps in China market time; matching unadjusted
or point-in-time adjusted OHLC across levels. No future prices or intrabar fills.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import struct
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

import chan_engine as core  # imports the same bundled engine and fixed config
from ChanConfig import CChanConfig
from Common.CEnum import DATA_FIELD as F, KL_TYPE
from Common.CTime import CTime
from KLine.KLine_List import CKLine_List
from KLine.KLine_Unit import CKLine_Unit

LEVELS = {"day": KL_TYPE.K_DAY, "30m": KL_TYPE.K_30M, "5m": KL_TYPE.K_5M}
MINUTES = {"30m": 30, "5m": 5}
# An engineering warm-up floor, not a theorem of Chan theory.
MIN_WARMUP = 120
PRICE_EPS = 0.0001

@dataclass(frozen=True)
class Bar:
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0

    def __post_init__(self):
        vals = (self.open, self.high, self.low, self.close, self.volume)
        if (not all(map(math.isfinite, vals)) or min(vals[:4]) <= 0 or self.volume < 0
                or self.low > min(self.open, self.close)
                or self.high < max(self.open, self.close)):
            raise ValueError(f"Invalid OHLCV at {self.ts}")

def session_ends(d: date, minutes: int) -> tuple[datetime, ...]:
    return tuple(datetime.combine(d, start) + timedelta(minutes=offset)
                 for start in (time(9, 30), time(13))
                 for offset in range(minutes, 121, minutes))

def stamp(ct):
    return datetime(ct.year, ct.month, ct.day, ct.hour, ct.minute)

def parse_rows(path: Path, level: str, price_scale: float = 100) -> list[Bar]:
    if level == "day" and path.suffix.lower() == ".day":
        if not math.isfinite(price_scale) or price_scale <= 0:
            raise ValueError("TDX daily price scale must be positive")
        raw = path.read_bytes()
        if len(raw) % 32:
            raise ValueError("Invalid TDX .day file length")
        rows = [Bar(datetime.strptime(str(d), "%Y%m%d").replace(hour=15),
                    o/price_scale, h/price_scale, l/price_scale, c/price_scale, float(v))
                for d,o,h,l,c,_,v,_ in struct.iter_unpack("<5If2I", raw)
                if d > 0 and min(o,h,l,c) > 0 and v > 0]
    else:
        if path.suffix.lower() == ".json":
            inp = json.loads(path.read_text(encoding="utf-8-sig"))
        else:
            with path.open(encoding="utf-8-sig", newline="") as f:
                inp = list(csv.DictReader(f))
        rows = []
        for x in inp:
            tt = x.get("timestamp") or x.get("day") or x.get("datetime") or x.get("date")
            if x.get("time") and len(str(x["time"])) >= 14 and str(x["time"]).isdigit(): # BaoStock
                tt = datetime.strptime(str(x["time"])[:14], "%Y%m%d%H%M%S").isoformat()
            elif x.get("time") and len(str(tt)) == 10:
                tt = str(tt) + " " + str(x["time"])
            t = datetime.fromisoformat(str(tt))
            if t.tzinfo is not None:
                raise ValueError("Provide naive China market-time end timestamps")
            if level == "day":
                t = t.replace(hour=15, minute=0, second=0, microsecond=0)
            rows.append(Bar(t, *[float(x[k]) for k in ("open","high","low","close")],
                            float(x.get("volume") or 0)))
    if not rows:
        raise ValueError(f"{level}: no bars")
    if any(a.ts >= b.ts for a,b in zip(rows, rows[1:])):
        raise ValueError(f"{level}: timestamps must be strictly increasing")
    if level != "day":
        if any(b.ts not in session_ends(b.ts.date(), MINUTES[level]) for b in rows):
            raise ValueError(f"{level}: bar ends outside A-share session grid")
        # A leading partial day cannot provide a full-day evidence base. Dropping it
        # depends only on the first bar, not on whether future bars exist.
        first = rows[0].ts
        if first != session_ends(first.date(), MINUTES[level])[0]:
            rows = [b for b in rows if b.ts.date() != first.date()]
    return rows

@dataclass(frozen=True)
class Point:
    pivot: datetime
    buy: bool
    types: tuple[str, ...]
    sure: bool
    price: float
    related_one: datetime | None
    strict_stack_proxy: bool
    stack_detail: dict | None = None

def stack_check(p, kl):
    """Check the pre-break centre and *first* pullback, not just two labels."""
    types = {x.value for x in p.type}
    detail = {}
    if not p.is_buy or "2" not in types or "3b" not in types:
        return False, detail
    one = p.relate_bsp1
    if one is None or not one.is_buy:
        return False, detail
    seg = one.bi.parent_seg
    z = seg.get_final_multi_bi_zs() if seg and seg.is_down() else None
    if z is None or one.bi.idx + 1 >= len(kl.bi_list):
        return False, detail
    out = kl.bi_list[one.bi.idx + 1]
    first = p.bi.idx == one.bi.idx + 2
    related_1 = any(q.bi.idx == one.bi.idx and q.is_buy and q.bi.is_sure
                    and "1" in {x.value for x in q.type}
                    for q in kl.bs_point_lst.getSortedBspList())
    detail = {"related_one": stamp(one.klu.time).isoformat(" "),
              "center_start": stamp(z.begin.time).isoformat(" "),
              "center_end": stamp(z.end.time).isoformat(" "),
              "zg": float(z.high), "zd": float(z.low),
              "center_sure": bool(z.is_sure), "first_return": first,
              "related_one_sure": related_1,
              "breakout_peak": float(out.get_end_val()),
              "pullback_low": float(p.bi.get_end_val())}
    good = (first and related_1 and bool(z.is_sure) and out.is_up()
            and out.get_end_val() > z.high and p.bi.get_end_val() >= z.high)
    return bool(good), detail

class Stream:
    def __init__(self, level, kl_type=None):
        self.level = level
        self.kl_type = LEVELS[level] if kl_type is None else kl_type
        self.kl = CKLine_List(self.kl_type,CChanConfig(dict(core.CHAN_CONFIG,trigger_step=True)))
        self.pre = None
        self.bars = []
        self.by_day = defaultdict(list)
        self.by_time = {}
        self.points = {}
        self.since = {}

    def add(self, b: Bar):
        t = b.ts
        k = CKLine_Unit({F.FIELD_TIME: CTime(t.year,t.month,t.day,t.hour,t.minute,auto=False),
                        F.FIELD_OPEN:b.open,F.FIELD_HIGH:b.high,F.FIELD_LOW:b.low,
                        F.FIELD_CLOSE:b.close,F.FIELD_VOLUME:b.volume})
        k.kl_type=self.kl_type
        k.set_idx(len(self.bars))
        k.set_pre_klu(self.pre)
        self.pre=k
        self.bars.append(b)
        self.by_day[t.date()].append(b)
        self.by_time[t]=b
        self.kl.add_single_klu(k)
        now = {}
        for p in self.kl.bs_point_lst.getSortedBspList():
            if not p.is_buy:
                continue
            ts = stamp(p.klu.time)
            # For strict-stack evidence the related B1 and centre are queried
            # only from the current prefix.
            check, detail = stack_check(p,self.kl) if self.level=="day" else (False,None)
            point = Point(ts,True,tuple(sorted(x.value for x in p.type)),
                          bool(p.bi.is_sure),float(p.bi.get_end_val()),
                          stamp(p.relate_bsp1.klu.time) if p.relate_bsp1 else None,
                          check,detail)
            now[ts] = point
            if self.points.get(ts) != point:
                self.since[ts] = t
        changes = [(v,"observed") for key,v in now.items() if self.points.get(key)!=v]
        changes.extend((v,"withdrawn") for key,v in self.points.items() if key not in now)
        self.since = {key:self.since[key] for key in now}
        self.points = now
        return changes

    def live(self, p: Point):
        # A sure pen is not an immutable buy point. Reject known later lows
        # that break the pivot. Same-bar open/low sequence is not inferred.
        return not any(b.low < p.price-PRICE_EPS for b in reversed(self.bars)
                       if b.ts > p.pivot)

def contains_30m(p30, p5):
    t = p30.pivot
    # Exact constituent child bar end within the parent, never a calendar-day match.
    return t-timedelta(minutes=30) < p5.pivot <= t and abs(p5.price-p30.price)<=PRICE_EPS

def complete_prefix(stream: Stream, dates, until):
    if not stream.bars:
        return False
    first=stream.bars[0].ts.date()
    for d in dates:
        if d < first or d > until.date():
            continue
        required=[ts for ts in session_ends(d,MINUTES[stream.level]) if ts<=until]
        if any(ts not in stream.by_time for ts in required):
            return False
    return True

def ohlc_matches(parent, children):
    if not children:
        return False
    actual=(children[0].open,max(b.high for b in children),
            min(b.low for b in children),children[-1].close)
    return all(abs(a-b)<=PRICE_EPS for a,b in zip(actual,
                   (parent.open,parent.high,parent.low,parent.close)))

def match_dual(p30, p5s):
    if not p30.sure or "1" not in p30.types:
        return None
    hits = [p for p in p5s if p.sure and "1" in p.types and contains_30m(p30,p)]
    return max(hits,key=lambda x:x.pivot) if hits else None

def replay(rows, start, end):
    streams={level:Stream(level) for level in LEVELS}
    # Rows carry closing timestamps; only observations with ts <= clock are added.
    timeline=defaultdict(dict)
    for lev,bars in rows.items():
        for b in bars:
            if b.ts <= end:
                timeline[b.ts][lev]=b
    events=[]
    prev_dual={}
    prev_daily={}
    mismatch_30m=[]
    for clock,batch in sorted(timeline.items()):
        for lev in ("5m","30m","day"):
            if lev in batch:
                updates=streams[lev].add(batch[lev])
                if clock>=start:
                    for p,state in updates:
                        if p.pivot>=start:
                            events.append({"kind":"engine_point","level":lev,"observed_at":clock,
                                           "state":state,"point":asdict(p)})
        m30,m5,daily=(streams[k] for k in ("30m","5m","day"))
        # Verify overlapping closed 30m/5m bars before using their structures.
        # There is no inspection of incomplete or future 30m candles.
        if "30m" in batch and m5.bars and clock >= m5.bars[0].ts:
            children=[m5.by_time.get(clock-timedelta(minutes=5*i)) for i in range(5,-1,-1)]
            if all(b is not None for b in children) and not ohlc_matches(batch["30m"],children):
                mismatch_30m.append(clock)
        if clock < start:
            continue
        known_days=set(daily.by_day)|set(m30.by_day)|set(m5.by_day)
        cur_dual={}
        for p30 in m30.points.values():
            if (p30.pivot<start or not p30.sure or "1" not in p30.types
                    or not m30.live(p30) or not m5.live(p30)):
                continue
            p5=match_dual(p30,m5.points.values())
            if not p5 or not m5.live(p5):
                continue
            if sum(b.ts<=p5.pivot for b in m5.bars)<MIN_WARMUP:
                continue
            if sum(b.ts<=p30.pivot for b in m30.bars)<MIN_WARMUP:
                continue
            if mismatch_30m or not complete_prefix(m30,known_days,clock) or not complete_prefix(m5,known_days,clock):
                continue
            children=[m5.by_time.get(p30.pivot-timedelta(minutes=5*i)) for i in range(5,-1,-1)]
            if any(b is None for b in children) or not ohlc_matches(m30.by_time[p30.pivot],children):
                continue
            cur_dual[p30.pivot]={"pivot_30m":p30.pivot,"pivot_5m":p5.pivot,"price":p30.price,
                                 "seen_30m":m30.since[p30.pivot],"seen_5m":m5.since[p5.pivot]}
        for k,value in cur_dual.items():
            if prev_dual.get(k)!=value:
                events.append({"kind":"dual_first_buy_evidence","state":"observed",
                               "observed_at":clock,**value})
        for k,value in prev_dual.items():
            if k not in cur_dual:
                events.append({"kind":"dual_first_buy_evidence","state":"withdrawn",
                               "observed_at":clock,**value})
        prev_dual=cur_dual
        cur_daily={}
        for p in daily.points.values():
            if p.pivot<start:
                continue
            exact=[v for v in cur_dual.values() if v["pivot_30m"].date()==p.pivot.date()
                   and abs(v["price"]-p.price)<=PRICE_EPS]
            parent=daily.by_time[p.pivot]
            match=bool(exact and ohlc_matches(parent,m30.by_day[p.pivot.date()]))
            # Missing minute evidence never becomes a default pass.
            if not p.sure:
                status="daily_candidate"
            elif not daily.live(p) or not m30.live(p) or not m5.live(p):
                status="pivot_broken"
            elif not match:
                status="daily_only_no_dual_evidence"
            elif "2" in p.types and ("3a" in p.types or "3b" in p.types):
                status="stack_proxy_crosschecked" if p.strict_stack_proxy else "stack_labels_only"
            else:
                status="single_class_crosschecked"
            checks={"m5_pivot_day_in_history":bool(m5.bars and m5.bars[0].ts.date()<=p.pivot.date() and p.pivot.date() in m5.by_day),
                    "m30_matching_sure_first_buy":any(q.sure and "1" in q.types and q.pivot.date()==p.pivot.date() and abs(q.price-p.price)<=PRICE_EPS for q in m30.points.values()),
                    "matched_dual":bool(exact),"day_ohlc_matches_30m":ohlc_matches(parent,m30.by_day[p.pivot.date()])}
            cur_daily[p.pivot]={"point":asdict(p),"status":status,
                                "evidence_checks":checks,"dual":exact[0] if match else None}
        for k,value in cur_daily.items():
            if prev_daily.get(k)!=value:
                events.append({"kind":"daily_assessment","state":"observed",
                               "observed_at":clock,**value})
        for k,value in prev_daily.items():
            if k not in cur_daily:
                events.append({"kind":"daily_assessment","state":"withdrawn",
                               "observed_at":clock,**value})
        prev_daily=cur_daily
    return events

def serial(v):
    if isinstance(v,datetime):
        return v.isoformat(" ",timespec="minutes")
    raise TypeError(type(v).__name__)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbol",required=True)
    ap.add_argument("--daily",type=Path,required=True)
    ap.add_argument("--daily-price-scale",type=float,default=100,help="TDX .day only: 100 for stocks, 1000 for ETF")
    ap.add_argument("--m30",type=Path,required=True)
    ap.add_argument("--m5",type=Path,required=True)
    ap.add_argument("--start",required=True,help="earliest pivot/observation date in CST; use a lookback before target day")
    ap.add_argument("--asof",required=True,help="latest allowed close in CST (date => 15:00)")
    ap.add_argument("--m30-from",type=date.fromisoformat,help="optional documented warm-up start, e.g. after a known data gap")
    ap.add_argument("--m5-from",type=date.fromisoformat,help="optional documented warm-up start")
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    start=datetime.fromisoformat(a.start)
    end=datetime.fromisoformat(a.asof) if len(a.asof)>10 else datetime.fromisoformat(a.asof+"T15:00")
    if start.tzinfo or end.tzinfo or start>end:
        ap.error("use naive CST timestamps with start <= asof")
    rows={lev:parse_rows(path,lev,price_scale=a.daily_price_scale) for lev,path in
          {"day":a.daily,"30m":a.m30,"5m":a.m5}.items()}
    warm={"30m":a.m30_from,"5m":a.m5_from,"day":None}
    rows={lev:[b for b in bs if b.ts<=end and (warm[lev] is None or b.ts.date()>=warm[lev])]
          for lev,bs in rows.items()}
    result={"schema":"chanlun_multilevel_evidence_v1","symbol":a.symbol,"asof":end,
            "stance":"structure_proxy_not_original_theorem_or_order_signal",
            "config_hash":core.CONFIG_HASH,"min_warmup_bars":MIN_WARMUP,
            "warmup_from":{k:str(v) if v else None for k,v in warm.items()},
            "coverage":{lev:{"start":bs[0].ts if bs else None,
                             "end":bs[-1].ts if bs else None,"bars":len(bs)} for lev,bs in rows.items()},
            "events":replay(rows,start,end)}
    out=json.dumps(result,default=serial,ensure_ascii=False,indent=2)
    if a.out:
        a.out.write_text(out,encoding="utf-8")
    else:
        print(out)

if __name__=="__main__":
    main()
