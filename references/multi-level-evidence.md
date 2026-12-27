# 多级别买点验证（实验版）

当前独立命令只读、无交易接口；原 `chan_engine.py`、默认筛选与配置保持不变。
本模块仍然是基于固定 K 线周期与 chan.py 的机械近似，**不是已经证明的原著级别走势完成，也不是下单指令**。
不应把日K算法的 `sure`（笔已形成）解释为原著的买卖点确定。

## 确认流程

1. 按实际收盘时间回放完整日线、30分钟、5分钟；未收盘数据绝不进入上级结构。时间戳必须是北京时间的K线结束时刻。
2. 30分钟与5分钟分别使用原引擎固定配置计算一类买点。要求两者当前均为普通 `1` 且笔 `sure`，不是 `1p` 或虚拟笔；5分钟低点必须落在对应30分钟K线内部、价格一致。
3. 上下级 OHLC 必须匹配，缺失分钟记录、历史预热不足（工程下限120条）、已观测低点破位、候选撤回均不能通过。记录首次出现/变化/撤回时刻，不能按低点历史价格回填买入。
4. 日K候选单独检查。日K二买与三买同一低点双标签还不够：要求一买关联、原下跌段最后一个中枢、已确认中枢、直接突破、第一次回调及高于或等于中枢上沿，且满足双分钟证据；只接受与原下跌最后中枢相关的3b结构。即使通过，也仅称 `stack_proxy_crosschecked`，不是原著的严格证明。
5. 如果只有日线3b（没有2），返回 `single_class_crosschecked`，不篡改为二三买共振。分钟级共振可以先于日线收盘确认，但不得用后来日线确认倒填当天交易。

关键输出：`engine_point`（逐时点原算法候选变化），`dual_first_buy_evidence`（同一低点的30m和5m证据），`daily_assessment`（候选、单级别或跨级别证据、缺失/破位）。状态可能撤回。不包含模拟成交，若要回测必须从证据可知时刻之后的可成交行情开始。

## 运行

CSV/JSON：`date` 或 `day` 或 `timestamp`（日线日期/分钟结束时间），`open,high,low,close,volume`，支持 BaoStock date/time；日线也可使用通达信 `.day` 文件。各级别需统一不复权或同一时点复权口径；禁止以今天的前复权因子回填过去。5分钟数据首日不完整时自动丢弃首日；未收盘的输入只接受已完成分钟K线，数据缺失不予通过。

```bash
python scripts/multi_level_confirm.py --symbol 600183.SH --daily day.csv --m30 30m.csv --m5 5m.csv --start 2026-07-15 --asof 2026-08-10 --out evidence.json
python -m unittest discover -s tests -p "test_multilevel.py"
```

 `--start` 是需要复盘的最早结构低点/观测时间，不是筛选当天。每日增量扫描应从足够早的低点回放（例如30天前），再按 `observed_at` 查询当天新证据并维护撤回记录，不能用低点日期代替确认日期。

如果数据源在历史预热区间存在缺口，必须先补数据或声明可审计的连续区间起点 `--m30-from YYYY-MM-DD` / `--m5-from YYYY-MM-DD`；不能跳过待验证时段的缺失K线。默认自开始读取，出现已知缺口则拒绝证据。不要根据收益选取起始日期。

## 生益科技（2026-07）验证案例

- 日线来自当地通达信日线；30m、5m来自新浪公开 OHLC（不复权），实际验证覆盖30m自2024-09-30至2026-08-10；因原始30m 2024-09-27 11:00缺一条，选择其后第一完整交易日起点（不按结果调参）。5m历史从2026-07-27完整开盘开始，7月21日没有5分钟数据，不能从缺失推断不存在信号。
- 7/21日K低点117.50，7/22收盘原算法给出2,3b且笔sure；30分钟未找到对应普通一买，5m缺历史，原中枢亦未标为sure，不通过。7/27 09:40已观测跌破低点。
- 7/30下午97.51低点，5m 13:05结束K线上出现候选，13:10笔sure；30m 13:30结束K线低点同为97.51，14:00笔sure；跨级别首次可观测证据14:00。日K 7/31 15:00才给出旧低点3b且笔sure，未出现2标签。该结果**不等于已经证明7/30是严格日线二三买**，也不能按97.51回填买入。
- 该单股案例是用户给定的研发验证样本，不是独立样本外检验；需要更长的5m历史、完整次级别走势类型的递归分解和更多不成功案例，以及跨品种、前向回放的增量测试，才可研究资金实盘准入。

行情接口公开URL（仅研究引用，数据文件不随仓库上传）：
https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol=sh600183&scale=30&ma=no&datalen=5000

理论参考：[第20课](https://blog.sina.com.cn/s/blog_486e105c010007zw.html)、[第21课](https://blog.sina.com.cn/s/blog_486e105c0100082x.html)、[第101课](https://blog.sina.com.cn/s/blog_486e105c01008l97.html)；工程采用固定周期、MACD近似背驰以及原引擎笔和中枢，不能将结果外推为理论的必然盈利。


验证：5项离线单测通过；真实案例截至7/30 14:00与延长到8/10的前80条事件完全一致；人为删去13:15五分钟K线或破坏其聚合OHLC均拒绝跨级别证据。


TDX ETF .day price units are thousandths: pass `--daily-price-scale 1000` explicitly. Stock .day default 100. Volume is unsigned 32-bit (do not drop high volume days). This switch only applies to .day files, never normalized CSV/JSON.


## 统一分钟行情口径（实验）

原始分钟行情可以由通达信客户端“系统 → 盘后数据下载”下载 5 分钟线（需有相应行情权限），例如聚焦生益科技 600183 从 2026-01-01 到 2026-12-25，路径通常是 vipdoc/sh/fzline/sh600183.lc5。券商行情 CSV 也可用，只需字段 timestamp,open,high,low,close,volume，必须是北京时间的已完成K线结束时刻、同一不复权价。不要使用交易接口，不需要实盘账户下单。按行情权限获取数据，不绕过付费限制。

```bash
python scripts/minute_source_audit.py --left sh600183.lc5 --right sina_5m.json --daily sh600183.day --start 2026-07-27 --asof 2026-07-31 --out-dir audit_600183
```

生成各自规范5分钟及由完整六根5分钟聚合的30分钟 CSV，和独立的 audit.json，包含来源文件 SHA256、逐字段不同数、缺失时间标签、日K聚合对账和样例。必须使用新目录；原始文件只读。不要把不同来源拼成连续K线而掩盖差异，不因某一来源更赚钱而选择它。输出可以直接喂给 multi_level_confirm.py。用于ETF的独立 .day 请指定 --daily-price-scale 1000；.lc5 价格本身已经是人民币浮点数，不需要除以1000。

生益科技测试中，公开HF 1m合成5m和新浪5m在7/27–7/31的240根重叠K线里仅33根完整OHLC一致；标准分钟结束分组的收盘平均绝对误差约0.0264元，相差绝大部分为小幅价格差。前后各挪1分钟都更差，不能将差别解释为简单时间偏移。日低97.51元一致，但5分钟普通一买笔标签不一致。需使用独立原生行情复核，再选择数据源开展前向验证。尚未取得原生 lc5 文件，不宣称已确定哪个数据源正确。

## Nested 1m bridge (research only)

`nested_bridge.py` is a separate experiment, not a change to the original daily scanner or the strict 30m/5m evidence rule. Fixed timeframes remain proxies, not mathematical proof of recursive Chan levels.

- Require a current sure ordinary 30m `1`. At its exact constituent low, require a sure 5m down pen ending the down segment, hidden `1p`, zero multi-pen centres and divergence ratio within the existing engine threshold. The 5m point remains a **non-ordinary** candidate.
- Require an ordinary 1m `1` at the exact constituent low of that 5m bar, with sure pen **and completed down segment** containing at least one multi-pen centre. Do not merely check a lower-timeframe MACD signal.
- Require at least 120 prior bars per level, matching OHLC between every complete 5m bar and its 1m constituents after 1m warm-up, 5m/daily agreement on observed daily closes, full session grid, and no known lower low. Optional 09:30 auction belongs to the first 5m bar but is not a continuous-trading 1m bar. Any source mismatch suppresses the research evidence; don't fill or shift data.
- Report earliest evidence only at a closed, reconciled 5m boundary. `nested_intraday` is distinct from `nested_daily`; the latter retains the actual daily types and strict-stack status. A single 3b must not be treated as a 2+3 stack. Record withdrawals and changed state as data arrives. No use of the pivot price as an executable entry. `independent_5m` means five-minute price aggregates were cross-checked, not that individual 1m ticks were independently certified. `derived_5m` is only internal consistency.

Example (all times Beijing; unadjusted data):

    python scripts/nested_bridge.py --daily sh600183.day --m5 sh600183.lc5 --m1 sh600183_1m.csv --start 2026-07-21 --asof 2026-07-31 --provenance independent_5m --out evidence.json

Input 1m CSV: timestamp,open,high,low,close,volume (end-labelled). Data must be obtained through authorized access; the public TDX client permits old 5m history but limits 1m to the most recent 100 days, so 2026-07 source is third-party in the example. Use one fixed prospective source/warm-up policy; no changing the start after observing profitability.

**Correction of the preliminary Sina case:** TDX native 5m and the cached HF 1m aggregate agree on all 240 bars July 27–31, while Sina agrees with only 33. TDX confirms a sure short 5m down pen at 13:10 on July 30 with divergence ratio 0.777, but zero 5m centres, so the original strict 5m ordinary-one condition is not met. The third-party 1m history from July 16–31 aggregates to all 576 TDX 5m bars, though individual 1m bars remain unverified; its 13:04 low 97.51 has a sure 1m B1 at 13:05 and completed down segment at 13:27. The new bridge emits 14:00 on July 30 and daily single 3b evidence at 15:00 July 31. This is a development case, not a profitability test.
Initial non-development checks (cached HF 1m with derived 5m, daily cross-check, not independent native 5m): seven previously frozen ordinary 2+3 candidates with matching 30m B1 but no original dual evidence, and eight confirmed daily 3b candidates without ordinary 2 from a fixed hash-ordered sample of 30 cached stocks, excluding 600183. All 15 covered; 0 new bridge passes. At final cutoff seven lack ordinary 30m B1, seven lack the eligible 5m short endpoint, one lacks completed 1m ordinary B1 at the same low. Sparse exploratory checks only; not proof of improvement, nor a representative out-of-sample market-wide test.
