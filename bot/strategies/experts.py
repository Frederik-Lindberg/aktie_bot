"""Eksperter: følger hvad analytikere, insidere og nyhederne siger.

Score (placering i ranglisten, vægtet):
- Analytikernes gennemsnitlige anbefaling (1 = stærkt køb … 5 = sælg)        30 %
- Kursmål: hvor meget analytikerne mener aktien kan stige                     25 %
- Nyhedsstemning, vurderet af Claude ud fra dagens overskrifter               25 %
- Op-/nedjusteringer fra analytikere seneste 30 dage (kun USA)                10 %
- Insidernes nettokøb seneste 6 mdr. (kun USA)                                10 %

Køber kun med mindst 5 analytikere, anbefaling "køb" eller bedre, mindst 5 % op til kursmålet
og uden markant negative nyheder. Sælger ved negative nyheder, når analytikerne bliver negative,
når kursen har passeret kursmålet, ved stop-tab (20 %) eller når aktien falder ud af top 30.
"""
from __future__ import annotations

from .ranked import RANKED_DEFAULTS, RankedStrategy, momentum, num, pct, percentile_ranks

WEIGHTS = dict(consensus=0.30, upside=0.25, news=0.25, revisions=0.10, insider=0.10)
NEWS_SHORTLIST = 25


def rec_label(x: float) -> str:
    return "stærkt køb" if x < 1.5 else "køb" if x < 2.5 else "hold" if x < 3.5 else "sælg"


class ExpertStrategy(RankedStrategy):
    def __init__(self, **params):
        super().__init__(
            id="eksperter", name="Eksperter",
            description="Følger analytikernes anbefalinger og kursmål, insiderhandler og nyhederne (læst af Claude).",
            params={**RANKED_DEFAULTS, "min_buy_analysts": 5, "max_buy_rec": 2.3, "min_upside": 0.05,
                    "sell_rec": 2.8, "sell_news": -0.5, **params})

    # ---- rådata ----
    def upside(self, t, ctx):
        d = ctx.research.get(t, {})
        if d.get("target") and ctx.prices.get(t):
            return max(-0.5, min(1.0, d["target"] / ctx.prices[t] - 1))
        return None

    def components(self, ctx, use_news=True) -> dict[str, dict]:
        r = ctx.research
        has = [t for t in r if r[t].get("rec_mean") is not None and (r[t].get("n_analysts") or 0) >= 3]
        raw = dict(
            consensus={t: -r[t]["rec_mean"] for t in has},
            upside={t: self.upside(t, ctx) for t in has},
            revisions={t: r[t].get("revisions_30d") for t in has},
            insider={t: r[t].get("insider_net") for t in has},
            news={t: (ctx.news.get(t) or {}).get("score") if use_news else None for t in has},
        )
        ranks = {k: percentile_ranks(v) for k, v in raw.items()}
        # Kun de data, der faktisk findes for aktien, tæller (fx har europæiske aktier ingen insiderdata).
        return {k: {t: ranks[k][t] for t in has if raw[k][t] is not None} for k in raw}

    @staticmethod
    def combine(comp, t, keys) -> float:
        parts = [(WEIGHTS[k], comp[k][t]) for k in keys if t in comp[k]]
        return sum(w * v for w, v in parts) / sum(w for w, _ in parts)

    def prepare(self, ctx):
        self.comp = self.components(ctx)

    def score(self, t, ctx):
        if t not in self.comp["consensus"]:
            return None
        return self.combine(self.comp, t, WEIGHTS)

    def news_candidates(self, depot, ctx) -> list[str]:
        """Aktier, som er værd at få læst nyheder for: dem depotet ejer + de bedste uden nyheder."""
        comp = self.components(ctx, use_news=False)
        pre = {t: self.combine(comp, t, [k for k in WEIGHTS if k != "news"]) for t in comp["consensus"]}
        best = sorted(pre, key=pre.get, reverse=True)[:NEWS_SHORTLIST]
        return list(dict.fromkeys(list(depot.positions) + best))

    # ---- regler ----
    def can_buy(self, t, ctx):
        p, d = self.params, ctx.research.get(t, {})
        up = self.upside(t, ctx)
        news = (ctx.news.get(t) or {}).get("score")
        m = momentum(ctx.closes[t]) if t in ctx.closes else None
        return ((d.get("n_analysts") or 0) >= p["min_buy_analysts"]
                and d.get("rec_mean") is not None and d["rec_mean"] <= p["max_buy_rec"]
                and up is not None and up >= p["min_upside"]
                and (news is None or news > -0.3)
                and m is not None and m["r63"] > -0.20)

    def extra_sell_reason(self, t, pos, rank, ctx, held_days):
        p, d = self.params, ctx.research.get(t, {})
        news = ctx.news.get(t) or {}
        if news.get("score") is not None and news["score"] <= p["sell_news"]:
            return f"Negative nyheder (stemning {num(news['score'], 1)}): {news.get('summary', '')}"
        if d.get("rec_mean") is not None and d["rec_mean"] > p["sell_rec"]:
            return (f"Analytikerne er blevet mere negative: gennemsnit {num(d['rec_mean'], 1)} "
                    f"(\"{rec_label(d['rec_mean'])}\").")
        up = self.upside(t, ctx)
        if up is not None and up < -0.02 and held_days >= 10:
            return f"Kursen har passeret analytikernes kursmål ({pct(up)} i forhold til målet)."
        return None

    def buy_reason(self, t, rank, ctx):
        d = ctx.research[t]
        parts = [f"{d['n_analysts']} analytikere anbefaler i snit \"{rec_label(d['rec_mean'])}\" "
                 f"({num(d['rec_mean'], 1)} på skala 1–5), kursmål {pct(self.upside(t, ctx), 0)} over kursen"]
        rev = d.get("revisions_30d")
        if rev:
            word = "opjustering" if rev > 0 else "nedjustering"
            parts.append(f"netto {abs(rev)} {word}{'er' if abs(rev) > 1 else ''} fra analytikere seneste 30 dage")
        ins = d.get("insider_net")
        if ins and abs(ins) >= 0.01:
            parts.append("insidere har netto købt" if ins > 0 else "insidere har netto solgt")
        news = ctx.news.get(t)
        if news and news.get("summary"):
            parts.append(f"nyheder (stemning {num(news['score'], 1)}): {news['summary'].rstrip('.')}")
        return "; ".join(parts) + f". Nr. {rank} på ekspert-ranglisten."
