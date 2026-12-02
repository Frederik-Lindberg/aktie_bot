"""Skriver docs/data.json, som siden (docs/index.html) viser."""
from __future__ import annotations

import json
from pathlib import Path

from . import config
from .market import currency
from .portfolio import price_dkk


def depot_summary(depot, ctx) -> dict:
    value = depot.value(ctx.prices, ctx.fx)
    positions = []
    for t, p in depot.positions.items():
        v = p.shares * price_dkk(t, ctx.prices, ctx.fx, fallback=p.cost_dkk / p.shares)
        positions.append(dict(
            ticker=t, name=config.NAMES.get(t, t), shares=p.shares,
            price=round(ctx.prices.get(t, 0.0), 2), currency=currency(t),
            value_dkk=round(v, 2), cost_dkk=round(p.cost_dkk, 2),
            pnl_dkk=round(v - p.cost_dkk, 2),
            pnl_pct=round((v / p.cost_dkk - 1) * 100, 2) if p.cost_dkk else 0.0,
            weight_pct=round(v / value * 100, 2) if value else 0.0, opened=p.opened))
    positions.sort(key=lambda x: x["value_dkk"], reverse=True)
    return dict(
        id=depot.id, name=depot.name, description=depot.description, created=depot.created,
        value=round(value, 2), cash=round(depot.cash, 2), start_value=depot.start_value,
        return_pct=round((value / depot.start_value - 1) * 100, 2),
        fees_total=round(sum(tr["fees_dkk"] for tr in depot.trades), 2),
        n_trades=len(depot.trades),
        history=[dict(t=h["time"], v=h["value"]) for h in depot.history],
        positions=positions, trades=list(reversed(depot.trades))[:100])


def build(depots, ctx, path: Path) -> None:
    data = dict(generated=ctx.now.isoformat(), benchmark="indeks",
                tradable=len(ctx.tradable), depots=[depot_summary(d, ctx) for d in depots])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1))
