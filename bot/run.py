"""Én kørsel: hent kurser, lad hvert depot træffe beslutninger, gem og opdatér siden.

Brug:  python -m bot.run              (normal kørsel)
       python -m bot.run --dry-run    (vis beslutninger uden at gemme)
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from . import config, market, news, research, site
from .portfolio import Depot, buy, price_dkk, sell, shares_for_budget
from .strategies import STRATEGIES
from .strategies.base import Context

ROOT = Path(__file__).resolve().parent.parent
DEPOT_DIR = ROOT / "data" / "depoter"


def build_context(now: datetime) -> Context:
    tickers = list(config.UNIVERSE) + [config.BENCHMARK]
    closes = market.fetch_closes(tickers)
    fx = market.fetch_fx()
    prices, tradable = {}, set()
    for t in closes.columns:
        s = closes[t].dropna()
        if not len(s):
            continue
        prices[t] = float(s.iloc[-1])
        fresh = s.index[-1].date() == market.local_date(t, now)
        if fresh and market.is_open(t, now) and market.currency(t) in fx:
            tradable.add(t)
    return Context(now=now, closes=closes, prices=prices, fx=fx, tradable=tradable)


def load_depot(strategy, now_iso: str) -> Depot:
    path = DEPOT_DIR / f"{strategy.id}.json"
    if path.exists():
        return Depot.load(path)
    return Depot(id=strategy.id, name=strategy.name, strategy=type(strategy).__name__,
                 description=strategy.description, created=now_iso)


def run_depot(strategy, depot: Depot, ctx: Context, now_iso: str) -> list[dict]:
    # Opdatér højeste kurs siden køb (bruges til stop-tab).
    for t, pos in depot.positions.items():
        if t in ctx.prices:
            pos.peak = max(pos.peak, ctx.prices[t])

    orders = strategy.decide(depot, ctx)
    done = []
    for o in [o for o in orders if o.side == "SELL"]:
        pos = depot.positions.get(o.ticker)
        if pos and o.ticker in ctx.tradable:
            tr = sell(depot, o.ticker, o.shares or pos.shares, ctx.prices[o.ticker],
                      ctx.fx[market.currency(o.ticker)], o.reason, now_iso)
            if tr:
                done.append(tr)
    for o in [o for o in orders if o.side == "BUY"]:
        if o.ticker not in ctx.tradable:
            continue
        unit = price_dkk(o.ticker, ctx.prices, ctx.fx)
        n = shares_for_budget(o.ticker, unit, min(o.budget_dkk or 0, depot.cash))
        tr = buy(depot, o.ticker, n, ctx.prices[o.ticker], ctx.fx[market.currency(o.ticker)],
                 o.reason, now_iso) if n else None
        if tr:
            done.append(tr)

    depot.history.append(dict(time=now_iso, value=round(depot.value(ctx.prices, ctx.fx), 2),
                              cash=round(depot.cash, 2)))
    return done


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="vis beslutninger uden at gemme")
    args = ap.parse_args(argv)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    now_iso = now.isoformat()
    ctx = build_context(now)
    print(f"{now_iso}: {len(ctx.prices)} kurser, {len(ctx.tradable)} handelbare lige nu")
    ctx.research = research.load(ctx.fx, now)

    loaded = [(s, load_depot(s, now_iso)) for s in STRATEGIES]
    wanted = [t for s, d in loaded if hasattr(s, "news_candidates") for t in s.news_candidates(d, ctx)]
    ctx.news = news.load(list(dict.fromkeys(wanted)), now)
    if not news.available():
        print("  nyheder: ingen ANTHROPIC_API_KEY – Ekspert-depotet bruger kun analytikere og insidere")

    depots = []
    for strategy, depot in loaded:
        trades = run_depot(strategy, depot, ctx, now_iso)
        value = depot.history[-1]["value"]
        print(f"  {depot.name}: {len(trades)} handler, værdi {value:,.0f} kr.")
        for tr in trades:
            print(f"    {tr['side']} {tr['shares']} {tr['name']} – {tr['reason']}")
        if not args.dry_run:
            depot.save(DEPOT_DIR / f"{depot.id}.json")
        depots.append(depot)

    if not args.dry_run:
        site.build(depots, ctx, ROOT / "docs" / "data.json")


if __name__ == "__main__":
    main()
