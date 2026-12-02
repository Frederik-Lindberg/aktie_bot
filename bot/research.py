"""Nøgletal, analytikere og insiderhandler fra Yahoo Finance.

Hentes én gang om dagen og gemmes i data/cache/research.json, så de 4 daglige
kørsler ikke henter det samme igen. Fejler en aktie, beholdes gårsdagens tal.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

from . import config
from .market import currency

CACHE = Path(__file__).resolve().parent.parent / "data" / "cache" / "research.json"


def _num(x, digits=4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, digits)


def _to_dkk(amount, cur, fx):
    if amount is None or cur not in fx:
        return None
    return amount * fx[cur]


def _revisions(tk, now) -> int | None:
    """Antal opjusteringer minus nedjusteringer fra analytikere seneste 30 dage."""
    try:
        df = tk.upgrades_downgrades
    except Exception:
        return None
    if df is None or not len(df) or "Action" not in df:
        return None
    idx = pd.to_datetime(df.index, utc=True)
    recent = df[idx >= pd.Timestamp(now - timedelta(days=30))]
    return int((recent["Action"] == "up").sum() - (recent["Action"] == "down").sum())


def _insider(tk) -> float | None:
    """Insidernes nettokøb seneste 6 mdr. som andel af deres beholdning (fx 0,02 = +2 %)."""
    try:
        df = tk.insider_purchases
    except Exception:
        return None
    if df is None or not len(df):
        return None
    rows = {str(r.iloc[0]): r for _, r in df.iterrows()}
    trans = sum(_num(rows[k]["Trans"]) or 0 for k in ("Purchases", "Sales") if k in rows)
    if trans == 0:
        return None
    for key in rows:
        if key.startswith("% Net Shares"):
            return _num(rows[key]["Shares"])
    return None


def fetch_one(ticker: str, fx: dict, now: datetime) -> dict:
    tk = yf.Ticker(ticker)
    info = tk.info or {}
    fin_cur = info.get("financialCurrency") or currency(ticker)
    px_cur = info.get("currency") or currency(ticker)
    fcf_dkk = _to_dkk(_num(info.get("freeCashflow")), fin_cur, fx)
    mcap_dkk = _to_dkk(_num(info.get("marketCap")), px_cur, fx)
    d = dict(
        sector=info.get("sector"),
        pe_fwd=_num(info.get("forwardPE")), pe=_num(info.get("trailingPE")),
        pb=_num(info.get("priceToBook")), roe=_num(info.get("returnOnEquity")),
        margin=_num(info.get("profitMargins")), de=_num(info.get("debtToEquity")),
        rev_growth=_num(info.get("revenueGrowth")), earn_growth=_num(info.get("earningsGrowth")),
        fcf_yield=_num(fcf_dkk / mcap_dkk) if fcf_dkk is not None and mcap_dkk else None,
        div_yield=_num(info.get("dividendYield")),
        rec_mean=_num(info.get("recommendationMean")), n_analysts=info.get("numberOfAnalystOpinions"),
        target=_num(info.get("targetMeanPrice")),
    )
    if currency(ticker) == "USD":  # disse data findes stort set kun for amerikanske aktier
        d["revisions_30d"] = _revisions(tk, now)
        d["insider_net"] = _insider(tk)
    return d


def load(fx: dict, now: datetime, refresh: bool | None = None) -> dict[str, dict]:
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {"date": None, "data": {}}
    today = now.date().isoformat()
    if refresh is None:
        refresh = cache.get("date") != today
    if not refresh:
        return cache["data"]
    data = dict(cache.get("data", {}))
    ok = 0
    for t in config.UNIVERSE:
        try:
            data[t] = fetch_one(t, fx, now)
            ok += 1
        except Exception as e:  # netværksfejl o.l.: behold gamle tal
            print(f"  research: {t} fejlede ({type(e).__name__})")
    print(f"  research: opdaterede {ok}/{len(config.UNIVERSE)} aktier")
    if ok:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({"date": today, "data": data}, ensure_ascii=False, indent=0, sort_keys=True))
    return data


if __name__ == "__main__":  # python -m bot.research  -> hent og vis
    from .market import fetch_fx
    r = load(fetch_fx(), datetime.now(timezone.utc), refresh=True)
    print(json.dumps(r.get("AAPL"), indent=1))
