"""Depoter og papirhandel (ingen rigtige penge)."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import config
from .market import currency


@dataclass
class Position:
    ticker: str
    shares: int
    cost_dkk: float      # samlet købspris inkl. omkostninger
    opened: str          # tidspunkt for første køb
    peak: float          # højeste kurs (lokal valuta) siden køb, til stop-tab


@dataclass
class Depot:
    id: str
    name: str
    strategy: str
    description: str
    created: str
    cash: float = config.START_CASH_DKK
    start_value: float = config.START_CASH_DKK
    positions: dict[str, Position] = field(default_factory=dict)
    trades: list[dict] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)

    # ---- gem / hent ----
    @classmethod
    def load(cls, path: Path) -> "Depot":
        raw = json.loads(path.read_text())
        raw["positions"] = {t: Position(**p) for t, p in raw["positions"].items()}
        return cls(**raw)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1))

    # ---- værdi ----
    def value(self, prices: dict[str, float], fx: dict[str, float]) -> float:
        total = self.cash
        for t, p in self.positions.items():
            total += p.shares * price_dkk(t, prices, fx, fallback=p.cost_dkk / max(p.shares, 1))
        return total


def price_dkk(ticker, prices, fx, fallback=0.0) -> float:
    if ticker in prices and currency(ticker) in fx:
        return prices[ticker] * fx[currency(ticker)]
    return fallback


def fees_dkk(ticker: str, amount_dkk: float) -> float:
    if currency(ticker) == "DKK":
        return max(config.FEE_DK_MIN, amount_dkk * config.FEE_DK_PCT)
    return max(config.FEE_FOREIGN_MIN, amount_dkk * config.FEE_FOREIGN_PCT) + amount_dkk * config.FX_SPREAD_PCT


def affordable(ticker: str, prices: dict, fx: dict, budget_dkk: float) -> bool:
    """Kan der købes mindst én hel aktie (inkl. kurtage) inden for budgettet?"""
    unit = price_dkk(ticker, prices, fx)
    return unit > 0 and unit + fees_dkk(ticker, unit) <= budget_dkk


def shares_for_budget(ticker: str, unit_dkk: float, budget_dkk: float) -> int:
    """Flest hele aktier der kan købes, så pris + omkostninger <= budget."""
    if unit_dkk <= 0:
        return 0
    n = math.floor(budget_dkk / unit_dkk)
    while n > 0 and n * unit_dkk + fees_dkk(ticker, n * unit_dkk) > budget_dkk:
        n -= 1
    return n


def buy(depot: Depot, ticker: str, shares: int, price: float, fx_rate: float,
        reason: str, now: str) -> dict | None:
    gross = shares * price * fx_rate
    fee = fees_dkk(ticker, gross)
    if shares <= 0 or gross + fee > depot.cash + 1e-6:
        return None
    depot.cash -= gross + fee
    pos = depot.positions.get(ticker)
    if pos:
        pos.shares += shares
        pos.cost_dkk += gross + fee
        pos.peak = max(pos.peak, price)
    else:
        depot.positions[ticker] = Position(ticker, shares, gross + fee, now, price)
    trade = dict(time=now, ticker=ticker, name=config.NAMES.get(ticker, ticker), side="KØB",
                 shares=shares, price=round(price, 4), currency=currency(ticker),
                 amount_dkk=round(gross, 2), fees_dkk=round(fee, 2), reason=reason)
    depot.trades.append(trade)
    return trade


def sell(depot: Depot, ticker: str, shares: int, price: float, fx_rate: float,
         reason: str, now: str) -> dict | None:
    pos = depot.positions.get(ticker)
    if not pos or shares <= 0:
        return None
    shares = min(shares, pos.shares)
    gross = shares * price * fx_rate
    fee = fees_dkk(ticker, gross)
    cost_part = pos.cost_dkk * shares / pos.shares
    pnl = gross - fee - cost_part
    depot.cash += gross - fee
    pos.shares -= shares
    pos.cost_dkk -= cost_part
    if pos.shares == 0:
        del depot.positions[ticker]
    trade = dict(time=now, ticker=ticker, name=config.NAMES.get(ticker, ticker), side="SALG",
                 shares=shares, price=round(price, 4), currency=currency(ticker),
                 amount_dkk=round(gross, 2), fees_dkk=round(fee, 2), reason=reason,
                 pnl_dkk=round(pnl, 2), pnl_pct=round(pnl / cost_part * 100, 2) if cost_part else 0.0)
    depot.trades.append(trade)
    return trade
