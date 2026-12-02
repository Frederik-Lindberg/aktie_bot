from datetime import timedelta

import numpy as np
import pytest

from bot import news
from bot.portfolio import buy
from bot.strategies.experts import ExpertStrategy
from bot.strategies.quality import QualityStrategy
from bot.strategies.ranked import percentile_ranks
from test_bot import NOW, make_ctx, new_depot

FLAT = np.linspace(100, 110, 260)


def research(**over):
    base = dict(roe=0.15, margin=0.10, de=80, rev_growth=0.05, earn_growth=0.05, pe_fwd=20, fcf_yield=0.04,
                rec_mean=2.5, n_analysts=10, target=115.0, revisions_30d=None, insider_net=None)
    return {**base, **over}


def test_percentile_ranks():
    r = percentile_ranks({"a": 1, "b": 2, "c": None})
    assert r["b"] > r["a"] and r["c"] == 0.5
    assert percentile_ranks({"a": 1, "b": 2}, higher_is_better=False)["a"] == 1.0


def test_quality_prefers_profitable_cheap_company():
    ctx = make_ctx({"AAPL": FLAT, "MSFT": FLAT, "KO": FLAT})
    ctx.research = {
        "AAPL": research(roe=0.40, margin=0.30, de=20, pe_fwd=12, fcf_yield=0.08),   # god og billig
        "MSFT": research(roe=0.05, margin=0.02, de=300, pe_fwd=60, fcf_yield=0.01),  # svag og dyr
        "KO": research(),
    }
    s = QualityStrategy(max_positions=1)
    orders = s.decide(new_depot(), ctx)
    assert [(o.ticker, o.side) for o in orders] == [("AAPL", "BUY")]
    assert "egenkapitalforrentning 40 %" in orders[0].reason


def test_quality_skips_free_fall():
    crash = np.concatenate([np.full(200, 100.0), np.linspace(100, 60, 60)])
    ctx = make_ctx({"AAPL": crash})
    ctx.research = {"AAPL": research(roe=0.4)}
    assert QualityStrategy().decide(new_depot(), ctx) == []


def test_experts_buy_and_reason():
    ctx = make_ctx({"AAPL": FLAT, "MSFT": FLAT})
    ctx.research = {"AAPL": research(rec_mean=1.6, n_analysts=30, target=140.0, revisions_30d=3),
                    "MSFT": research(rec_mean=3.2, n_analysts=30, target=100.0)}
    ctx.news = {"AAPL": {"score": 0.6, "summary": "Stærkt regnskab"}}
    orders = ExpertStrategy().decide(new_depot(), ctx)
    assert [(o.ticker, o.side) for o in orders] == [("AAPL", "BUY")]
    assert "30 analytikere" in orders[0].reason and "Stærkt regnskab" in orders[0].reason


def test_experts_sell_on_bad_news():
    ctx = make_ctx({"AAPL": FLAT})
    ctx.research = {"AAPL": research(rec_mean=1.6, target=140.0)}
    ctx.news = {"AAPL": {"score": -0.8, "summary": "Svindelanklage"}}
    d = new_depot()
    buy(d, "AAPL", 5, 100.0, 7.0, "x", (NOW - timedelta(days=3)).isoformat())
    orders = ExpertStrategy().decide(d, ctx)
    assert orders[0].side == "SELL" and "Svindelanklage" in orders[0].reason


def test_news_candidates_include_holdings():
    ctx = make_ctx({"AAPL": FLAT})
    ctx.research = {"AAPL": research()}
    d = new_depot()
    buy(d, "NVDA", 1, 100.0, 7.0, "x", NOW.isoformat())
    assert ExpertStrategy().news_candidates(d, ctx)[:2] == ["NVDA", "AAPL"]


def test_news_without_key_does_nothing(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(news, "CACHE", tmp_path / "news.json")
    assert news.load(["AAPL"], NOW) == {}
    assert not (tmp_path / "news.json").exists()


def test_news_uses_claude_once_per_day(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(news, "CACHE", tmp_path / "news.json")
    monkeypatch.setattr(news, "headlines", lambda t, now: [f"- {t} hæver forventningerne"])
    calls = []
    monkeypatch.setattr(news, "ask_claude", lambda blocks: calls.append(blocks) or
                        {t: {"score": 0.5, "summary": "God nyhed"} for t in blocks})
    assert news.load(["AAPL", "MSFT"], NOW)["AAPL"]["score"] == 0.5
    assert news.load(["AAPL", "MSFT"], NOW + timedelta(hours=3))["MSFT"]["summary"] == "God nyhed"
    assert len(calls) == 1


def wiggle(level, amp, n=260, seed=0):
    rng = np.random.default_rng(seed)
    return level * np.exp(np.cumsum(rng.normal(0.0005, amp, n)))


def test_expensive_stock_does_not_block_slot():
    # RMS.PA: én aktie koster ~15.000 kr. > 10 % af depotet -> springes over, næste kandidat købes
    ctx = make_ctx({"RMS.PA": np.full(260, 2000.0), "AAPL": FLAT})
    ctx.research = {"RMS.PA": research(roe=0.5, margin=0.4, pe_fwd=10, fcf_yield=0.1),
                    "AAPL": research()}
    orders = QualityStrategy(max_positions=1, vol_sizing=False).decide(new_depot(), ctx)
    assert [o.ticker for o in orders] == ["AAPL"]


def test_trend_skips_expensive_stock():
    from bot.strategies.trend import TrendStrategy
    up = np.linspace(100, 200, 260) * (1 + 0.005 * np.sin(np.arange(260)))
    ctx = make_ctx({"RMS.PA": up * 15, "AAPL": up * 0.99})
    orders = TrendStrategy(max_positions=1).decide(new_depot(), ctx)
    assert [o.ticker for o in orders] == ["AAPL"]


def test_vol_sizing_gives_calm_stock_more():
    calm, wild = wiggle(100, 0.005, seed=1), wiggle(100, 0.03, seed=2)
    ctx = make_ctx({"KO": calm, "AMD": wild, "PG": wiggle(100, 0.012, seed=3)})
    s = QualityStrategy()
    w_calm, w_wild = s.target_weight("KO", ctx), s.target_weight("AMD", ctx)
    assert w_calm == pytest.approx(0.14) and w_wild == pytest.approx(0.06)
    ctx.research = {"KO": research(roe=0.4, margin=0.3), "AMD": research(), "PG": research()}
    buy_ko = next(o for o in s.decide(new_depot(), ctx) if o.ticker == "KO")
    assert buy_ko.budget_dkk == pytest.approx(14_000) and "roligere end gennemsnittet" in buy_ko.reason
