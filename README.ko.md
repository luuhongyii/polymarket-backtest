# polymarket-backtest

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

Polymarket 전략 연구를 위한 point-in-time 백테스트 프레임워크입니다.

이 저장소는 더 큰 연구 작업공간에서 재사용 가능한 Python 부분만 깔끔하게 추출한 것입니다. 거래 봇이 아니며 개인 키도 필요하지 않습니다. 목표는 재현 가능한 오프라인 연구입니다.

- 과거 시뮬레이션 tick 에 닫힘 또는 정산 정보가 새지 않도록 하는 시장 캘린더
- 공개 Polymarket token 가격을 위한 CLOB price-history 수집
- 현재 시점까지 관측 가능한 데이터만 받는 전략 인터페이스
- 지연, 슬리피지, 수수료, 현금, 포지션 제약을 반영한 체결 시뮬레이션
- 포트폴리오 평가와 정산 처리
- binary complete-set 전략을 위한 order-book replay 도구

## 왜 만들었나요

Polymarket 연구 코드는 notebook, API 스냅샷, 계정 분석, paper-trading 서비스를 함께 섞는 경우가 많습니다. 내부에서는 편리하지만 재사용하기 어렵습니다. 이 패키지는 재사용 가능한 백테스트 레이어를 실행 시스템과 비공개 연구 산출물에서 분리합니다.

범위는 의도적으로 좁습니다. 공개 시장 데이터와 로컬 parquet 파일로 실행할 수 있는 독립 Python 백테스트 라이브러리입니다.

## 설치

```bash
git clone https://github.com/luuhongyii/polymarket-backtest.git
cd polymarket-backtest
python -m pip install -e ".[dev]"
```

smoke 예제를 실행합니다.

```bash
pm-backtest example
```

## 빠른 시작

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

## 공개 시장 데이터 다운로드

Polymarket 공개 시장 데이터 API 는 Gamma 를 통해 시장 메타데이터를, CLOB 를 통해 가격과 주문장 데이터를 제공합니다.

```bash
pm-backtest download-market btc-updown-15m-1770000000 --data-dir data/btc-demo
pm-backtest run-prices --data-dir data/btc-demo
```

명령은 다음 파일을 씁니다.

- `market_events.parquet`
- `markets_meta.parquet`
- `prices.parquet`
- `equity_curve.parquet`
- 시뮬레이션 체결이 있으면 `fills.parquet`

## 전략 API

전략은 하나의 메서드만 구현하면 됩니다.

```python
from polymarket_backtest.backtest.execution import OrderIntent
from polymarket_backtest.strategy.base import Strategy

class MyStrategy(Strategy):
    def on_tick(self, ctx, portfolio, tradable_condition_ids):
        marks = ctx.last_prices()
        # 여기서는 timestamp <= ctx.now_ts 인 데이터만 볼 수 있습니다.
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

엔진은 전략 결정 이후 지연과 체결 가정을 적용합니다. 기본적으로 매수 주문은 현금으로 제한되고, 매도 주문은 현재 포지션으로 제한됩니다.

## 정확성 원칙

- 시뮬레이션 루프 안에서 Gamma 원본 `closed` 또는 `outcomePrices` 필드를 직접 사용하지 않습니다.
- 메타데이터 스냅샷을 먼저 lifecycle event 로 변환합니다.
- tick `t` 에서 전략은 이벤트 시간이 `<= t` 인 관측치만 읽어야 합니다.
- 체결 지연을 명시적으로 모델링합니다. 같은 bar 체결은 흔한 lookahead 원인입니다.
- 연구 실행 전에 다운로드한 데이터셋을 로컬에 저장해 결과를 재현 가능하게 만듭니다.

## 로드맵

- 더 정교한 order-book queue 모델
- WebSocket capture schema
- 다중 시장 포트폴리오 제약
- 온체인 정산 데이터 어댑터
- 재현 가능한 예제를 위한 benchmark 데이터셋

투자 조언이 아닙니다. 이 소프트웨어는 연구와 교육 목적입니다.
