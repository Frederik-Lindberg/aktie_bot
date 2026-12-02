from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd


@dataclass
class Context:
    now: datetime
    closes: pd.DataFrame            # daglige lukkekurser, kolonne pr. ticker
    prices: dict[str, float]        # seneste kurs i lokal valuta
    fx: dict[str, float]            # valuta -> DKK
    tradable: set[str]              # tickers hvis børs er åben og har frisk kurs nu
    research: dict = field(default_factory=dict)  # nøgletal/analytikere pr. ticker (bot.research)
    news: dict = field(default_factory=dict)      # nyhedsstemning pr. ticker (bot.news)


@dataclass
class Order:
    ticker: str
    side: str                       # "BUY" eller "SELL"
    reason: str
    shares: int | None = None       # ved salg (None = alle)
    budget_dkk: float | None = None  # ved køb


@dataclass
class Strategy:
    id: str = ""
    name: str = ""
    description: str = ""
    params: dict = field(default_factory=dict)

    def decide(self, depot, ctx: Context) -> list[Order]:
        raise NotImplementedError
