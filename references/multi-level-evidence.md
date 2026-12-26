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
