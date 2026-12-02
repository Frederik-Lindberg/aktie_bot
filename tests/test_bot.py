from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from bot import market
from bot.portfolio import Depot, buy, fees_dkk, sell, shares_for_budget
from bot.strategies.base import Context
from bot.strategies.index import IndexStrategy
from bot.strategies.trend import TrendStrategy

NOW = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)  # onsdag 16:00 i København


def new_depot():
    return Depot(id="t", name="T", strategy="x", description="", created=NOW.isoformat())


def test_fees():
    assert fees_dkk("NOVO-B.CO", 10_000) == 29          # minimum
    assert fees_dkk("NOVO-B.CO", 100_000) == pytest.approx(100)
    assert fees_dkk("AAPL", 10_000) == pytest.approx(49 + 25)  # min + 0,25 % valuta


def test_buy_sell_accounting():
    d = new_depot()
    buy(d, "AAPL", 10, 200.0, 7.0, "test", NOW.isoformat())   # 14.000 kr.
    fee_in = fees_dkk("AAPL", 14_000)
    assert d.cash == pytest.approx(100_000 - 14_000 - fee_in)
    tr = sell(d, "AAPL", 10, 220.0, 7.0, "test", NOW.isoformat())  # 15.400 kr.
    fee_out = fees_dkk("AAPL", 15_400)
    assert "AAPL" not in d.positions
    assert tr["pnl_dkk"] == pytest.approx(15_400 - fee_out - 14_000 - fee_in, abs=0.01)
    assert d.cash == pytest.approx(100_000 + tr["pnl_dkk"], abs=0.01)


def test_cannot_overspend():
    d = new_depot()
    assert buy(d, "AAPL", 1000, 200.0, 7.0, "for meget", NOW.isoformat()) is None
    n = shares_for_budget("AAPL", 1400.0, 10_000)
    assert n * 1400 + fees_dkk("AAPL", n * 1400) <= 10_000
    assert (n + 1) * 1400 + fees_dkk("AAPL", (n + 1) * 1400) > 10_000


def test_market_hours():
    assert market.is_open("NOVO-B.CO", NOW)                      # 16:00 CPH
    assert not market.is_open("NOVO-B.CO", NOW + timedelta(hours=2))  # 18:00 CPH
    assert market.is_open("AAPL", NOW)                           # 10:00 NY
    assert not market.is_open("AAPL", NOW - timedelta(hours=1))  # 09:00 NY, før åbning
    assert not market.is_open("AAPL", NOW + timedelta(days=3))   # lørdag


def make_ctx(series: dict[str, np.ndarray], tradable=None):
    idx = pd.bdate_range(end="2026-12-02", periods=260)
    closes = pd.DataFrame({t: v for t, v in series.items()}, index=idx)
    prices = {t: float(v[-1]) for t, v in series.items()}
    fx = {"DKK": 1.0, "USD": 7.0, "EUR": 7.46, "CHF": 8.1, "SEK": 0.67, "NOK": 0.7}
    return Context(NOW, closes, prices, fx, set(tradable if tradable is not None else series))


def test_trend_buys_uptrend_not_downtrend():
    up = np.linspace(100, 200, 260) * (1 + 0.005 * np.sin(np.arange(260)))
    down = np.linspace(200, 100, 260)
    ctx = make_ctx({"AAPL": up, "MSFT": down})
    orders = TrendStrategy().decide(new_depot(), ctx)
    assert [(o.ticker, o.side) for o in orders] == [("AAPL", "BUY")]
    assert orders[0].budget_dkk == pytest.approx(10_000)


def test_trend_waits_when_market_closed():
    up = np.linspace(100, 200, 260) * (1 + 0.005 * np.sin(np.arange(260)))
    ctx = make_ctx({"AAPL": up}, tradable=set())
    assert TrendStrategy().decide(new_depot(), ctx) == []


def test_trend_trailing_stop():
    s = np.concatenate([np.linspace(100, 200, 250), np.linspace(200, 165, 10)])
    ctx = make_ctx({"AAPL": s})
    d = new_depot()
    buy(d, "AAPL", 5, 150.0, 7.0, "x", (NOW - timedelta(days=30)).isoformat())
    d.positions["AAPL"].peak = 200.0
    orders = TrendStrategy().decide(d, ctx)
    assert orders and orders[0].side == "SELL" and "Stop-tab" in orders[0].reason


def test_index_invests_cash():
    ctx = make_ctx({"EUNL.DE": np.linspace(100, 130, 260)})
    orders = IndexStrategy().decide(new_depot(), ctx)
    assert len(orders) == 1 and orders[0].budget_dkk == 100_000
