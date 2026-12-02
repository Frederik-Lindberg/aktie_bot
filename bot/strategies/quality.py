"""Kvalitet/værdi: sunde, lønsomme selskaber til en fornuftig pris.

Kvalitet (55 %): høj egenkapitalforrentning (ROE), høj overskudsgrad, lav gæld, vækst i omsætning og indtjening.
Værdi (45 %):    lav forventet P/E og højt frit cash flow i forhold til markedsværdien.
Alle nøgletal omregnes til placering i ranglisten (0–100 %), så et enkelt ekstremt tal ikke dominerer.

Handler sjældent: en aktie holdes mindst 30 dage og sælges først, når den er ude af top 30,
eller ved stop-tab 25 % under toppen. Køber ikke aktier i frit fald (3-mdr. afkast under -15 %).
"""
from __future__ import annotations

from .ranked import RANKED_DEFAULTS, RankedStrategy, momentum, num, pct, percentile_ranks

QUALITY = {"roe": True, "margin": True, "de": False, "rev_growth": True, "earn_growth": True}
VALUE = {"pe_fwd": False, "fcf_yield": True}


class QualityStrategy(RankedStrategy):
    def __init__(self, **params):
        super().__init__(
            id="kvalitet", name="Kvalitet/værdi",
            description="Køber lønsomme selskaber med lav gæld og vækst til en fornuftig pris (nøgletal). Handler sjældent.",
            params={**RANKED_DEFAULTS, "trailing_stop": 0.25, "min_hold_days": 30, **params})

    def prepare(self, ctx):
        r = ctx.research
        def col(key):
            vals = {t: r.get(t, {}).get(key) for t in r}
            if key == "pe_fwd":   # negativ P/E = underskud: dårligst
                vals = {t: (v if v is not None and v > 0 else (1e6 if v is not None else None)) for t, v in vals.items()}
            return vals
        q = [percentile_ranks(col(k), hib) for k, hib in QUALITY.items()]
        v = [percentile_ranks(col(k), hib) for k, hib in VALUE.items()]
        self.q = {t: sum(x[t] for x in q) / len(q) for t in r}
        self.v = {t: sum(x[t] for x in v) / len(v) for t in r}

    def score(self, t, ctx):
        if t not in ctx.research or ctx.research[t].get("roe") is None:
            return None
        return 0.55 * self.q[t] + 0.45 * self.v[t]

    def can_buy(self, t, ctx):
        m = momentum(ctx.closes[t]) if t in ctx.closes else None
        return m is not None and m["r63"] > -0.15

    def buy_reason(self, t, rank, ctx):
        d = ctx.research[t]
        parts = []
        if d.get("roe") is not None:
            parts.append(f"egenkapitalforrentning {d['roe'] * 100:.0f} %")
        if d.get("margin") is not None:
            parts.append(f"overskudsgrad {d['margin'] * 100:.0f} %")
        if d.get("de") is not None:
            parts.append(f"gæld/egenkapital {num(d['de'] / 100, 2)}")
        if d.get("rev_growth") is not None:
            parts.append(f"omsætningsvækst {pct(d['rev_growth'], 0)}")
        price = []
        if d.get("pe_fwd") and d["pe_fwd"] > 0:
            price.append(f"forventet P/E {num(d['pe_fwd'])}")
        if d.get("fcf_yield") is not None:
            price.append(f"frit cash flow {num(d['fcf_yield'] * 100)} % af markedsværdien")
        return (f"Kvalitet: {', '.join(parts)}. Pris: {', '.join(price) or 'ukendt'}. "
                f"Nr. {rank} på kvalitet/værdi-ranglisten (kvalitet {self.q[t]:.0%}, værdi {self.v[t]:.0%}).")
