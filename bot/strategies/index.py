"""Indeks: køb og hold hele verdensmarkedet. Det er den, de andre skal slå."""
from __future__ import annotations

from .. import config
from ..portfolio import fees_dkk
from .base import Order, Strategy


class IndexStrategy(Strategy):
    def __init__(self):
        super().__init__(
            id="indeks", name="Indeks",
            description="Køber verdensindekset (MSCI World) og holder det. Sammenligningsgrundlag for de andre depoter.")

    def decide(self, depot, ctx) -> list[Order]:
        t = config.BENCHMARK
        if t not in ctx.tradable:
            return []
        # Investér ledige kontanter, når det kan betale sig ift. kurtage.
        if depot.cash < 2_000 or depot.cash < fees_dkk(t, depot.cash) * 20:
            return []
        return [Order(t, "BUY", "Investerer ledige kontanter i verdensindekset og holder det.",
                      budget_dkk=depot.cash)]
