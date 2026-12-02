"""Nyhedsstemning: Claude læser de seneste overskrifter og vurderer, om de er gode
eller dårlige for aktien.

Ét samlet kald om dagen for en kort liste aktier (ca. 25), gemt i data/cache/news.json.
Kører kun, hvis ANTHROPIC_API_KEY er sat (på GitHub som hemmelighed). Uden nøgle
bruger Ekspert-depotet bare analytikere og insiderhandler.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yfinance as yf

from . import config

CACHE = Path(__file__).resolve().parent.parent / "data" / "cache" / "news.json"
MODEL = "claude-opus-5-5"
MAX_TICKERS = 30        # loft over antal aktier pr. dag (holder prisen nede)
MAX_HEADLINES = 8       # pr. aktie
MAX_AGE_DAYS = 7

SYSTEM = """Du er aktieanalytiker. Du får nyhedsoverskrifter og korte resuméer for en række børsnoterede selskaber.
Vurdér for hvert selskab, hvad nyhederne samlet betyder for aktiekursen de næste uger til måneder.

score: et tal fra -1 (meget negativt) til 1 (meget positivt). 0 = neutralt eller ingen relevante nyheder.
Ignorér generelle markedsartikler, lister ("3 aktier at købe") og artikler, der ikke handler om selskabet selv.
Giv kun en stærk score (over 0,5 eller under -0,5) for konkrete, væsentlige begivenheder:
regnskaber, opjusteret/nedjusteret forventning, store ordrer, retssager, myndighedsgodkendelser, ledelsesskift, opkøb.
summary: én kort sætning på dansk (højst 20 ord) om det vigtigste. Skriv "Ingen væsentlige nyheder", hvis der ikke er noget."""

SCHEMA = {
    "type": "object",
    "properties": {
        "stocks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"},
                    "score": {"type": "number"},
                    "summary": {"type": "string"},
                },
                "required": ["ticker", "score", "summary"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["stocks"],
    "additionalProperties": False,
}


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def headlines(ticker: str, now: datetime) -> list[str]:
    out = []
    for item in (yf.Ticker(ticker).news or [])[:20]:
        c = item.get("content") or item
        title = c.get("title")
        when = c.get("pubDate") or c.get("displayTime")
        try:
            age_ok = now - datetime.fromisoformat(str(when).replace("Z", "+00:00")) <= timedelta(days=MAX_AGE_DAYS)
        except ValueError:
            age_ok = True
        if title and age_ok:
            summary = (c.get("summary") or c.get("description") or "").strip()
            out.append(f"- {title}" + (f" — {summary[:300]}" if summary else ""))
        if len(out) >= MAX_HEADLINES:
            break
    return out


def ask_claude(blocks: dict[str, list[str]]) -> dict[str, dict]:
    import anthropic

    text = "\n\n".join(f"## {t} ({config.NAMES.get(t, t)})\n" + "\n".join(lines) for t, lines in blocks.items())
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # afviser modellen anmodningen, prøver API'et selv en anden model
        system=SYSTEM,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": text}],
    )
    if resp.stop_reason != "end_turn":
        print(f"  nyheder: Claude stoppede ({resp.stop_reason}), springer over")
        return {}
    raw = next(b.text for b in resp.content if b.type == "text")
    u = resp.usage
    print(f"  nyheder: {len(blocks)} aktier vurderet ({u.input_tokens} input-, {u.output_tokens} output-tokens)")
    result = {}
    for s in json.loads(raw)["stocks"]:
        if s["ticker"] in blocks:
            result[s["ticker"]] = dict(score=max(-1.0, min(1.0, float(s["score"]))),
                                       summary=s["summary"].strip())
    return result


def load(tickers: list[str], now: datetime) -> dict[str, dict]:
    """Nyhedsstemning for tickers. Henter kun nyt én gang om dagen og kun for manglende aktier."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {"date": None, "data": {}}
    today = now.date().isoformat()
    data = cache["data"] if cache.get("date") == today else {}
    budget = max(0, MAX_TICKERS - len(data))
    missing = [t for t in tickers if t not in data][:budget] if available() else []
    if missing:
        blocks = {}
        for t in missing:
            try:
                lines = headlines(t, now)
            except Exception:
                lines = []
            if lines:
                blocks[t] = lines
            else:
                data[t] = dict(score=0.0, summary="Ingen nyheder fundet")
        if blocks:
            try:
                data.update(ask_claude(blocks))
            except Exception as e:  # fx manglende kredit: botten kører videre uden nyheder
                print(f"  nyheder: fejl fra Claude ({type(e).__name__}: {e})")
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({"date": today, "data": data}, ensure_ascii=False, indent=0, sort_keys=True))
    return {t: data[t] for t in tickers if t in data}
