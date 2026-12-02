# Investeringsbot

Et papirhandels-spil: en bot investerer 100.000 virtuelle kr. pr. depot i rigtige aktier
(Danmark, USA og Europa) med rigtige, ca. 15 min forsinkede kurser. Ingen rigtige penge.

## Depoter
| Depot | Strategi |
|---|---|
| Trend | Køber aktier i stærk, stabil optrend (risikojusteret momentum) og sælger, når trenden knækker (stop-tab 15 %, brud på 50/200-dages gennemsnit). Op til 10 aktier á ca. 10 %. |
| Indeks | Køber og holder verdensindekset (iShares MSCI World, `EUNL.DE`). Det er den, de andre skal slå. |

Kommer senere: Kvalitet/værdi, Eksperter (analytikere, insiderhandler, nyheder læst af Claude), Kombi og Legekonto.

## Sådan kører den
Botten kører automatisk på GitHub Actions på hverdage (se `.github/workflows/bot.yml`),
og siden ligger på GitHub Pages (mappen `docs/`).

Lokalt:
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m bot.run --dry-run   # vis beslutninger uden at gemme
.venv/bin/python -m bot.run             # handl og opdatér siden
.venv/bin/python -m pytest -q           # tests
```
Botten handler kun i aktier, hvis børs er åben (og 20 min efter åbning pga. forsinkede kurser).
Siden er `docs/index.html`, som læser `docs/data.json`. Depoterne gemmes i `data/depoter/*.json`.

## Omkostninger
Kurtage som hos en typisk dansk netbank: danske aktier 0,10 % (min. 29 kr.), udenlandske 0,15 % (min. 49 kr.)
plus 0,25 % valutaspread. Skat simuleres ikke endnu.
