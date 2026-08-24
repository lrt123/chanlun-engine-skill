# chanlun-engine-skill · 让 AI 帮你做缠论分析

[![Install with skills](https://skills.sh/b/adsorgcn/chanlun-engine-skill)](https://skills.sh/adsorgcn/chanlun-engine-skill)

把缠中说禅《教你炒股票》108 课里的核心结构——**分型、笔、线段、中枢、三类买卖点、背驰**——做成了确定性程序。你的 AI 助手（WorkBuddy、Claude Code、Codex、OpenClaw）装上这个技能后，就能对任意一只 A 股自动画出缠论结构，指出当前的买卖点候选，并用人话讲清楚：**现在处于什么位置、信号什么情况下失效**。

## 它能帮你做什么

- **缠论自动画线**——不用再手动数K线：程序自动完成包含处理、标分型、画笔、画线段、框中枢
- **缠论买卖点提示**——一买、二买、三买（含 1p/2s/3a/3b 细分），每个信号自动附上**失效价位**
- **缠论背驰判断**——MACD 辅助量化（缠师第 24 课"辅助判断"的本义）
- **全市场缠论选股**——5000 只 A 股约 2 分钟扫一遍，筛出最近出现买卖点的候选
- **AI 炒股复盘的结构坐标**——日线+周线联立，均线系统状态一并给出

## 举个真实例子

对贵州茅台跑一次（2026-08-24 真实数据），AI 拿到的就是这样的结论句，照着讲就行：

> 日线：最近一笔向下（08-03 起，未确认·当前帧）；现价 1304.66 位于最近中枢 [1331, 1409] 的**中枢下方**；今日出现 2 类买点（未确认·次日可能消失）。周线：当前线段向下。均线非多头排列。失效价位见 invalidations。

## 为什么不让 AI 直接看图"心算"缠论？

我们对拍过：两套确定性引擎在同一份K线上，**中枢对齐率只有 0.0-0.42**——缠论结构对算法口径极其敏感，让大模型每次现场心算，结论会天天漂移、无法复核。所以这个技能的铁律是：**程序算结构，AI 只负责解读**。哪怕你用的是很普通的模型，也能得到同样正确的结构数据（AI 的聪明程度只影响讲解的文采，不影响对错）。

## 快速开始

**如果你不是程序员**：把这个仓库地址发给你的 AI 助手，说一句——

> 帮我装上这个缠论技能，然后分析一下贵州茅台

它会自己搞定安装并开始干活（技能里写了引导新手的完整流程）。

**如果你是开发者**：

```bash
npx skills add adsorgcn/chanlun-engine-skill
# 或手动
git clone https://github.com/adsorgcn/chanlun-engine-skill
bash scripts/setup_vendor.sh          # Windows: scripts/setup_vendor.ps1
python scripts/make_testdata.py       # 无数据先自测
python scripts/chan_engine.py --symbol TEST --csv testdata.csv
```

数据从哪来：任何日K都行（CSV 万能入口，列：date,open,high,low,close,volume）。推荐接
[同花顺 Financial-API](https://github.com/HiThink-Tech/Financial-API)（免费签 key，自带本地 DuckDB 全市场库，全市场选股就靠它），akshare 等免费源同样能喂。

## 理论原文在哪

缠中说禅《教你炒股票》108 课全文 + 课后回复（缠论补丁的主要载体）的 Markdown 整理版：
[stockServ/chzhshch-108-plus](https://github.com/stockServ/chzhshch-108-plus)；全部 1135 篇博文档案见 [chzhshch.blog](https://chzhshch.blog/)。
本仓库 [references/chanlun-core.md](references/chanlun-core.md) 把 16 项核心概念逐一锚定到具体课号，学缠论也可当索引用。

## 诚实边界（先说清楚，别踩坑）

- 基于**日K**：日-周两级近似缠论，没有分钟级次级别确认——信号是"候选"不是"确认"，最新买卖点次日可能消失（当前帧语义）
- 背驰用 MACD 量化是近似，不是原文的"力度"定义
- **不荐股**：输出只有结构事实、候选与失效条件，没有任何买卖指令；缠论在现代量化市场的超额收益早已衰减，这个工具的价值是**结构坐标系**——帮你把"现在在哪、错了怎么办"说清楚
- 投资有风险，任何输出不构成投资建议

## 深入阅读

- [SKILL.md](SKILL.md) — AI 使用本技能的完整规则（含新手引导流程）
- [references/chanlun-core.md](references/chanlun-core.md) — 缠论 16 项概念清单，逐项锚定 108 课课号
- [references/engine-notes.md](references/engine-notes.md) — 引擎选型、配置陷阱、JSON 契约字段、贡献方向

## License

MIT（计算内核 [chan.py](https://github.com/Vespa314/chan.py) 亦为 MIT）。理论原文版权归缠中说禅（李彪）。
