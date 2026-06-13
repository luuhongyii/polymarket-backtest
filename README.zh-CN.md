# polymarket-backtest

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-pytest-green)](tests)
[![License](https://img.shields.io/badge/license-MIT-black)](LICENSE)
[![Polymarket](https://img.shields.io/badge/data-Polymarket%20public%20APIs-purple)](https://docs.polymarket.com/)

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

面向 Polymarket 策略研究的 point-in-time 回测框架。

用公开 Polymarket 数据、本地 parquet 数据集和避免常见未来函数错误的策略 API，构建、回放并审计预测市场策略。

## 它能做什么

`polymarket-backtest` 是一个独立 Python 离线研究工具包。它不是实盘交易机器人，也不需要私钥。

可以用它来：

- 下载公开 Polymarket 市场元数据和 CLOB 历史价格
- 只用截至当前时间点可见的数据回放策略
- 用延迟、滑点、费用、现金和持仓约束模拟成交
- 对组合盯市，并在二元市场 resolved 后结算
- 针对 complete-set 策略研究回放订单簿快照
- 先保存可复现实验数据集，再运行研究

## 为什么重要

预测市场研究很容易被未来函数污染。API 快照经常包含历史决策时还不可见的字段，简单的同 bar 成交也会悄悄夸大收益。

这个项目关注的是无聊但关键的底层：干净数据、point-in-time 上下文、保守成交模型和可测试的策略接口。

## 功能概览

| 模块 | 已包含 |
| --- | --- |
| 数据摄取 | Gamma 元数据、CLOB 历史价格、Data API trades |
| 时间点安全 | 生命周期事件日历、as-of 上下文、lookahead 检查 |
| 回测 | 离散模拟时钟、策略 hook、组合账本 |
| 成交模型 | 延迟 bar、滑点、费用、现金上限、默认不做空 |
| 分析 | equity curve、fills、PnL、收益率、最大回撤摘要 |
| 订单簿研究 | Up/Down 合并、complete-set 扫描、回放指标 |
| 工程化 | CLI、示例、pytest 测试、MIT 许可证 |

## 项目结构

```text
polymarket-backtest/
├── src/polymarket_backtest/
│   ├── backtest/       # 引擎、组合、成交、订单簿回放
│   ├── data/           # 市场日历、PIT 工具、parquet store
│   ├── clients/        # 公开 Polymarket API client
│   ├── strategy/       # 策略接口和示例
│   ├── audit/          # lookahead 和 paper gate 工具
│   └── examples/       # 本地合成数据集
├── examples/           # 可运行脚本
├── tests/              # 单元测试
└── README.md
```

## 安装

```bash
git clone https://github.com/luuhongyii/polymarket-backtest.git
cd polymarket-backtest
python -m pip install -e ".[dev]"
```

运行 smoke 示例：

```bash
pm-backtest example
```

## 快速开始

```python
from polymarket_backtest.backtest import BacktestEngine, FillModel
from polymarket_backtest.examples.synthetic import build_synthetic_dataset
from polymarket_backtest.strategy.examples import HoldToResolutionExample

calendar, prices = build_synthetic_dataset()

engine = BacktestEngine(
    calendar=calendar,
    prices=prices,
    initial_cash=100.0,
    fill_model=FillModel(slippage_bps=0.0),
)

result = engine.run(HoldToResolutionExample(entry_threshold=0.45, size=10.0))
print(result.summary())
```

示例输出：

```json
{
  "fills": 1,
  "final_equity": 104.0,
  "initial_equity": 99.8,
  "max_drawdown": 0.0,
  "pnl": 4.2,
  "return_pct": 4.21,
  "ticks": 4
}
```

## 下载公开市场数据

Polymarket 的公开 API 通过 Gamma 暴露市场元数据，通过 CLOB 暴露价格和订单簿数据。

```bash
pm-backtest download-market btc-updown-15m-1770000000 --data-dir data/btc-demo
pm-backtest run-prices --data-dir data/btc-demo
```

命令会写入：

- `market_events.parquet`
- `markets_meta.parquet`
- `prices.parquet`
- 回测后的 `equity_curve.parquet`
- 有模拟成交时的 `fills.parquet`

## 策略 API

策略只需要实现一个方法：

```python
from polymarket_backtest.backtest.execution import OrderIntent
from polymarket_backtest.strategy.base import Strategy

class MyStrategy(Strategy):
    def on_tick(self, ctx, portfolio, tradable_condition_ids):
        marks = ctx.last_prices()
        # 这里最多只能看到 timestamp <= ctx.now_ts 的数据。
        return [
            OrderIntent(
                token_id="...",
                condition_id="...",
                outcome_index=0,
                side="BUY",
                shares=10,
                limit_price=0.45,
            )
        ]
```

引擎会在策略决策后应用延迟和成交假设。默认情况下，买单受现金约束，卖单受当前持仓约束。

## 数据来源

| 来源 | 用途 | 鉴权 |
| --- | --- | --- |
| Gamma API | 市场元数据、slug、outcome、生命周期字段 | 公开 |
| CLOB API | 历史价格、订单簿、spread、midpoint 数据 | 研究端点公开 |
| Data API | 公开 trades 和账户公开 activity | 公开 |
| 本地文件 | CSV/parquet 实验数据集 | 本地 |

## 正确性原则

- 不要在模拟循环中直接使用 Gamma 原始的 `closed` 或 `outcomePrices` 字段。
- 先把元数据快照转换为生命周期事件。
- 在 tick `t`，策略只能读取事件时间 `<= t` 的观测。
- 显式建模成交延迟；同 bar 成交是常见的未来函数来源。
- 研究运行前先把下载的数据保存在本地，保证结果可复现。

## 路线图

- 更丰富的订单簿排队模型
- WebSocket capture schema
- 多市场组合约束
- 链上结算数据适配器
- 可复现实例 benchmark 数据集
- 面向 dashboard 的报告导出

## 贡献

欢迎 issue 和 pull request。适合优先贡献的方向包括：

- 新策略示例
- 更多绩效指标
- 更干净的公开数据加载器
- 订单簿回放测试
- 任意语言的文档修正

## 许可证

MIT。见 [LICENSE](LICENSE)。

## Star

如果这个项目对你的 Polymarket 研究有帮助，可以给仓库点一个 star，方便更多研究者找到它。

非投资建议。本软件仅用于研究和教育。
