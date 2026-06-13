from pathlib import Path

GAMMA_BASE = "https://gamma-api.polymarket.com"
CLOB_BASE = "https://clob.polymarket.com"
DATA_API_BASE = "https://data-api.polymarket.com"

DEFAULT_DATA_DIR = Path("data")
ORDERBOOK_DATA_DIR = DEFAULT_DATA_DIR / "orderbook"
USER_DATA_DIR = DEFAULT_DATA_DIR / "user"
BACKTEST_DATA_DIR = DEFAULT_DATA_DIR / "backtest"
EXAMPLES_DATA_DIR = DEFAULT_DATA_DIR / "examples"
REVERSE_INFRA_DATA_DIR = DEFAULT_DATA_DIR / "reverse_infra"
DEFAULT_REQUEST_DELAY_SEC = 0.35
DEFAULT_PAGE_LIMIT = 100
