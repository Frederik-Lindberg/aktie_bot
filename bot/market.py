"""Kurser, valuta og børsernes åbningstider."""
from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

# suffix -> (valuta, tidszone, åbner, lukker)
EXCHANGES = {
    ".CO": ("DKK", "Europe/Copenhagen", time(9, 0), time(17, 0)),
    ".DE": ("EUR", "Europe/Berlin", time(9, 0), time(17, 30)),
    ".PA": ("EUR", "Europe/Paris", time(9, 0), time(17, 30)),
    ".AS": ("EUR", "Europe/Amsterdam", time(9, 0), time(17, 30)),
    ".MI": ("EUR", "Europe/Rome", time(9, 0), time(17, 30)),
    ".MC": ("EUR", "Europe/Madrid", time(9, 0), time(17, 30)),
    ".SW": ("CHF", "Europe/Zurich", time(9, 0), time(17, 30)),
    ".ST": ("SEK", "Europe/Stockholm", time(9, 0), time(17, 30)),
    ".OL": ("NOK", "Europe/Oslo", time(9, 0), time(16, 20)),
}
US = ("USD", "America/New_York", time(9, 30), time(16, 0))

FX_SYMBOLS = {"USD": "DKK=X", "EUR": "EURDKK=X", "SEK": "SEKDKK=X", "NOK": "NOKDKK=X", "CHF": "CHFDKK=X"}

# Kurserne er ~15 min forsinkede, så botten venter lidt efter åbning.
OPEN_DELAY = timedelta(minutes=20)


def exchange(ticker: str):
    for suffix, info in EXCHANGES.items():
        if ticker.endswith(suffix):
            return info
    return US


def currency(ticker: str) -> str:
    return exchange(ticker)[0]


def is_open(ticker: str, now: datetime) -> bool:
    """Er børsen for denne aktie åben lige nu (hverdag, inden for åbningstid)?"""
    _, tz, opens, closes = exchange(ticker)
    local = now.astimezone(ZoneInfo(tz))
    if local.weekday() >= 5:
        return False
    start = datetime.combine(local.date(), opens, local.tzinfo) + OPEN_DELAY
    end = datetime.combine(local.date(), closes, local.tzinfo)
    return start <= local <= end


def local_date(ticker: str, now: datetime):
    return now.astimezone(ZoneInfo(exchange(ticker)[1])).date()


def fetch_closes(tickers: list[str], period: str = "18mo") -> pd.DataFrame:
    """Daglige lukkekurser (dagens række = seneste forsinkede kurs). Kolonner = tickers."""
    data = yf.download(tickers, period=period, interval="1d", auto_adjust=True,
                       progress=False, threads=True)
    closes = data["Close"] if isinstance(data.columns, pd.MultiIndex) else data[["Close"]]
    if not isinstance(data.columns, pd.MultiIndex):
        closes.columns = tickers[:1]
    return closes.dropna(axis=1, how="all")


def fetch_fx() -> dict[str, float]:
    """Kurs for 1 enhed fremmed valuta i DKK."""
    closes = fetch_closes(list(FX_SYMBOLS.values()), period="1mo")
    rates = {"DKK": 1.0}
    for cur, sym in FX_SYMBOLS.items():
        if sym in closes:
            s = closes[sym].dropna()
            if len(s):
                rates[cur] = float(s.iloc[-1])
    return rates
