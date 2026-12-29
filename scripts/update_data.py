"""
Met à jour les cours des ETF listés dans data/etfs.json.

- data/history/<ID>.json : cours de clôture quotidiens depuis la création
- data/intraday.json     : points 5 min (vue 1J) et 30 min (vue 1S)
- data/meta.json         : heure de mise à jour et état de chaque source
- data/site.json         : tout ce que la page affiche, en un seul fichier (voir write_bundle)

Chaque cours quotidien est demandé à deux sources, Boursorama et Yahoo Finance, car chacune
se trompe de temps en temps : dates décalées d'un jour, séances oubliées, cours aberrants.
Deux avis concordants l'emportent sur un avis isolé (voir vote()).
À chaque passage on ne recontrôle que les dernières semaines, et tout l'historique deux fois par jour.
"""

import datetime as dt
import json
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from dateutil.easter import easter

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
HIST = DATA / "history"
PARIS = ZoneInfo("Europe/Paris")
EPOCH = dt.date(1970, 1, 1)

BOURSO_URL = "https://www.boursorama.com/bourse/action/graph/ws/GetTicksEOD"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "X-Requested-With": "XMLHttpRequest",
}
BOURSO_MAX_DAYS = 7300  # Boursorama ne renvoie pas plus de 20 ans en une fois
# Boursorama n'accepte que certaines durées (30, 90, 180, 365, 730, 1825, 3650, 7300 jours) :
# avec une autre valeur (ex. 45), il renvoie des points sans date exploitable.
BOURSO_UPDATE_DAYS = 90

FORMAT = 2         # version des fichiers d'historique : un fichier plus ancien est entièrement reconstruit
AGREE = 0.002      # deux cours concordent s'ils diffèrent de moins de 0,2 %
DISAGREE = 0.03    # au-delà de 3 % d'écart sans majorité, on se fie au niveau des jours voisins
OUTLIER = 0.25     # à plus de 25 % du niveau des jours voisins, un cours isolé est aberrant
RESCALED = 0.03    # écart médian qui trahit un changement d'échelle (parts divisées ou regroupées)


# ---------------------------------------------------------------- calendrier

def market_open(day):
    """Faux le week-end et les jours où Euronext et Xetra sont fermés : aucun cours n'existe ces jours-là."""
    d = dt.date.fromisoformat(day)
    if d.weekday() >= 5 or (d.month, d.day) in {(1, 1), (5, 1), (12, 25), (12, 26)}:
        return False
    return (d - easter(d.year)).days not in (-2, 1)  # Vendredi saint et lundi de Pâques


def weekend(day):
    return dt.date.fromisoformat(day).weekday() >= 5


# ---------------------------------------------------------------- Boursorama

def bourso_ticks(symbol, length, period):
    # un identifiant différent à chaque appel, sinon la réponse peut sortir d'un cache vieux de plusieurs heures
    r = requests.get(BOURSO_URL, params={"symbol": symbol, "length": length, "period": period, "guid": uuid.uuid4().hex},
                     headers=HEADERS, timeout=30)
    time.sleep(0.4)  # on reste poli avec le serveur
    r.raise_for_status()
    js = r.json()
    if not isinstance(js, dict) or not js.get("d") or not js["d"].get("QuoteTab"):
        raise ValueError("réponse vide")
    return js["d"]["QuoteTab"]


def bourso_daily(symbol, full):
    ticks = bourso_ticks(symbol, BOURSO_MAX_DAYS if full else BOURSO_UPDATE_DAYS, 0)
    # "d" = nombre de jours depuis le 01/01/1970 : on vérifie que ce sont bien des dates plausibles
    if not all(10000 < t["d"] < 40000 for t in ticks):
        raise ValueError("dates incohérentes dans la réponse")
    series = {(EPOCH + dt.timedelta(days=t["d"])).isoformat(): t["c"] for t in ticks if t["c"] and t["c"] > 0}
    # après minuit, toutes les dates arrivent décalées d'un jour (le cours du lundi est au dimanche) : on les remet
    # en place, et on n'accepte le résultat que si plus aucun cours ne tombe un jour de fermeture
    if sum(weekend(d) for d in series) > 1:
        series = {(dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat(): c for d, c in series.items()}
        if not all(market_open(d) for d in series):
            raise ValueError("dates incohérentes dans la réponse")
    return series


def bourso_intraday(symbol, days, minutes):
    points = []
    for t in bourso_ticks(symbol, days, minutes):
        # "d" = AAMMJJ * 10000 + minutes écoulées depuis minuit (heure de Paris)
        day, mins = divmod(t["d"], 10000)
        yy, rest = divmod(day, 10000)
        mm, dd = divmod(rest, 100)
        when = dt.datetime(2000 + yy, mm, dd, mins // 60, mins % 60, tzinfo=PARIS)
        if t["c"] and t["c"] > 0:
            points.append([int(when.timestamp() * 1000), t["c"]])
    return points


# ---------------------------------------------------------------- Yahoo

def yahoo_daily(ticker, full):
    import yfinance as yf
    h = yf.Ticker(ticker).history(period="max" if full else "3mo", auto_adjust=False)
    if h.empty:
        raise ValueError("aucune donnée")
    return {d.date().isoformat(): round(float(c), 4) for d, c in h["Close"].items() if c == c and c > 0}


def yahoo_intraday(ticker, period, interval):
    import yfinance as yf
    h = yf.Ticker(ticker).history(period=period, interval=interval)
    if h.empty:
        raise ValueError("aucune donnée")
    return [[int(d.timestamp() * 1000), round(float(c), 4)] for d, c in h["Close"].items() if c == c and c > 0]


# ---------------------------------------------------------------- utilitaires

def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def retry(fn, *args, tries=3):
    """Les deux sites répondent parfois à vide : on redemande avant d'abandonner."""
    for left in range(tries - 1, -1, -1):
        try:
            return fn(*args)
        except Exception:
            if not left:
                raise
            time.sleep(1.5)


def source_order(etf):
    """Source principale d'abord, puis l'autre, qui sert de contrôle et de secours."""
    others = [s for s in etf["sources"] if s != etf["primary"]]
    return [etf["primary"]] + others


# ---------------------------------------------------------------- contrôle des cours

def vote(stored, primary, control, level):
    """Cours retenu pour une séance passée. level = niveau médian des jours voisins."""
    # Boursorama répond depuis plusieurs serveurs, et certains ignorent les clôtures corrigées après coup : un cours
    # enregistré n'est remplacé que par une réponse qui colle mieux à l'autre source
    known = [v for v in (stored, primary) if v]
    if control:
        known.sort(key=lambda v: abs(v / control - 1))
    if known and any(abs(known[0] / w - 1) <= AGREE for w in (*known[1:], control) if w):
        return known[0]
    # pas de majorité : on garde le cours déjà enregistré, sinon la source principale...
    opinions = [v for v in (stored, primary, control) if v]
    if max(opinions) / min(opinions) - 1 > DISAGREE:  # ... sauf si l'écart est grand
        opinions.sort(key=lambda v: abs(v / level - 1))
    return opinions[0] if abs(opinions[0] / level - 1) <= OUTLIER else None


def scale(stored, new):
    """Rapport médian entre une source et l'historique enregistré (0,2 = parts divisées par 5)."""
    ratios = [new[d] / stored[d] for d in sorted(new) if d in stored][:-3]
    return statistics.median(ratios) if len(ratios) >= 10 else 1


def merge(stored, primary, control, today, live):
    """Fusionne l'historique enregistré et les séries des deux sources (vides quand elles n'ont pas répondu)."""
    found = [f for f in (primary, control) if f]
    covered = min(max(min(f) for f in found), today)  # à partir d'ici, toutes les sources se prononcent
    known = set(stored) | set(primary) | set(control) | ({today} if live else set())
    days = sorted(d for d in known if market_open(d) and d <= today)
    out = {}
    for i, d in enumerate(days):
        s, p, c = stored.get(d), primary.get(d), control.get(d)
        if d == today:
            value = live or p or c or s
        elif not p and not c and d >= covered and len(found) > 1:
            continue  # séance que personne ne connaît : date erronée
        else:
            near = [v for n in days[max(0, i - 3):i + 4] for src in (stored, primary, control) if (v := src.get(n))]
            value = vote(s, p, c, statistics.median(near))
        if value:
            out[d] = value
    return out


def update_history(etf, status, before, live):
    path = HIST / f"{etf['id']}.json"
    old = read_json(path, {})
    stored = dict(zip(old.get("dates", []), old.get("close", [])))
    now = dt.datetime.now(PARIS)
    today = now.date().isoformat()
    if now.hour < 9:  # avant l'ouverture, un cours daté du jour n'est que la clôture de la veille
        today = (now.date() - dt.timedelta(days=1)).isoformat()
    rebuild = old.get("v") != FORMAT
    check = f"{now:%Y-%m-%d} {'soir' if now.hour >= 18 else 'journée'}"
    full = rebuild or before.get("fullCheck") != check

    found, errors = {}, []
    for src in source_order(etf):
        fetch = bourso_daily if src == "boursorama" else yahoo_daily
        try:
            found[src] = retry(fetch, etf["sources"][src], full)
        except Exception as e:
            errors.append(f"{src} : {e}")

    if rebuild and found:  # on ne reprend de l'ancien fichier que ce que les sources ne couvrent plus
        first = min(min(f) for f in found.values())
        stored = {d: v for d, v in stored.items() if d < first}
    elif stored:
        factors = {src: scale(stored, f) for src, f in found.items()}
        moved = [src for src, k in factors.items() if abs(k - 1) > RESCALED]
        if len(moved) == 2 and abs(factors[moved[0]] / factors[moved[1]] - 1) < RESCALED:
            k = factors[moved[0]]  # confirmé par les deux sources : tout l'historique change d'échelle
            stored = {d: round(v * k, 4) for d, v in stored.items()}
            status["rescaled"] = round(k, 4)
        else:
            for src in moved:
                errors.append(f"{src} : échelle différente (x {factors[src]:.3f})")
                del found[src]
    if errors:
        status["warnings"] = errors
    if not found:
        status["error"] = " | ".join(errors)
        return False

    primary = found.get(etf["primary"], {})
    control = next((f for src, f in found.items() if src != etf["primary"]), {})
    series = merge(stored, primary, control, today, live)
    start = etf.get("firstQuote", etf["inception"])
    series = {d: v for d, v in series.items() if d >= start}
    dates = sorted(series)
    if len(dates) < 2:
        status["error"] = "historique vide"
        return False

    both = len(found) == 2
    write_json(path, {"id": etf["id"], "v": FORMAT if both or not rebuild else 1,
                      "dates": dates, "close": [series[d] for d in dates]})
    status["source"] = next(iter(found))
    status["first"], status["last"], status["points"] = dates[0], dates[-1], len(dates)
    if both and full:  # clôtures connues des deux sources, combien sont identiques, et l'écart habituel des autres
        status["fullCheck"] = check
        a, b = found.values()
        gaps = [abs(a[d] / b[d] - 1) for d in dates if d in a and d in b]
        others = [g for g in gaps if g > AGREE]
        status["compared"], status["confirmed"] = len(gaps), len(gaps) - len(others)
        status["gap"] = round(statistics.median(others), 4) if others else 0
    else:
        for key in ("fullCheck", "compared", "confirmed", "gap"):
            if key in before:
                status[key] = before[key]
    if not rebuild:
        fixed = [d for d, v in zip(old["dates"], old["close"]) if d < today and "rescaled" not in status
                 and (d not in series or abs(series[d] / v - 1) > AGREE)]
        if fixed:
            status["fixed"] = fixed
    return True


def update_intraday(etf):
    for src in source_order(etf):
        symbol = etf["sources"][src]
        try:
            if src == "boursorama":
                views = {"day": retry(bourso_intraday, symbol, 1, 5), "week": retry(bourso_intraday, symbol, 5, 30)}
            else:
                views = {"day": retry(yahoo_intraday, symbol, "1d", "5m"), "week": retry(yahoo_intraday, symbol, "5d", "30m")}
        except Exception:
            continue
        # points hors séance ou datés d'un week-end : la réponse est à jeter
        when = [dt.datetime.fromtimestamp(p[0] / 1000, PARIS) for p in views["day"] + views["week"]]
        if views["day"] and all(w.weekday() < 5 and 7 <= w.hour < 23 for w in when):
            return {**views, "source": src}
    return None


def live_quote(intraday):
    """Dernier cours de la séance en cours. Après la clôture, le cours officiel des sources est plus juste."""
    now = dt.datetime.now(PARIS)
    if not intraday or now.hour * 60 + now.minute > 17 * 60 + 45:
        return None
    ts, price = intraday["day"][-1]
    return price if dt.datetime.fromtimestamp(ts / 1000, PARIS).date() == now.date() else None


def update_etf(etf, before):
    status = {}
    intraday = update_intraday(etf)
    ok = update_history(etf, status, before, live_quote(intraday))
    status["intraday"] = intraday["source"] if intraday else "échec"
    return ok, status, intraday


def write_bundle():
    """Rassemble ce que la page affiche. GitHub garde chaque fichier en cache jusqu'à 5 minutes, indépendamment des
    autres : avec plusieurs fichiers, la page pouvait mélanger les données de deux passages du robot."""
    etfs = read_json(DATA / "etfs.json", [])
    history = {e["id"]: read_json(HIST / f"{e['id']}.json", None) for e in etfs}
    write_json(DATA / "site.json", {
        "etfs": etfs,
        "meta": read_json(DATA / "meta.json", {}),
        "intraday": read_json(DATA / "intraday.json", {}),
        "composition": read_json(DATA / "composition.json", None),
        "history": {k: h for k, h in history.items() if h},
    })


def main():
    etfs = read_json(DATA / "etfs.json", [])
    old_intraday = read_json(DATA / "intraday.json", {})
    old_meta = read_json(DATA / "meta.json", {}).get("etfs", {})
    meta = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "etfs": {}}
    intraday = {}
    ok_count = 0

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda e: update_etf(e, old_meta.get(e["id"], {})), etfs))
    for etf, (ok, status, intra) in zip(etfs, results):
        ok_count += ok
        intraday[etf["id"]] = intra or old_intraday.get(etf["id"])
        meta["etfs"][etf["id"]] = status
        print(f"{etf['id']:6s} {status}")

    # un ETF retiré de etfs.json ne laisse pas de fichier d'historique derrière lui
    known = {etf["id"] for etf in etfs}
    for old_file in HIST.glob("*.json"):
        if etfs and old_file.stem not in known:
            old_file.unlink()
            print(f"Historique supprimé : {old_file.name}")

    write_json(DATA / "intraday.json", intraday)
    write_json(DATA / "meta.json", meta)
    write_bundle()
    print(f"{ok_count}/{len(etfs)} ETF mis à jour")
    if ok_count == 0:
        sys.exit(1)  # tout a échoué : le workflow GitHub passe en rouge et envoie un mail


if __name__ == "__main__":
    main()
