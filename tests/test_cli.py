import json

from polymarket_backtest.cli import main


def test_cli_example_smoke(capsys):
    assert main(["example"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ticks"] > 0
    assert payload["fills"] == 1
