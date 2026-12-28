"""
Noms d'entreprises lisibles.

Les émetteurs publient des noms de fichiers boursiers ("LAIR LIQUIDE SOCIETE ANONYME POUR", "SAP SE / XETRA").
nice_name() retire les formes juridiques et les mentions de bourse, remet des minuscules,
puis applique les noms d'usage de la liste USUAL. Un nom inconnu reste simplement moins joli.
"""

import re

# lignes à distinguer par leur code ISIN
BY_ISIN = {
    "US02079K3059": "Alphabet (Google) A", "US02079K1079": "Alphabet (Google) C",
    "KR7005930003": "Samsung Electronics", "KR7005931001": "Samsung Electronics (préf.)",
    "DE0006599905": "Merck KGaA", "US58933Y1055": "Merck & Co",
}

# nom obtenu automatiquement (en minuscules) -> nom d'usage
USUAL = {
    "abbvie": "AbbVie", "advanced micro devices": "AMD", "amazon.com": "Amazon", "costco wholesale": "Costco",
    "spotify technology": "Spotify", "ioi": "IOI", "acwa power": "ACWA Power", "aercap": "AerCap", "al sydbank": "AL Sydbank",
    "america movil": "América Móvil", "anglogold ashanti": "AngloGold Ashanti", "anheuser-busch inbev": "AB InBev",
    "applovin": "AppLovin", "arcelormittal": "ArcelorMittal", "ase technology": "ASE Technology",
    "aselsan elektronik sanayi ve ticar": "Aselsan", "astrazeneca": "AstraZeneca", "automatic data processing": "ADP",
    "banca monte dei paschi di siena sp": "Monte dei Paschi", "banca monte dei paschi di siena": "Monte dei Paschi",
    "banco bilbao vizcaya argenta": "BBVA", "banco bilbao vizcaya argentaria": "BBVA", "banco bpm": "Banco BPM",
    "banco comercial portugues": "Banco Comercial Português", "banco de credito e inversion": "Banco de Crédito e Inversiones",
    "bank leumi le israel": "Bank Leumi", "bank leumi le israel bm": "Bank Leumi", "bank hapoalim bm": "Bank Hapoalim",
    "bank mandiri (persero)": "Bank Mandiri", "bank rakyat indonesia (persero)": "Bank Rakyat Indonesia",
    "bc vaud": "Banque cantonale vaudoise", "bdo unibank": "BDO Unibank", "be semiconductor industries": "BESI",
    "beone medicines": "BeOne Medicines", "bim birlesik magazalar": "BIM", "boc hong kong": "BOC Hong Kong",
    "bper banca": "BPER Banca", "caixabank": "CaixaBank", "cemex cpo": "Cemex", "cez": "CEZ",
    "cia vale do rio doce": "Vale", "coca cola europacific partners": "Coca-Cola Europacific",
    "commercial international bank egyp": "Commercial International Bank", "compagnie financiere richemont": "Richemont",
    "companhia de saneamento basico de": "Sabesp", "conocophillips": "ConocoPhillips", "cp all": "CP All",
    "credit agricole": "Crédit Agricole", "csx": "CSX", "daimler truck holding e": "Daimler Truck",
    "dassault systemes": "Dassault Systèmes", "delta electronics (thailand) non-v": "Delta Electronics (Thaïlande)",
    "deutsche boerse": "Deutsche Börse", "dsm firmenich": "DSM-Firmenich", "dsm-firmenich": "DSM-Firmenich",
    "e.on": "E.ON", "edp energias de portugal": "EDP", "edp renewables": "EDP Renewables", "emirates nbd": "Emirates NBD",
    "emirates telecommunications": "Emirates Telecom (e&)", "eregli demir ve celik fabrikalari": "Erdemir",
    "essilorluxottica": "EssilorLuxottica", "exxonmobil": "ExxonMobil", "exxon mobil": "ExxonMobil",
    "financiere de tubize": "Financière de Tubize", "firstrand": "FirstRand",
    "fisher and paykel healthcare corpo": "Fisher & Paykel Healthcare", "fomento economico mexicano": "FEMSA",
    "freeport mcmoran": "Freeport-McMoRan", "galp energia sgps": "Galp Energia", "gea group ag ex mg technologie": "GEA",
    "glaxosmithkline": "GSK", "gpo finance banorte": "Banorte", "hellenic telecommunications organi": "OTE",
    "hermes international": "Hermès", "hon hai precision industry": "Hon Hai (Foxconn)",
    "industria de diseno textil": "Inditex (Zara)", "industrial and commercial bank of": "ICBC", "ing groep": "ING",
    "international container terminal s": "International Container Terminal", "itau unibanco": "Itaú Unibanco",
    "jpmorgan chase": "JPMorgan Chase", "kbc groep": "KBC", "ke": "KE Holdings (Beike)", "klepierre": "Klépierre",
    "koc": "Koç Holding", "koninklijke ahold delhaize": "Ahold Delhaize", "koninklijke kpn": "KPN",
    "koninklijke philips": "Philips", "lair liquide": "Air Liquide", "lair liquide societe anonyme pour": "Air Liquide",
    "larsen and toubro": "Larsen & Toubro", "latam airlines": "LATAM Airlines", "lloyds banking": "Lloyds Bank",
    "loreal": "L'Oréal", "lpp": "LPP", "mahindra and mahindra": "Mahindra & Mahindra", "mbank": "mBank",
    "mcdonalds": "McDonald's", "mediatek": "MediaTek", "meta platforms": "Meta (Facebook)",
    "mitsubishi ufj financial": "Mitsubishi UFJ", "mol hungarian oil and gas": "MOL", "mtn": "MTN",
    "muenchener rueckver": "Munich Re", "muenchener rueckversicherungs-gese": "Munich Re", "natwest": "NatWest",
    "nestle": "Nestlé", "netease": "NetEase", "nextera energy": "NextEra Energy", "novozymes": "Novonesis (Novozymes)",
    "nu": "Nu (Nubank)", "nvidia": "NVIDIA", "paypal": "PayPal", "pdd": "PDD (Temu)", "pepsico": "PepsiCo",
    "petrochina": "PetroChina", "petroleo brasileiro": "Petrobras", "petroleo brasileiro sa petrobras": "Petrobras",
    "powszechna kasa oszczednosci bank": "PKO Bank Polski", "ptt": "PTT", "samsung c&t": "Samsung C&T",
    "saudi arabian mining": "Maaden", "saudi arabian oil": "Saudi Aramco", "sea": "Sea (Shopee)", "segro": "SEGRO",
    "sherwin williams": "Sherwin-Williams", "sk hynix": "SK Hynix", "skandinaviska enskilda banken": "SEB",
    "sm investments": "SM Investments", "sm prime": "SM Prime", "smith and nephew": "Smith & Nephew",
    "sociedad quimica y minera de chile": "SQM", "societe generale": "Société Générale", "softbank": "SoftBank",
    "southern": "Southern Company", "space exploration tech": "SpaceX", "space exploration technologies cor": "SpaceX",
    "space exploration technologies": "SpaceX", "stmicroelectronics": "STMicroelectronics",
    "svenska handelsbanken": "Handelsbanken", "swedish orphan biovitrum": "Sobi",
    "taiwan semiconductor manufac": "TSMC", "taiwan semiconductor manufacturing": "TSMC", "te connectivity": "TE Connectivity",
    "the sage": "Sage", "the saudi national bank": "Saudi National Bank", "thyssen krupp": "Thyssenkrupp", "tjx": "TJX",
    "toronto dominion": "Toronto-Dominion Bank", "totalenergies": "TotalEnergies", "toyota motor": "Toyota",
    "turk hava yollari ao": "Turkish Airlines", "turkiye petrol rafinerileri": "Tüpraş",
    "unibail rodamco we": "Unibail-Rodamco-Westfield", "unicredit": "UniCredit", "unitedhealth": "UnitedHealth",
    "upm-kymmene": "UPM", "veolia environ.": "Veolia", "veolia environnement": "Veolia", "walmart de mexico v": "Walmart de México",
    "wartsila": "Wärtsilä", "wuxi biologics cayman": "WuXi Biologics", "wuxi biologics": "WuXi Biologics",
}

ACRONYMS = set("""ABB ABN ACS AIA AIB AMD AMRO ANZ ASM ASML ASX AXA BAE BASF BBVA BHP BMW BNP BP BT BYD CBA CDW CIMB CK CME CRH
CSL CTBC CVS DBS DHL DLF DNB DSV EDP ENI EOG EQT GE GEA GSK HCA HDFC HSBC IAG IBM ICBC ICICI ING ITC ITT JD KB KBC KDDI KGHM
KKR KLA KPN LG LSEG LVMH MSCI MTR NAB NEC NN NTPC NTT NVR NXP OCBC OMV OTP PKO PZU RELX RTX RWE SAP SGS SK SMC SSAB SSE TDK
TSMC UBS UCB UPM UPS VAT""".split())
SMALL = {"of", "and", "de", "du", "des", "la", "le", "en", "del", "di", "do", "e", "y", "et"}

# tout ce qui suit ces mots décrit le type de titre, pas l'entreprise
TITLE = re.compile(r"[\s-]+(?:NON[- ]VOTING|SUBORDINATE|VOTING|CLASS|CL|SERIES|AMERICAN DEPOSITARY|ADR|ADS|GDR|PREF|PFD|STAPLED|UNITS?|"
                   r"SHS?|REPRESENTING|SA/NV|Y\d+|AG\s+DM\d+)\b.*$", re.I)
# formes juridiques et mentions de bourse en fin de nom
LEGAL = re.compile(
    r"[\s\-/,(]+(?:INCORPORATED|INC|CORPORATION|CORP|COMPANY|CO|LIMITED|LTD|PLC|LLC|LP|AG|SA|S\.A|NV|N\.V|SE|SPA|S\.P\.A|"
    r"AB|ASA|AS|A/S|OYJ|ABP|KGAA|SCA|TBK|PT|PCL|BHD|BERHAD|JSC|PJSC|SAB|CV|SGPS|HOLDINGS?|GROUP|REG|NAMEN|NAMEN-AKT|N|B|A|H|HK|JT|"
    r"NPV|XETRA|PARIS|MADRID|GBP|CHF|EUR|PS PAR|PAR|GENUSS\w*|REIT|ORD|&)\.?\)?$", re.I)


def nice_name(raw, isin=None):
    """« TAIWAN SEMICONDUCTOR MANUFACTURING LTD » devient « TSMC », « HALMA PLC » devient « Halma »."""
    if isin in BY_ISIN:
        return BY_ISIN[isin]
    name = TITLE.sub("", re.sub(r"\s+", " ", raw or "").strip())
    while True:
        short = LEGAL.sub("", name).strip(" -,/&(")
        if not short or short == name:
            break
        name = short
    if name.lower() in USUAL:
        return USUAL[name.lower()]
    words = []
    for i, w in enumerate(name.split(" ")):
        if w.upper().strip(",.") in ACRONYMS:
            words.append(w.upper())
        elif i and w.lower() in SMALL:
            words.append(w.lower())
        elif w.isupper() or w.islower():
            words.append("-".join(p.capitalize() for p in w.split("-")))
        else:
            words.append(w)
    return " ".join(words)


def company(name):
    """Une même entreprise peut avoir deux lignes (Alphabet A et C, Samsung ordinaire et préférentielle)."""
    return re.sub(r"(?: [AC]| \(préf\.\))$", "", name)
