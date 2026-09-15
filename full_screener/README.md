# 港股全量选股器（full_screener）

基于 `stock-t-assistant` 的量价体系扩展，自包含、不依赖 MySQL/akshare 的全量港股选股器。

## 核心思路：两级漏斗 + 六大维度

```
全量港股快照(东财 ulist，一次请求 ~2600 支)
   │  一级初筛：排除仙股(<0.5元)、停牌、低成交额(<500万)
   ▼
候选池(Top 200，按量比×涨幅×成交额排序)
   │  二级深筛：逐支拉腾讯K线(120天) → 指标 + 盈亏比 + 打分
   ▼
分级结论：⭐重点买入 / 买入观察 / 观望 / 回避
```

## 六大维度打分（权重可调，见 config.py）

| 维度 | 权重 | 依据 |
|------|------|------|
| 量价技术面 | 30% | 均线多头、涨放量跌缩量、量比、RSI、MACD、背离 |
| 盈亏比 | 30% | 支撑/阻力/止损/目标，**盈亏比≥3 才算好牌** |
| 板块强弱 | 15% | 所属板块平均涨跌幅排名 |
| 资金流 | 15% | 量比异动、换手率、南向资金净流入 |
| 大盘环境 | 10% | 恒指趋势/RSI（偏强/中性/偏弱） |

## 盈亏比 = 小钱套大钱

这是整套选股器的灵魂，来自一句投资原则：

> 不是赌它一定涨，而是用小钱试错，趋势对了赚大的，趋势错了亏小的。

```
support    = max(近20日最低价, MA20)     # 贴支撑
resistance = 近60日最高价                # 远离阻力
stop_loss  = support × (1 - 3%)          # 支撑下方留缓冲
rr_ratio   = (resistance - 现价) / (现价 - stop_loss)   # ≥3 才动手
```

位置决定赔率：同一支票，$105 贴支撑买是 7.5:1，$150 追高买只剩 1.25:1。

## 安装 & 运行

依赖仅 `requests` + `pandas`（`stock-t-assistant` 已有）：

```bash
cd /Users/wyf/my_works/stock-t-assistant/full_screener

python main.py                 # 全量筛选（深筛 200 支，约 5-8 分钟）
python main.py --limit 20      # 快速测试（深筛 20 支）
python main.py --watchlist     # 只看白名单重点票（小米/药明/腾讯...）
```

各模块可单独自测：

```bash
python data_source.py   # 数据源连通性
python indicators.py    # 指标计算
python risk_reward.py   # 盈亏比
python scoring.py       # 打分
```

## 白名单（对话中人工确认的重点票）

`config.py` 里的 `WATCHLIST`，包含小米集团、药明生物、腾讯、药明康德、泰格医药，
每次运行会单独输出它们的打分对照，与全量结果互相对照。

## 目录结构

```
full_screener/
├── config.py         # 所有可调参数（权重/阈值/白名单/板块映射）
├── data_source.py    # 数据源（东财快照 + 腾讯K线 + 恒指 + 南向资金）
├── indicators.py     # 技术指标（纯函数）
├── risk_reward.py    # 盈亏比计算
├── scoring.py        # 六维打分 + 结论
└── main.py           # 主入口 + 报告输出
```

## 免责声明

本工具仅用于量化选股研究与学习，输出结果不构成任何投资建议。股市有风险，下单自负盈亏。
