# chanlun-engine-skill · 缠论结构引擎 Agent Skill

[![Install with skills](https://skills.sh/b/adsorgcn/chanlun-engine-skill)](https://skills.sh/adsorgcn/chanlun-engine-skill)

```bash
npx skills add adsorgcn/chanlun-engine-skill
```

> 脚本算一切结构，LLM 只在结构之上说话。

给 AI Agent（Claude Code / Hermes / OpenClaw / Codex）用的缠论结构分析技能：
确定性 Python 脚本（[chan.py](https://github.com/Vespa314/chan.py) 内核）从日K计算
**分型 / 笔 / 线段 / 中枢 / 三类买卖点 / 背驰**，输出带版本号的固定 JSON 契约
`chanlun_structure_v1`，LLM 负责解读、叙事与多义性分解——**不心算结构**。

## 为什么不让 LLM 直接看K线画缠论？

我们对拍过：两套确定性引擎在同一份K线上，中枢对齐率只有 **0.0-0.42**。
缠论结构对算法口径极度敏感——LLM 心算等于引入第三套随温度漂移、不可复现、
无不变量校验的口径。社区 8 个缠论 skill 里 6 个认真实现全走脚本路线，这是共识。

## 特性

- ✅ 日-周两级联立（周K引擎内自动合成），6类买卖点（1/1p/2/2s/3a/3b）+ MACD 背驰
- ✅ 全市场扫描：5000 股 ≈2 分钟，新鲜买卖点候选 + **失效价位数值** + 周日共振标记
- ✅ 理论完备性 16 项清单逐项锚定 108 课课号（见 [references/chanlun-core.md](references/chanlun-core.md)），近似之处全部明示（structure_proxy 口径）
- ✅ 配置陷阱全部显式钉死（如开源版 `divergence_rate` 默认 inf=不判背驰）
- ✅ 数据源解耦：CSV / DuckDB（同花顺 [Financial-API](https://github.com/HiThink-Tech/Financial-API) marketdb）/ stdin JSON

## 快速开始

```bash
git clone https://github.com/adsorgcn/chanlun-engine-skill
bash scripts/setup_vendor.sh        # 拉取 chan.py @429d6ed (MIT), Windows 用 .ps1
python scripts/make_testdata.py     # 无真实数据先自测
python scripts/chan_engine.py --symbol TEST --csv testdata.csv | python -m json.tool
```

接同花顺官方数据（免费，需 [fuyao.aicubes.cn/admin](https://fuyao.aicubes.cn/admin) 签发 Key）：

```bash
pip install -e <Financial-API>/python && python <Financial-API>/python/bootstrap.py  # 建本地 marketdb
python scripts/chan_engine.py --symbol 600519.SH --duckdb data/market.duckdb
python scripts/scan_market.py --duckdb data/market.duckdb   # 全市场扫描
```

Agent 侧：把本仓库当 skill 装载（`SKILL.md` 为入口），或直接读 JSON 输出。

## 输出示例（节选）

```json
{"contract":"chanlun_structure_v1",
 "day":{"zs":[{"zg":30.97,"zd":29.24,"sure":false}],"pos_vs_last_zs":"below_zs",
        "bsp":[{"d":"2026-01-16","bs":"B","type":"1p","px":19.26,"sure":true}]},
 "signals":{"fresh_bsp":[...],"week_day_confluence":[...]},
 "invalidations":[{"bsp":{...},"invalidation":{"rule":"跌回中枢上沿(ZG)之下则三买失效","px":30.97}}]}
```

## 能力边界（诚实声明）

日K-only 的近似缠论：无分钟K→无次级别确认；背驰是 MACD 量化近似（24课本义即"辅助判断"）；
严格区间套/同级别分解/中阴阶段不做结构计算。缠论在现代量化市场的 alpha 早已衰减——
本技能的价值定位是**结构坐标系**：位置叙事、失效价位、多级别共振，而非圣杯。

## 贡献

欢迎 PR：新笔口径、线段三算法对拍、中枢延伸标注、czsc 对拍脚本、均线系统完整版。
方向清单见 [references/engine-notes.md](references/engine-notes.md) 末节。

## License

MIT（引擎 vendor chan.py 亦为 MIT，由安装脚本拉取，不随仓库分发）。
理论原文版权归缠中说禅（李彪）；本仓库仅含课号索引与自撰摘要，不含原文全文。
