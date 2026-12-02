"""Fælles ramme for strategier, der giver hver aktie en score og holder de bedste.

Underklasser angiver:
- score(t, ctx) -> float | None         (højere = bedre; None = ingen data)
- can_buy(t, ctx) -> bool               (ekstra krav før køb)
- buy_reason(t, rank, ctx) -> str
- extra_sell_reason(t, pos, rank, ctx, held_days) -> str | None

Rammen står for: rangliste, stop-tab, salg når aktien falder langt ned ad listen
(med minimum-ejertid, så den ikke handler for tit), beskæring af for store positioner,
karantæne efter salg og reservering af pladser til aktier, hvis børs er lukket.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

import pandas as pd

from .. import config
from ..portfolio import price_dkk
from .base import Order, Strategy

RANKED_DEFAULTS = dict(
    max_positions=10, weight=0.10, max_weight=0.20, trailing_stop=0.20,
    drop_rank=30, min_hold_days=20, cooldown_days=10,
)


def pct(x: float, d: int = 1) -> str:
    return f"{x * 100:+.{d}f} %".replace(".", ",")


def num(x: float, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def percentile_ranks(values: dict[str, float | None], higher_is_better=True) -> dict[str, float]:
    """0..1, hvor 1 er bedst. Manglende værdier får 0,5 (neutral)."""
    s = pd.Series({k: v for k, v in values.items() if v is not None}, dtype=float)
    out = {k: 0.5 for k in values}
    if len(s) > 1:
        r = s.rank(pct=True, ascending=higher_is_better)
        out.update(r.to_dict())
    return out


def momentum(closes: pd.Series) -> dict | None:
    s = closes.dropna()
    if len(s) < 130:
        return None
    price = float(s.iloc[-1])
    return dict(r63=price / float(s.iloc[-64]) - 1, r126=price / float(s.iloc[-127]) - 1,
                sma200=float(s.iloc[-200:].mean()) if len(s) >= 200 else None)


class RankedStrategy(Strategy):
    def prepare(self, ctx) -> None:
        """Kaldes én gang pr. kørsel før score(); brug den til at forberede ranglister."""

    def score(self, t, ctx) -> float | None:
        raise NotImplementedError

    def can_buy(self, t, ctx) -> bool:
        return True

    def buy_reason(self, t, rank, ctx) -> str:
        raise NotImplementedError

    def extra_sell_reason(self, t, pos, rank, ctx, held_days) -> str | None:
        return None

    def ranking(self, ctx) -> list[str]:
        self.prepare(ctx)
        scores = {t: s for t in config.UNIVERSE if (s := self.score(t, ctx)) is not None}
        self.scores = scores
        return sorted(scores, key=scores.get, reverse=True)

    def decide(self, depot, ctx) -> list[Order]:
        p = self.params
        ranked = self.ranking(ctx)
        rank = {t: n + 1 for n, t in enumerate(ranked)}
        total = depot.value(ctx.prices, ctx.fx)
        orders: list[Order] = []
        selling: set[str] = set()

        for t, pos in depot.positions.items():
            if t not in ctx.tradable or t not in ctx.prices:
                continue
            price = ctx.prices[t]
            held_days = (ctx.now - datetime.fromisoformat(pos.opened)).days
            r = rank.get(t, 999)
            reason = None
            if price < pos.peak * (1 - p["trailing_stop"]):
                reason = (f"Stop-tab: kursen er faldet {pct(price / pos.peak - 1)} fra toppen siden køb "
                          f"(grænse {p['trailing_stop']:.0%}).")
            else:
                reason = self.extra_sell_reason(t, pos, r, ctx, held_days)
            if not reason and r > p["drop_rank"] and held_days >= p["min_hold_days"]:
                reason = (f"Ikke længere blandt de bedste: nu nr. {r if r < 999 else '–'} på ranglisten "
                          f"(sælges uden for top {p['drop_rank']}).")
            if reason:
                orders.append(Order(t, "SELL", reason))
                selling.add(t)
                continue
            weight = price_dkk(t, ctx.prices, ctx.fx) * pos.shares / total
            if weight > p["max_weight"]:
                excess = pos.shares - math.floor(pos.shares * p["weight"] / weight)
                orders.append(Order(t, "SELL", f"Gevinsthjemtagning: aktien fylder {weight:.0%} af depotet, "
                                    f"skæres ned til ca. {p['weight']:.0%}.", shares=excess))

        free = p["max_positions"] - (len(depot.positions) - len(selling))
        if free <= 0:
            return orders
        cutoff = ctx.now - timedelta(days=p["cooldown_days"])
        recently_sold = {tr["ticker"] for tr in depot.trades
                         if tr["side"] == "SALG" and datetime.fromisoformat(tr["time"]) > cutoff}
        candidates = [t for t in ranked if t not in depot.positions and t not in recently_sold
                      and t in ctx.prices and self.can_buy(t, ctx)]
        # De bedste kandidater globalt får pladserne; er deres børs lukket, venter pengene til den åbner.
        for t in candidates[:free]:
            if t in ctx.tradable:
                orders.append(Order(t, "BUY", self.buy_reason(t, rank[t], ctx), budget_dkk=total * p["weight"]))
        return orders
