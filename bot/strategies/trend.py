"""Trend: køb aktier i stærk, stabil optrend og sælg når trenden knækker.

Regler (ikke daytrading – en aktie holdes typisk uger til måneder):
- Momentum-score = gennemsnit af 3- og 6-måneders afkast, divideret med udsvinget (volatilitet).
  Så foretrækkes jævne stigninger frem for vilde hop.
- Køb kun hvis kurs > 50-dages gns. > 200-dages gns. og 6-mdr. afkast > 0.
- Hold op til 10 aktier á ca. 10 % af depotet.
- Sælg ved stop-tab (15 % under toppen siden køb), brud på 200-dages gns.,
  klart brud på 50-dages gns., eller når aktien er røget langt ned i ranglisten.
- En solgt aktie må først købes igen efter 10 dage (undgår at hoppe ind og ud).
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

import pandas as pd

from .. import config
from ..portfolio import affordable, price_dkk
from .base import Order, Strategy

DEFAULTS = dict(
    max_positions=10, weight=0.10, max_weight=0.20, trailing_stop=0.15,
    sma50_break=0.97, drop_rank=30, min_hold_days=20, cooldown_days=10,
)


def indicators(s: pd.Series) -> dict | None:
    s = s.dropna()
    if len(s) < 210:
        return None
    price = float(s.iloc[-1])
    r63 = price / float(s.iloc[-64]) - 1
    r126 = price / float(s.iloc[-127]) - 1
    vol = float(s.pct_change().iloc[-63:].std()) * math.sqrt(252)
    return dict(
        price=price, sma50=float(s.iloc[-50:].mean()), sma200=float(s.iloc[-200:].mean()),
        r63=r63, r126=r126, vol=vol, score=(0.5 * r63 + 0.5 * r126) / max(vol, 0.10),
    )


def pct(x: float) -> str:
    return f"{x * 100:+.1f} %".replace(".", ",")


class TrendStrategy(Strategy):
    def __init__(self, **params):
        super().__init__(
            id="trend", name="Trend",
            description="Køber aktier i stærk og stabil optrend (momentum) og sælger, når trenden knækker.",
            params={**DEFAULTS, **params})

    def decide(self, depot, ctx) -> list[Order]:
        p = self.params
        ind = {t: i for t in config.UNIVERSE if t in ctx.closes
               and (i := indicators(ctx.closes[t])) is not None}
        by_score = sorted(ind, key=lambda t: ind[t]["score"], reverse=True)
        rank = {t: n + 1 for n, t in enumerate(by_score)}
        total = depot.value(ctx.prices, ctx.fx)
        orders: list[Order] = []
        selling: set[str] = set()

        # ---- salg ----
        for t, pos in depot.positions.items():
            if t not in ctx.tradable or t not in ind:
                continue
            i = ind[t]
            held_days = (ctx.now - datetime.fromisoformat(pos.opened)).days
            reason = None
            if i["price"] < pos.peak * (1 - p["trailing_stop"]):
                reason = (f"Stop-tab: kursen er faldet {pct(i['price'] / pos.peak - 1)} fra toppen "
                          f"siden køb (grænse {p['trailing_stop']:.0%}).")
            elif i["price"] < i["sma200"]:
                reason = "Den lange trend er vendt: kursen er under 200-dages gennemsnittet."
            elif i["price"] < i["sma50"] * p["sma50_break"]:
                reason = "Trenden er knækket: kursen er klart under 50-dages gennemsnittet."
            elif rank.get(t, 999) > p["drop_rank"] and held_days >= p["min_hold_days"]:
                reason = (f"Momentum er svækket: nu nr. {rank.get(t)} på ranglisten "
                          f"(sælges når den er under top {p['drop_rank']}).")
            if reason:
                orders.append(Order(t, "SELL", reason))
                selling.add(t)
                continue
            weight = price_dkk(t, ctx.prices, ctx.fx) * pos.shares / total
            if weight > p["max_weight"]:
                excess = pos.shares - math.floor(pos.shares * p["weight"] / weight)
                orders.append(Order(t, "SELL", f"Gevinsthjemtagning: aktien fylder {weight:.0%} af depotet, "
                                    f"skæres ned til ca. {p['weight']:.0%}.", shares=excess))

        # ---- køb ----
        free = p["max_positions"] - (len(depot.positions) - len(selling))
        if free <= 0:
            return orders
        cutoff = ctx.now - timedelta(days=p["cooldown_days"])
        recently_sold = {tr["ticker"] for tr in depot.trades
                         if tr["side"] == "SALG" and datetime.fromisoformat(tr["time"]) > cutoff}
        candidates = [t for t in by_score
                      if t not in depot.positions and t not in recently_sold
                      and ind[t]["price"] > ind[t]["sma50"] > ind[t]["sma200"] and ind[t]["r126"] > 0
                      # For dyre aktier (én aktie koster mere end budgettet) springes over, så pladsen går videre.
                      and affordable(t, ctx.prices, ctx.fx, total * p["weight"])]
        # De bedste kandidater globalt får pladserne; er deres børs lukket, venter pengene til den åbner.
        for t in candidates[:free]:
            if t not in ctx.tradable:
                continue
            i = ind[t]
            orders.append(Order(
                t, "BUY",
                f"Stærk optrend: {pct(i['r126'])} på 6 mdr. og {pct(i['r63'])} på 3 mdr., "
                f"kurs over 50- og 200-dages gennemsnit. Nr. {rank[t]} på momentum-ranglisten.",
                budget_dkk=total * p["weight"]))
        return orders
