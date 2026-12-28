"""
Composition de chaque ETF (onglet « Fiche ») : pays, secteurs, devises, principales lignes, recoupements.
Résultat : data/composition.json, rafraîchi une fois par jour.

Sources : les sites des émetteurs (Amundi, iShares/BlackRock, BNP Paribas AM, Xtrackers), sans clé.
Le champ "composition" de etfs.json dit où lire chaque fonds :
- index  : code ISIN du fonds Amundi dont on lit la répartition officielle de l'indice
- lines  : numéro du fonds iShares dont on lit la liste complète des actions ("dws" pour Xtrackers)
- basket : pour un fonds à swap, où lire ce qu'il détient réellement ("amundi", "bnp" ou numéro iShares)

Un fonds à swap ne détient pas les actions de son indice : ses pourcentages viennent donc de l'indice
(publié par l'émetteur, ou lu dans un fonds iShares qui achète réellement toutes les actions du même indice),
et le panier qu'il détient est donné à part.

Si une source ne répond pas, la dernière composition connue est gardée avec sa date.
data/composition_base.json est une copie de départ, livrée avec le code.
"""

import collections
import datetime as dt
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import requests

from company_names import company, nice_name
from update_data import DATA, HEADERS, read_json, retry, write_bundle, write_json

FORMAT = 1
OUT = DATA / "composition.json"
BASE = DATA / "composition_base.json"
FRESH_HOURS = 20   # les compositions ne changent qu'une fois par jour
RETRY_HOURS = 3    # après un échec, on ne réessaie pas à chaque passage

AMUNDI_URL = "https://www.amundietf.fr/mapi/ProductAPI/getProductsData"
ISHARES_URL = "https://www.blackrock.com/varnish-api/uk-retail01-product-data/product-data/api/v2/get-product-data"
DWS_URL = "https://etf.deutsche-am.com/api/pdp/{}/etf/{}/{}"  # site de Xtrackers (DWS)
BNP_URL = "https://api.bnpparibas-am.com/push/"
UA = {"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}

MSCI_EX_USA = 340748   # iShares World ex-USA : donne le pays (classement MSCI) et la devise des lignes Xtrackers
EMERGING = 251857      # iShares MSCI EM : détient l'Inde en direct
INDIA_ETF = "IE00BZCQB185"  # l'ACWI d'iShares détient l'Inde à travers cet autre ETF : on regarde à travers

COUNTRIES = {
    "Australia": "Australie", "Austria": "Autriche", "Belgium": "Belgique", "Brazil": "Brésil", "Canada": "Canada",
    "Cayman Island": "Îles Caïmans", "Cayman Islands": "Îles Caïmans", "Chile": "Chili", "China": "Chine",
    "Colombia": "Colombie", "Czech Republic": "Tchéquie", "Denmark": "Danemark", "Egypt": "Égypte",
    "Finland": "Finlande", "France": "France", "Germany": "Allemagne", "Greece": "Grèce", "Hong Kong": "Hong Kong",
    "Hungary": "Hongrie", "Iceland": "Islande", "India": "Inde", "Indonesia": "Indonésie", "Ireland": "Irlande",
    "Israel": "Israël", "Italy": "Italie", "Japan": "Japon", "Jersey": "Jersey", "Korea (South)": "Corée du Sud",
    "South Korea": "Corée du Sud", "Kuwait": "Koweït", "Luxembourg": "Luxembourg", "Macao": "Macao",
    "Malaysia": "Malaisie", "Malta": "Malte", "Mexico": "Mexique", "Netherlands": "Pays-Bas",
    "New Zealand": "Nouvelle-Zélande", "Norway": "Norvège", "Peru": "Pérou", "Philippines": "Philippines",
    "Poland": "Pologne", "Portugal": "Portugal", "Qatar": "Qatar", "Russian Federation": "Russie",
    "Saudi Arabia": "Arabie saoudite", "Singapore": "Singapour", "South Africa": "Afrique du Sud", "Spain": "Espagne",
    "Sweden": "Suède", "Switzerland": "Suisse", "Taiwan": "Taïwan", "Thailand": "Thaïlande", "Turkey": "Turquie",
    "UAE": "Émirats arabes unis", "United Arab Emirates": "Émirats arabes unis", "United Kingdom": "Royaume-Uni",
    "United States": "États-Unis",
}
SECTORS = {
    "Information Technology": "Technologie", "Financials": "Finance", "Health Care": "Santé",
    "Industrials": "Industrie", "Consumer Discretionary": "Consommation discrétionnaire",
    "Consumer Staples": "Consommation de base", "Communication": "Communication",
    "Communication Services": "Communication", "Energy": "Énergie", "Materials": "Matériaux",
    "Utilities": "Services aux collectivités", "Real Estate": "Immobilier",
}
BNP_LABELS = {
    "Technologie de l'Information": "Technologie", "Services de communication": "Communication", "Energie": "Énergie",
    "Services publics": "Services aux collectivités", "Autres": "Autres",
}
OTHERS, CASH = "Autres", "Liquidités"
# fonds qui achètent réellement toutes les actions d'un indice, et servent à le lire
TWINS = {251882: "iShares Core MSCI World", 253743: "iShares Core S&P 500", 349428: "iShares STOXX Europe 600"}


# ---------------------------------------------------------------- lecture des sources

def get(url, **kwargs):
    r = requests.get(url, headers={**UA, **kwargs.pop("headers", {})}, timeout=60, **kwargs)
    r.raise_for_status()
    return r.json()


def fetch_amundi(isins):
    """Répartition officielle de l'indice (INDEX_*) et panier réellement détenu (FUND_*) des fonds Amundi."""
    body = {
        "context": {"countryCode": "FRA", "languageCode": "fr", "userProfileName": "RETAIL"},
        "productIds": isins, "productType": "PRODUCT",
        "characteristics": ["ISIN", "TER", "AUM_IN_EURO", "FUND_PEA", "BENCHMARK_NAME", "BENCHMARK_NUMBER_OF_COMPONENTS",
                            "FUND_SWAP_COUNTERPART", "INDEX_BREAKDOWNS_AS_OF_DATE", "FUND_BREAKDOWNS_AS_OF_DATE"],
        "breakDown": {"aggregationFields": ["INDEX_TOP10", "INDEX_SECTORS", "INDEX_COUNTRIES", "INDEX_CURRENCIES",
                                            "FUND_TOP10", "FUND_SECTORS", "FUND_COUNTRIES"]},
        "metrics": [], "historics": [],
    }
    r = requests.post(AMUNDI_URL, json=body, headers=UA, timeout=60)
    r.raise_for_status()
    out = {}
    for p in r.json()["products"]:
        parts = {b["aggregationField"]: b.get("breakDownData") or [] for b in p.get("breakDowns") or []}
        out[p["productId"]] = {"facts": p["characteristics"], **parts}
    return out


def ishares(pid, component):
    params = {"appSubType": "ISHARES", "appType": "PRODUCT_PAGE", "component": component, "locale": "en_CH", "portfolioId": pid,
              "targetSite": "ishares-ch", "userType": "institutional", "excludeContent": "true", "asOfDate": "", "includeConfig": "true"}
    return get(ISHARES_URL, params=params, headers={"x-application-id": "pp-ui-csr"})["componentsByNameMap"]


def fetch_lines(pid):
    """Toutes les lignes d'un fonds iShares."""
    data = ishares(pid, "holdings.all")["holdings"]["containersByNameMap"]["all"]["dataPointsByNameMap"]
    cols = {k: v["value"] for k, v in data.items() if isinstance(v.get("value"), list)}
    day = str(data["asOfDate"]["value"])
    lines, cash = [], 0
    for name, w, kind, isin, country, sector, currency in zip(*(cols[k] for k in (
            "issueName", "holdingPercent", "assetClass", "isin", "countryOfRisk", "sectorName", "marketCurrencyCode"))):
        if kind == "Equity" and isin:
            # un fonds à swap déclare chaque action deux fois (+ et -) : la ligne négative est la performance cédée à la banque
            if w > 0:
                lines.append({"isin": isin, "name": name, "w": w, "country": country, "sector": sector, "currency": currency})
        elif kind != "Equity":
            cash += w
    return {"asOf": f"{day[:4]}-{day[4:6]}-{day[6:]}", "lines": sorted(lines, key=lambda x: -x["w"]), "cash": cash}


def fetch_ishares_facts(pid):
    data = ishares(pid, "keyFundFacts")["keyFundFacts"]["containersByNameMap"]["default"]["dataPointsByNameMap"]
    value = lambda k: data.get(k, {}).get("value")
    return {"ter": value("emeaMgt"), "aum": value("totalNetAssetsFundLevel"), "currency": value("baseCurrencyCode")}


def fetch_dws(isin):
    """Lignes du fonds Xtrackers. Poids officiels, mais pays et devise selon le classement MSCI (lus chez iShares)."""
    table = get(DWS_URL.format("en-gb", isin, "holdings"))["tables"][0]
    day = re.search(r"(\d\d)/(\d\d)/(\d{4})", table["disclaimers"][0]["text"]).groups()
    lines, cash = [], 0
    for v in table["values"]:
        w, kind = float(v["column_1"]["sortValue"]), v["column_5"]["value"]
        if kind in ("Equities", "Depository Receipts") and v["column_4"]["value"] in SECTORS:
            lines.append({"isin": v["header"]["value"], "name": v["column_0"]["value"], "w": w,
                          "country": v["column_3"]["value"], "sector": v["column_4"]["value"], "currency": None})
        else:
            cash += w
    return {"asOf": "-".join(reversed(day)), "lines": sorted(lines, key=lambda x: -x["w"]), "cash": cash}


def fetch_dws_facts(isin):
    rows = get(DWS_URL.format("fr-fr", isin, "pdpMetaTagsTealium"))["pdpResult"]["pageFrame"]["productHeader"]["tableValues"]
    text = {r["key"]: r["value"] for r in rows if isinstance(r["value"], str)}
    number = lambda s: float(s.replace(".", "").replace(",", "."))
    size, unit, currency = re.match(r"([\d.,]+) (Mio|Mrd)\.? ([A-Z]{3})", text["Encours sous gestion du fonds"]).groups()
    return {"ter": number(text["TER"].strip(" =%")), "aum": number(size) * {"Mio": 1e6, "Mrd": 1e9}[unit], "currency": currency}


def fetch_bnp(isin):
    sheet = get(f"{BNP_URL}fundsheet/PV_FR-FSE/FRE/FRA/{isin}")
    fees = sheet["fees"]["fees_timed"]["real_ongoing_charges"]["value"]
    return {
        "ter": float(fees) if fees else None, "aum": sheet["overview"]["key_numbers"]["aum"]["value"], "currency": "EUR",
        "pea": sheet["fundshare_selection"]["flags"]["pea_flag"],
        "holdings": get(f"{BNP_URL}holdings/FRE/{sheet['fundshare_id']}"),
    }


# ---------------------------------------------------------------- mise en forme

def grouped(lines, key, labels, cash=0):
    """Poids par pays ou secteur, avec les 3 plus grosses entreprises de chacun."""
    weight, names = collections.Counter(), collections.defaultdict(list)
    for x in lines:
        k = labels.get(x[key], x[key]) if labels else x[key]
        weight[k or OTHERS] += x["w"]
        name = company(nice_name(x["name"], x["isin"]))
        if key != "currency" and len(names[k]) < 3 and name not in names[k]:
            names[k].append(name)
    rows = [[k, round(w, 2)] + ([names[k]] if names[k] else []) for k, w in weight.most_common()]
    if cash >= 0.05:
        rows.append([CASH, round(cash, 2)])
    return rows


def official(rows, labels, examples=None):
    """Répartition publiée par Amundi : [[nom, poids, exemples]] triée, « Others » en dernier."""
    out = []
    for r in rows:
        name, w = r["aggregationName"], round(r["weight"] * 100, 2)
        name = OTHERS if name == "Others" else labels.get(name, name) if labels else name
        out.append([name, w] + ([examples[name]] if examples and examples.get(name) else []))
    return sorted(out, key=lambda x: (x[0] == OTHERS, -x[1]))


def split_others(rows, twin):
    """Amundi ne nomme que 9 secteurs et regroupe le reste : on le détaille avec les actions du même indice,
    ou à défaut on nomme les secteurs regroupés."""
    rest = next((r for r in rows if r[0] == OTHERS), None)
    if not rest:
        return rows
    named = {r[0] for r in rows}
    missing = [r for r in twin or [] if r[0] not in named and r[0] != CASH]
    total = sum(r[1] for r in missing)
    rows = [r for r in rows if r is not rest]
    if missing and abs(total - rest[1]) <= 0.5:
        rows += [[r[0], round(r[1] * rest[1] / total, 2)] + r[2:] for r in missing]
        return sorted(rows, key=lambda x: -x[1])
    absent = [s for s in dict.fromkeys(SECTORS.values()) if s not in named]
    return rows + [[f"{OTHERS} ({', '.join(absent).lower()})", rest[1]]]


def top_lines(lines, known=()):
    """Les 10 premières lignes. Pays et secteur viennent de la liste complète si on l'a : Amundi classe Roche ou Novartis
    aux États-Unis dans ce tableau, et en Suisse dans sa propre répartition par pays."""
    ref = {x["isin"]: x for x in known}
    out = []
    for x in lines[:10]:
        r = ref.get(x["isin"], x)
        out.append({"name": nice_name(r["name"], x["isin"]), "w": round(x["w"], 2),
                    "country": COUNTRIES.get(r["country"], r["country"]), "sector": SECTORS.get(r["sector"], r["sector"])})
    return out


def top_names(lines):
    return [[nice_name(x["name"], x["isin"]), round(x["w"], 2)] for x in lines[:5]]


def amundi_lines(rows):
    out = []
    for r in rows:
        p = r.get("additionalProperties") or {}
        out.append({"isin": p.get("isin"), "name": r["aggregationName"], "w": (r.get("adjustedWeight") or r["weight"]) * 100,
                    "country": p.get("countryOfRisk"), "sector": p.get("sector")})
    return sorted(out, key=lambda x: -x["w"])


def as_percent(lines):
    """Ramène les actions à 100 % (un indice ne contient pas de liquidités)."""
    total = sum(x["w"] for x in lines)
    return [{**x, "w": x["w"] * 100 / total} for x in lines]


def build(etf, src):
    """Fiche d'un ETF, ou exception si une donnée indispensable manque."""
    conf = etf["composition"]
    swap = "basket" in conf
    lines, cash, as_of, twin_sectors, examples = [], 0, None, None, {}

    if "lines" in conf:
        data = src[("lines", conf["lines"])]
        lines, as_of = data["lines"], data["asOf"]
        if swap or "index" in conf:
            lines = as_percent(lines)
        else:
            cash = data["cash"]
        for key, labels in (("country", COUNTRIES), ("sector", SECTORS)):
            examples[key] = {r[0]: r[2] for r in grouped(lines, key, labels) if len(r) > 2}
        twin_sectors = grouped(lines, "sector", SECTORS)

    if "index" in conf:  # répartition officielle publiée par Amundi
        a = src["amundi"][conf["index"]]
        top = amundi_lines(a["INDEX_TOP10"])
        if not lines:  # pas de liste complète : les exemples viennent des 10 premières lignes
            for key, labels in (("country", COUNTRIES), ("sector", SECTORS)):
                examples[key] = {r[0]: r[2] for r in grouped(top, key, labels) if len(r) > 2}
        sheet = {
            "asOf": a["facts"]["INDEX_BREAKDOWNS_AS_OF_DATE"], "source": "Amundi",
            "count": a["facts"]["BENCHMARK_NUMBER_OF_COMPONENTS"],
            "countries": official(a["INDEX_COUNTRIES"], COUNTRIES, examples["country"]),
            "sectors": split_others(official(a["INDEX_SECTORS"], SECTORS, examples["sector"]), twin_sectors),
            "currencies": official(a["INDEX_CURRENCIES"], None),
            "top": top_lines(top, lines), "basis": "index",
        }
        if not swap:  # fonds physique : on précise ce qu'il détient en direct et à travers d'autres ETF
            sheet["held"], sheet["viaEtf"] = data["direct"], data["etfs"]
    else:
        sheet = {
            "asOf": as_of, "source": "Xtrackers" if conf["lines"] == "dws" else "iShares (BlackRock)", "count": len(lines),
            "countries": grouped(lines, "country", COUNTRIES, cash), "sectors": grouped(lines, "sector", SECTORS, cash),
            "currencies": grouped(as_percent(lines), "currency", None), "top": top_lines(lines),
            "basis": "index" if swap else "fund",
        }
        if swap:
            sheet["via"] = TWINS[conf["lines"]]
    sheet["top10"] = round(sum(x["w"] for x in sheet["top"]), 1)

    # chiffres clés publiés par l'émetteur
    facts = {}
    if etf["issuer"] == "Amundi":
        f = src["amundi"][etf["isin"]]["facts"]
        facts = {"ter": f["TER"], "aum": f["AUM_IN_EURO"], "currency": "EUR", "pea": f["FUND_PEA"], "bank": f["FUND_SWAP_COUNTERPART"]}
    elif etf["issuer"] == "BNP Paribas AM":
        facts = {k: src[("bnp", etf["isin"])][k] for k in ("ter", "aum", "currency", "pea")}
    elif etf["issuer"] == "iShares":
        facts = src[("facts", conf["basket"] if swap else conf["lines"])]
    elif etf["issuer"] == "Xtrackers":
        facts = src[("facts", "dws")]
    sheet["facts"] = {k: v for k, v in facts.items() if v is not None}

    if swap:
        sheet["basket"] = build_basket(etf, conf["basket"], src)
    check(sheet)
    return sheet


def build_basket(etf, where, src):
    """Ce que détient réellement un fonds à swap."""
    if where == "amundi":
        a = src["amundi"][etf["isin"]]
        return {"asOf": a["facts"]["FUND_BREAKDOWNS_AS_OF_DATE"], "top": top_names(amundi_lines(a["FUND_TOP10"])),
                "countries": main_rows(official(a["FUND_COUNTRIES"], COUNTRIES)), "sectors": main_rows(official(a["FUND_SECTORS"], SECTORS))}
    if where == "bnp":
        h = src[("bnp", etf["isin"])]["holdings"]
        out = {"asOf": h["update_date"], "count": h["holdings_number"]}
        for key, field in (("COUNTRY", "countries"), ("MSCI_SECTOR", "sectors")):
            for b in h["breakdowns"]:
                if b["level_1_type_key"] == key:
                    rows = [[BNP_LABELS.get(x["label"], x["label"]), round((x["ptf_value"] or 0) * 100, 2)] for x in b["level_1_breakdowns"]]
                    out[field] = main_rows(sorted(rows, key=lambda r: -r[1]))
        return out
    data = src[("lines", where)]
    return {"asOf": data["asOf"], "count": len(data["lines"]), "top": top_names(data["lines"]),
            "countries": main_rows(grouped(data["lines"], "country", COUNTRIES)),
            "sectors": main_rows(grouped(data["lines"], "sector", SECTORS))}


def main_rows(rows):
    return [r[:2] for r in rows if r[1] >= 1][:6]


def check(sheet):
    """Une composition incohérente n'est jamais publiée : on garde la précédente."""
    for key in ("countries", "sectors", "currencies"):
        total = sum(r[1] for r in sheet[key])
        if not 98.5 <= total <= 101.5:
            raise ValueError(f"{key} : total de {total:.1f} %")
        if any(r[1] < -0.5 for r in sheet[key]):
            raise ValueError(f"{key} : poids négatif")
    if len(sheet["top"]) < 10 or sheet["count"] < 10 or not 5 <= sheet["top10"] <= 100:
        raise ValueError("liste d'actions incomplète")
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", str(sheet["asOf"])[:10]):
        raise ValueError(f"date illisible : {sheet['asOf']}")


def overlaps(etfs, src):
    """Part commune entre deux ETF : somme, action par action, du plus petit des deux poids."""
    weights = {}
    for e in etfs:
        data = src.get(("lines", e["composition"].get("lines")))
        if data:
            weights[e["id"]] = {x["isin"]: x["w"] for x in as_percent(data["lines"])}
    out = {}
    for a, wa in weights.items():
        common = {b: round(sum(min(w, wb[i]) for i, w in wa.items() if i in wb)) for b, wb in weights.items() if b != a}
        out[a] = dict(sorted(((b, v) for b, v in common.items() if v >= 1), key=lambda x: -x[1]))
    return out


# ---------------------------------------------------------------- programme principal

def fetch_all(etfs):
    """Interroge chaque source une seule fois. Renvoie les réponses et les erreurs, source par source."""
    confs = [(e, e["composition"]) for e in etfs]
    jobs = {"amundi": lambda: fetch_amundi(sorted({c["index"] for _, c in confs if "index" in c}
                                                  | {e["isin"] for e, _ in confs if e["issuer"] == "Amundi"}))}
    ids = {c[k] for _, c in confs for k in ("lines", "basket") if isinstance(c.get(k), int)} | {EMERGING, MSCI_EX_USA}
    for pid in ids:
        jobs[("lines", pid)] = lambda pid=pid: fetch_lines(pid)
    for e, c in confs:
        if e["issuer"] == "iShares":
            pid = c.get("basket", c["lines"])
            jobs[("facts", pid)] = lambda pid=pid: fetch_ishares_facts(pid)
        elif e["issuer"] == "BNP Paribas AM":
            jobs[("bnp", e["isin"])] = lambda isin=e["isin"]: fetch_bnp(isin)
        if c.get("lines") == "dws":
            jobs[("lines", "dws")] = lambda isin=e["isin"]: fetch_dws(isin)
            jobs[("facts", "dws")] = lambda isin=e["isin"]: fetch_dws_facts(isin)

    src, errors = {}, {}
    with ThreadPoolExecutor(4) as pool:
        futures = {key: pool.submit(retry, job) for key, job in jobs.items()}
        for key, f in futures.items():
            try:
                src[key] = f.result()
            except Exception as err:
                errors[key if isinstance(key, str) else " ".join(map(str, key))] = str(err)[:200]

    # l'ACWI d'iShares détient l'Inde via un autre ETF : on le remplace par les actions indiennes du fonds émergents
    india = as_percent([x for x in src[("lines", EMERGING)]["lines"] if x["country"] == "India"]) if ("lines", EMERGING) in src else []
    for key, data in src.items():
        if key[0] == "lines":
            data["etfs"] = [next((fr for en, fr in COUNTRIES.items() if en.upper() in x["name"]), x["name"]) for x in data["lines"] if is_fund(x)]
            data["direct"] = len(data["lines"]) - len(data["etfs"])
        if key[0] == "lines" and india:
            hidden = [x for x in data["lines"] if x["isin"] == INDIA_ETF]
            data["lines"] += [{**x, "w": x["w"] * h["w"] / 100} for h in hidden for x in india]
        if key[0] == "lines":  # les autres ETF détenus (Brésil, Arabie saoudite, Chine A) ne sont pas des entreprises
            data["lines"] = sorted((x for x in data["lines"] if not is_fund(x)), key=lambda x: -x["w"])
    # pays et devises des lignes Xtrackers selon le classement MSCI ; sans ce repère, on garde la fiche précédente
    if ("lines", MSCI_EX_USA) not in src:
        src.pop(("lines", "dws"), None)
    elif ("lines", "dws") in src:
        labels = {x["isin"]: x for x in src[("lines", MSCI_EX_USA)]["lines"]}
        currency = {x["country"]: x["currency"] for x in reversed(src[("lines", MSCI_EX_USA)]["lines"])}
        for x in src[("lines", "dws")]["lines"]:
            ref = labels.get(x["isin"])
            x["country"] = ref["country"] if ref else x["country"]
            x["currency"] = ref["currency"] if ref else currency.get(x["country"], "USD")
    return src, errors


def is_fund(line):
    return bool(re.match(r"ISH(ARES)? MSCI", line["name"]))


def hours_since(stamp):
    if not stamp:
        return 1e9
    return (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(stamp)).total_seconds() / 3600


def main():
    etfs = [e for e in read_json(DATA / "etfs.json", []) if "composition" in e]
    old, base = read_json(OUT, {}), read_json(BASE, {})
    if old.get("v") != FORMAT:
        old = {}
    known = {**base.get("etfs", {}), **old.get("etfs", {})}
    for id_, sheet in base.get("etfs", {}).items():  # la copie livrée avec le code peut être plus récente
        if sheet["asOf"] > known[id_]["asOf"]:
            known[id_] = sheet

    complete = all(e["id"] in old.get("etfs", {}) for e in etfs)
    wait = RETRY_HOURS if old.get("errors") else FRESH_HOURS
    if "--force" not in sys.argv and complete and hours_since(old.get("updated")) < wait:
        print("Composition des ETF : déjà à jour")
        return

    src, errors = fetch_all(etfs)
    sheets = {}
    for e in etfs:
        try:
            sheets[e["id"]] = build(e, src)
        except Exception as err:
            errors[e["id"]] = f"{type(err).__name__} : {err}"
            if e["id"] in known:
                sheets[e["id"]] = known[e["id"]]
    common = overlaps(etfs, src)
    for id_, sheet in sheets.items():
        if id_ in common:
            sheet["overlap"] = common[id_]

    write_json(OUT, {"v": FORMAT, "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                     "errors": errors, "etfs": sheets})
    write_bundle()
    for id_, s in sheets.items():
        print(f"{id_:6s} au {s['asOf']} · {s['count']} actions · {len(s['countries'])} pays · top 10 {s['top10']} %"
              + (f" · ancienne version ({errors[id_]})" if id_ in errors else ""))
    print(f"Composition : {len(sheets)}/{len(etfs)} fiches, {len(errors)} erreur(s)", errors or "")


if __name__ == "__main__":
    main()
