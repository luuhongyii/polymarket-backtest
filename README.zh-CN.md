# polymarket-backtest

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

面向 Polymarket 策略研究的时间点安全回测框架。

这个仓库是从更大的研究工作区中抽取出来的干净 Python 包。它不是交易机器人，也不需要私钥。重点是可复现的离线研究：

- 时间点安全的市场日历，避免在早期模拟 tick 中泄漏已关闭或已结算字段
- 基于公开 Polymarket token 价格的 CLOB price-history 数据摄取
- 策略接口只接收截至当前时间点可见的数据
- 支持延迟、滑点、费用、现金和持仓约束的成交模拟
- 组合盯市和结算处理
- 面向二元 complete-set 策略的订单簿回放工具

## 为什么做这个项目

Polymarket 研究代码经常把 notebook、API 快照、账户分析和纸交易服务混在一起。内部使用很方便，但外部复用很难。这个包把可复用的回测层和执行系统、私有研究产物分离开来。

项目范围刻意保持窄：一个可以基于公开市场数据和本地 parquet 文件运行的独立 Python 回测库。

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

## 下载公开市场数据

Polymarket 的公开市场数据 API 通过 Gamma 暴露市场元数据，通过 CLOB 暴露价格和订单簿数据。例如：

```bash
pm-backtest download-market btc-updown-15m-1770000000 --data-dir data/btc-demo
pm-backtest run-prices --data-dir data/btc-demo
```

命令会写入：

- `market_events.parquet`
- `markets_meta.parquet`
- `prices.parquet`
- `equity_curve.parquet`
- 有模拟成交时写入 `fills.parquet`

## 策略接口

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

引擎会在策略决策之后应用延迟和成交假设。默认情况下，买单会受现金约束，卖单会受当前持仓约束。

## 正确性原则

- 不要在模拟循环中直接使用 Gamma 原始的 `closed` 或 `outcomePrices` 字段。
- 先把元数据快照转换为生命周期事件。
- 在 tick `t`，策略只能读取事件时间 `<= t` 的观测。
- 显式建模成交延迟；同一根 bar 成交是常见的未来函数来源。
- 研究运行前先把下载的数据保存在本地，保证结果可复现。

## 路线图

- 更丰富的订单簿排队模型
- WebSocket 捕获 schema
- 多市场组合约束
- 链上结算数据适配器
- 可复现实例的 benchmark 数据集

非投资建议。本软件仅用于研究和教育。
