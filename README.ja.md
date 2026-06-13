# polymarket-backtest

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

Polymarket の戦略研究向けのポイントインタイムなバックテストフレームワークです。

このリポジトリは、より大きな研究ワークスペースから再利用可能な Python 部分だけを切り出したものです。取引ボットではなく、秘密鍵も不要です。主な目的は、再現可能なオフライン研究です。

- 市場のクローズや解決情報を過去のシミュレーション tick に漏らさない市場カレンダー
- 公開 Polymarket token 価格向けの CLOB price-history 取り込み
- その時点で見えるデータだけを受け取る戦略インターフェース
- レイテンシ、スリッページ、手数料、現金、ポジション制約を考慮した約定シミュレーション
- ポートフォリオの時価評価と解決時の精算
- 二値 complete-set 戦略向けの注文板リプレイユーティリティ

## このプロジェクトの目的

Polymarket の研究コードは、notebook、API スナップショット、アカウント分析、ペーパートレード用サービスが混ざりがちです。内部では便利ですが、再利用は難しくなります。このパッケージは、再利用できるバックテスト層を実行システムや非公開の研究成果物から分離します。

スコープは意図的に狭くしています。公開市場データとローカル parquet ファイルから実行できる、独立した Python バックテストライブラリです。

## インストール

```bash
git clone https://github.com/luuhongyii/polymarket-backtest.git
cd polymarket-backtest
python -m pip install -e ".[dev]"
```

スモークテスト用の例を実行します。

```bash
pm-backtest example
```

## クイックスタート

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

## 公開市場データの取得

Polymarket の公開市場データ API は、Gamma で市場メタデータを、CLOB で価格と注文板データを提供します。

```bash
pm-backtest download-market btc-updown-15m-1770000000 --data-dir data/btc-demo
pm-backtest run-prices --data-dir data/btc-demo
```

このコマンドは以下を書き込みます。

- `market_events.parquet`
- `markets_meta.parquet`
- `prices.parquet`
- `equity_curve.parquet`
- シミュレーション約定がある場合は `fills.parquet`

## 戦略 API

戦略は 1 つのメソッドを実装します。

```python
from polymarket_backtest.backtest.execution import OrderIntent
from polymarket_backtest.strategy.base import Strategy

class MyStrategy(Strategy):
    def on_tick(self, ctx, portfolio, tradable_condition_ids):
        marks = ctx.last_prices()
        # ここでは timestamp <= ctx.now_ts のデータだけが見えます。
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

エンジンは戦略判断の後にレイテンシと約定条件を適用します。デフォルトでは、買い注文は現金で制限され、売り注文は現在のポジションで制限されます。

## 正しさの原則

- シミュレーションループ内で Gamma の生の `closed` や `outcomePrices` を直接使わない。
- メタデータのスナップショットを先にライフサイクルイベントへ変換する。
- tick `t` では、イベント時刻が `<= t` の観測だけを読む。
- 約定レイテンシを明示的にモデル化する。同一 bar 約定はよくあるルックアヘッドの原因です。
- 研究実行前にデータセットをローカルへ保存し、結果を再現可能にする。

## ロードマップ

- より詳しい注文板キューモデル
- WebSocket キャプチャ schema
- 複数市場のポートフォリオ制約
- オンチェーン解決データのアダプター
- 再現可能な例のための benchmark データセット

投資助言ではありません。このソフトウェアは研究と教育のためのものです。
