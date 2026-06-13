# polymarket-backtest

[English](README.md) | [中文](README.zh-CN.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md)

Framework de backtesting point-in-time para investigación de estrategias en Polymarket.

Este repositorio es una extracción limpia en Python desde un espacio de investigación más grande. No es un bot de trading y no requiere claves privadas. El objetivo es investigación offline reproducible:

- calendarios de mercado point-in-time para no filtrar campos de cierre o resolución en ticks anteriores
- ingesta de CLOB price-history para precios públicos de tokens de Polymarket
- interfaz de estrategia que recibe solo datos visibles hasta el momento actual
- simulación de fills con latencia, slippage, fees, cash y restricciones de posición
- marcado de portafolio y liquidación por resolución
- utilidades de replay de order book para estrategias binarias de complete-set

## Por Qué Existe

El código de investigación de Polymarket suele mezclar notebooks, snapshots de API, análisis de cuentas y servicios de paper trading. Eso puede ser útil internamente, pero es difícil de reutilizar. Este paquete separa la capa reusable de backtesting de los sistemas de ejecución y de artefactos privados de investigación.

El alcance es intencionalmente estrecho: una librería Python independiente que puede correr con datos públicos de mercado y archivos parquet locales.

## Instalación

```bash
git clone https://github.com/luuhongyii/polymarket-backtest.git
cd polymarket-backtest
python -m pip install -e ".[dev]"
```

Ejecuta el ejemplo básico:

```bash
pm-backtest example
```

## Inicio Rápido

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

## Descargar Datos Públicos de Mercado

Las APIs públicas de datos de Polymarket exponen metadatos de mercado mediante Gamma y datos de precios y order book mediante CLOB.

```bash
pm-backtest download-market btc-updown-15m-1770000000 --data-dir data/btc-demo
pm-backtest run-prices --data-dir data/btc-demo
```

El comando escribe:

- `market_events.parquet`
- `markets_meta.parquet`
- `prices.parquet`
- `equity_curve.parquet`
- `fills.parquet` cuando existen fills simulados

## API de Estrategias

Las estrategias implementan un método:

```python
from polymarket_backtest.backtest.execution import OrderIntent
from polymarket_backtest.strategy.base import Strategy

class MyStrategy(Strategy):
    def on_tick(self, ctx, portfolio, tradable_condition_ids):
        marks = ctx.last_prices()
        # Aquí solo son visibles los datos con timestamp <= ctx.now_ts.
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

El motor aplica latencia y supuestos de ejecución después de la decisión de la estrategia. Por defecto, las compras se limitan por cash y las ventas por la posición actual.

## Principios de Corrección

- No uses los campos crudos `closed` u `outcomePrices` de Gamma dentro del loop de simulación.
- Convierte primero los snapshots de metadatos en eventos de ciclo de vida.
- En el tick `t`, las estrategias solo deben leer observaciones con tiempo de evento `<= t`.
- Modela la latencia de fill explícitamente; los fills en la misma barra son una fuente común de lookahead.
- Guarda los datasets descargados localmente antes de correr investigación para que los resultados sean reproducibles.

## Roadmap

- modelos de cola de order book más ricos
- schema de captura WebSocket
- restricciones de portafolio multi-mercado
- adaptadores de resolución on-chain
- datasets benchmark para ejemplos reproducibles

No es asesoramiento financiero. Este software es para investigación y educación.
