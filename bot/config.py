"""Faste indstillinger for investeringsbotten."""

START_CASH_DKK = 100_000.0

# Aktieuniverset botten må handle i: ticker -> navn.
UNIVERSE = {
    # Danmark
    "NOVO-B.CO": "Novo Nordisk", "DSV.CO": "DSV", "MAERSK-B.CO": "A.P. Møller-Mærsk",
    "ORSTED.CO": "Ørsted", "CARL-B.CO": "Carlsberg", "COLO-B.CO": "Coloplast",
    "DANSKE.CO": "Danske Bank", "GMAB.CO": "Genmab", "NSIS-B.CO": "Novonesis",
    "PNDORA.CO": "Pandora", "VWS.CO": "Vestas", "DEMANT.CO": "Demant", "GN.CO": "GN Store Nord",
    "TRYG.CO": "Tryg", "ROCK-B.CO": "Rockwool", "ZEAL.CO": "Zealand Pharma", "NKT.CO": "NKT",
    "JYSK.CO": "Jyske Bank", "FLS.CO": "FLSmidth", "ISS.CO": "ISS", "AMBU-B.CO": "Ambu",
    "BAVA.CO": "Bavarian Nordic", "RBREW.CO": "Royal Unibrew", "NETC.CO": "Netcompany",
    # USA
    "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon", "GOOGL": "Alphabet",
    "META": "Meta", "AVGO": "Broadcom", "TSLA": "Tesla", "BRK-B": "Berkshire Hathaway",
    "JPM": "JPMorgan", "V": "Visa", "MA": "Mastercard", "LLY": "Eli Lilly", "UNH": "UnitedHealth",
    "JNJ": "Johnson & Johnson", "XOM": "ExxonMobil", "WMT": "Walmart", "COST": "Costco",
    "PG": "Procter & Gamble", "HD": "Home Depot", "NFLX": "Netflix", "AMD": "AMD",
    "ORCL": "Oracle", "CRM": "Salesforce", "ADBE": "Adobe", "KO": "Coca-Cola", "PEP": "PepsiCo",
    "MRK": "Merck", "ABBV": "AbbVie", "CAT": "Caterpillar", "GE": "GE Aerospace",
    "ISRG": "Intuitive Surgical", "NOW": "ServiceNow", "INTU": "Intuit", "UBER": "Uber",
    "PLTR": "Palantir",
    # Europa
    "ASML.AS": "ASML", "SAP.DE": "SAP", "SIE.DE": "Siemens", "ALV.DE": "Allianz",
    "MC.PA": "LVMH", "OR.PA": "L'Oréal", "RMS.PA": "Hermès", "TTE.PA": "TotalEnergies",
    "SAN.PA": "Sanofi", "AIR.PA": "Airbus", "SU.PA": "Schneider Electric", "NESN.SW": "Nestlé",
    "NOVN.SW": "Novartis", "RO.SW": "Roche", "ABBN.SW": "ABB", "UBSG.SW": "UBS",
    "ISP.MI": "Intesa Sanpaolo", "ENEL.MI": "Enel", "IBE.MC": "Iberdrola", "ITX.MC": "Inditex",
    "ADYEN.AS": "Adyen", "INGA.AS": "ING", "RHM.DE": "Rheinmetall", "DTE.DE": "Deutsche Telekom",
    "MBG.DE": "Mercedes-Benz", "MUV2.DE": "Munich Re", "VOLV-B.ST": "Volvo",
    "ATCO-A.ST": "Atlas Copco", "INVE-B.ST": "Investor AB", "EQNR.OL": "Equinor",
}

# Indeks-depotet køber og holder hele verdensmarkedet.
BENCHMARK = "EUNL.DE"
BENCHMARK_NAME = "iShares MSCI World (verdensindeks)"

NAMES = {**UNIVERSE, BENCHMARK: BENCHMARK_NAME}

# Omkostninger, cirka som hos en typisk dansk netbank.
FEE_DK_PCT, FEE_DK_MIN = 0.0010, 29.0          # danske aktier
FEE_FOREIGN_PCT, FEE_FOREIGN_MIN = 0.0015, 49.0  # udenlandske aktier
FX_SPREAD_PCT = 0.0025                           # valutaveksling ved udenlandske handler
