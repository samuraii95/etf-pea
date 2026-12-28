// Vue « Fiche » d'un ETF : dans quoi on investit vraiment (pays, secteurs, devises, principales lignes).
// Les données viennent de data/composition.json, préparé par scripts/update_composition.py.
import { $, nf, NBSP, esc, fmtDay, tile } from "./ui.js";
import { DAY } from "./stats.js";

const REST = ["Autres", "Liquidités"]; // lignes qui ne sont ni un pays ni un secteur : en gris
const isRest = name => REST.some(r => name.startsWith(r));
const SECTOR_HELP = {
  "Communication": "télécoms, médias, internet",
  "Consommation discrétionnaire": "auto, luxe, loisirs, vente en ligne",
  "Consommation de base": "alimentation, boissons, hygiène",
  "Matériaux": "chimie, métaux, mines",
  "Services aux collectivités": "électricité, gaz, eau",
};
const WHERE = {
  "États-Unis": "aux", "Pays-Bas": "aux", "Philippines": "aux", "Émirats arabes unis": "aux",
  "Japon": "au", "Royaume-Uni": "au", "Canada": "au", "Danemark": "au", "Portugal": "au", "Brésil": "au", "Mexique": "au",
  "Taïwan": "à", "Hong Kong": "à", "Singapour": "à",
};
const where = country => `${WHERE[country] || "en"} ${country}`;
const list = items => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} et ${items.at(-1)}`);

const share = w => nf(w < 0.1 ? 2 : 1).format(w) + NBSP + "%";
const round = w => nf(0).format(w) + NBSP + "%";
const day = iso => fmtDay(Date.parse(iso.slice(0, 10) + "T00:00:00Z"));
const money = ({ aum, currency }) => {
  const symbol = { EUR: "€", USD: "$" }[currency] || ` ${currency}`;
  return aum >= 1e9 ? `${nf(1).format(aum / 1e9)}${NBSP}Md${symbol}` : `${nf(0).format(aum / 1e6)}${NBSP}M${symbol}`;
};
const currencies = new Intl.DisplayNames("fr", { type: "currency" });
const currencyName = code => {
  if (isRest(code)) return "Autres devises";
  const name = currencies.of(code);
  return `${name[0].toUpperCase()}${name.slice(1)}`;
};

// Barres horizontales sur une échelle commune de 0 à 100 % : on peut comparer un ETF à l'autre d'un coup d'œil
function bars(rows, { limit = 8, label = x => x, help = {}, more = "autres" } = {}) {
  const shown = rows.length <= limit + 1 ? rows.length : limit;
  const items = rows.map(([name, w, names], i) => `<li ${i >= shown ? "hidden" : ""} class="${isRest(name) ? "rest" : ""}" title="${esc(label(name))} : ${nf(2).format(w)}${NBSP}%">
      <span class="bn">${esc(label(name))}${help[name] ? ` <small>${esc(help[name])}</small>` : ""}</span><b>${share(w)}</b>
      <span class="bt"><i style="width:${Math.min(100, Math.max(0, w))}%"></i></span>
      ${names?.length ? `<small class="be">${names.map(esc).join(", ")}</small>` : ""}</li>`).join("");
  const button = shown < rows.length
    ? `<button type="button" class="ghost-btn small" data-more="Voir les ${rows.length - shown} ${more}">Voir les ${rows.length - shown} ${more}</button>` : "";
  return `<ol class="bars">${items}</ol>${button}`;
}

// Deux ou trois phrases simples, écrites à partir des chiffres
export function summary(f) {
  const main = (rows, min) => rows.filter(r => !isRest(r[0]) && r[1] >= min).slice(0, 3);
  const countries = main(f.countries, 1), sectors = main(f.sectors, 2);
  const euros = countries.map(([name, w], i) =>
    `<b>${nf(0).format(w)}${NBSP}€</b> ${i ? "" : "suivent des entreprises situées "}${where(name)}`);
  return [
    countries[0][1] >= 99.5
      ? `Tout l'argent investi suit des entreprises situées <b>${where(countries[0][0])}</b>.`
      : `Sur 100${NBSP}€ investis, environ ${list(euros)}.`,
    sectors[0][1] >= 95
      ? `Un seul secteur${sectors[0][1] < 99.5 ? ` ou presque (${round(sectors[0][1])})` : ""} : <b>${esc(sectors[0][0].toLowerCase())}</b>.`
      : `Secteurs les plus lourds : ${list(sectors.map(([name, w]) => `<b>${esc(name.toLowerCase())}</b> (${round(w)})`))}.`,
    `Les 10 plus grosses lignes pèsent <b>${round(f.top10)}</b> du total, dont ${share(f.top[0].w)} pour ${esc(f.top[0].name)}.`,
  ].join(" ");
}

function overview(e, f) {
  const nb = rows => rows.filter(r => !isRest(r[0])).length;
  const first = rows => rows.find(r => !isRest(r[0]));
  const ter = f.facts.ter ?? e.ter;
  const old = Date.now() - Date.parse(f.asOf.slice(0, 10)) > 15 * DAY;
  return `<div class="card fiche-top">
    <h2>Dans quoi j'investis ?</h2>
    ${e.about ? `<p class="fiche-about">${esc(e.about)}</p>` : ""}
    <p>${summary(f)}</p>
    <div class="tiles">
      ${tile("Actions", nf(0).format(f.count), f.basis === "fund" ? "détenues par le fonds" : "dans l'indice suivi")}
      ${tile("Pays", nf(0).format(nb(f.countries)), nb(f.countries) > 1 ? `le premier : ${esc(first(f.countries)[0])}` : esc(first(f.countries)[0]))}
      ${tile("Poids du top 10", round(f.top10), "les 10 plus grosses lignes")}
      ${tile("Frais par an", nf(2).format(ter) + NBSP + "%", `soit ${nf(ter * 10 % 1 ? 2 : 0).format(ter * 10)}${NBSP}€ pour 1${NBSP}000${NBSP}€`)}
      ${f.facts.aum ? tile("Taille du fonds", money(f.facts), "argent géré, toutes parts") : ""}
    </div>
    <p class="muted small">${old ? "⚠ La source n'a pas répondu récemment. " : ""}Composition au ${day(f.asOf)} · source : ${esc(f.source)}${f.via ? `, d'après le fonds ${esc(f.via)}, qui achète réellement toutes les actions de cet indice` : ""}.</p>
  </div>`;
}

function topLines(f) {
  return `<div class="card"><h2>Les 10 plus grosses lignes</h2>
    <ol class="rank lines">${f.top.map((x, i) => `<li><span class="pos">${i + 1}</span>
      <div><div class="rn">${esc(x.name)}</div><div class="rs">${esc(x.country)} · ${esc(x.sector)}</div></div>
      <div class="rv">${share(x.w)}</div></li>`).join("")}</ol></div>`;
}

function currencyCard(f) {
  const euro = f.currencies.find(r => r[0] === "EUR")?.[1] || 0;
  const [code, w] = f.currencies.find(r => r[0] !== "EUR") || [];
  const loss = x => nf(x < 9.95 ? 1 : 0).format(x) + NBSP + "%";
  const drop = w >= 50
    ? `Si le ${esc(currencies.of(code))} baissait de 10${NBSP}% face à l'euro, l'ETF perdrait environ ${loss(w / 10)}`
    : `Si toutes ces devises étrangères baissaient ensemble de 10${NBSP}% face à l'euro, l'ETF perdrait environ ${loss((100 - euro) / 10)}`;
  const note = euro >= 75
    ? `${euro >= 95 ? "Presque tout" : "L'essentiel"} est coté en euros : les taux de change jouent peu.`
    : `Tu achètes en euros, mais cet ETF n'est pas protégé contre les variations de change. ${drop}, même sans mouvement des actions. Et inversement en cas de hausse.`;
  return `<div class="card"><h2>Devises</h2>${bars(f.currencies, { limit: 6, label: currencyName, more: "autres devises" })}<p class="muted small">${note}</p></div>`;
}

// Fonds à swap : il ne détient pas les actions de l'indice, on montre ce qu'il a vraiment
function insideCard(e, f) {
  if (!f.basket) {
    const via = f.viaEtf?.length
      ? `L'indice compte ${nf(0).format(f.count)} actions. Le fonds en achète ${nf(0).format(f.held)} en direct, et passe par d'autres ETF iShares pour certains marchés (${list(f.viaEtf.map(esc))}). Les pourcentages de cette page sont ceux de l'indice complet.`
      : "Les pourcentages de cette page sont ceux de son propre portefeuille.";
    return `<div class="card"><h2>Ce que le fonds détient vraiment</h2>
      <p><b>Cet ETF achète réellement les actions de son indice</b> (réplication physique).</p><p>${via}</p></div>`;
  }
  const b = f.basket;
  const inline = rows => rows.map(([name, w]) => `${esc(name)} ${round(w)}`).join(", ");
  const banks = f.facts.bank ? f.facts.bank.split(",").map(x => esc(x.trim())) : [];
  const irish = b.countries?.some(([name, w]) => name === "États-Unis" && w >= 10)
    ? " Des sociétés classées ici aux États-Unis, comme Linde ou Trane Technologies, ont leur siège légal en Irlande et comptent donc pour le PEA." : "";
  const rows = [
    banks.length && [banks.length > 1 ? "Banques du swap" : "Banque du swap", list(banks)],
    b.count && ["Lignes dans le panier", nf(0).format(b.count)],
    b.top?.length && ["Principales lignes", inline(b.top)],
    b.countries?.length && ["Pays du panier", inline(b.countries)],
    b.sectors?.length && ["Secteurs du panier", inline(b.sectors)],
  ].filter(Boolean);
  return `<div class="card"><h2>Ce que le fonds détient vraiment</h2>
    <p><b>Cet ETF suit son indice sans en acheter les actions.</b> Il détient un panier d'autres actions, et ${banks.length === 1 ? "une banque lui verse" : "une ou plusieurs banques lui versent"} la performance de l'indice en échange de celle du panier : c'est un « swap ».</p>
    <p>Ton gain ou ta perte dépend de l'indice décrit plus haut, pas du panier ci-dessous.</p>
    <table class="kv">${rows.map(([k, v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join("")}</table>
    <p class="muted small">Panier au ${day(b.asOf)}. ${e.pea ? `C'est ce montage qui rend l'ETF éligible au PEA : il faut au moins 75${NBSP}% d'actions de sociétés ayant leur siège dans l'Espace économique européen, le reste peut venir d'ailleurs.${irish} ` : ""}Risque propre au swap : la défaillance de la banque. La réglementation européenne limite à 10${NBSP}% de l'actif la somme qu'un fonds peut avoir en jeu avec une même banque.</p></div>`;
}

function overlapCard(e, f, byId) {
  const rows = Object.entries(f.overlap || {}).filter(([id, v]) => byId[id] && v >= 5).slice(0, 7);
  const body = !f.overlap
    ? `<p class="muted">Calcul impossible pour cet ETF : la liste complète des actions de son indice n'est pas publiée.</p>`
    : !rows.length
      ? `<p class="muted">Presque rien en commun avec les autres ETF de ta liste (moins de 5${NBSP}%).</p>`
      : `<ol class="bars links">${rows.map(([id, v]) => `<li data-id="${esc(id)}" tabindex="0" role="link">
          <span class="bn">${esc(byId[id].name)} <small>${esc(id)}</small></span><b>${round(v)}</b>
          <span class="bt"><i style="width:${v}%"></i></span></li>`).join("")}</ol>`;
  return `<div class="card"><h2>En commun avec tes autres ETF</h2>
    <p class="muted small">Part du portefeuille qui se retrouve à l'identique dans un autre ETF de ta liste. À 100${NBSP}%, les deux suivent les mêmes actions dans les mêmes proportions : les cumuler ne diversifie pas.</p>${body}</div>`;
}

// Affiche la fiche de l'ETF e. f = sa composition (peut manquer), rows = lignes de la carte d'identité
export function renderFiche(e, f, byId, rows) {
  const identity = `<div class="card"><h2>Carte d'identité</h2>
    <table class="kv" id="fund-sheet">${rows.map(([k, v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join("")}</table></div>`;
  $("#view-fiche").innerHTML = !f
    ? `<div class="card"><h2>Dans quoi j'investis ?</h2>${e.about ? `<p class="fiche-about">${esc(e.about)}</p>` : ""}
        <p class="muted">La composition détaillée de cet ETF n'est pas encore disponible. Elle est ajoutée au prochain passage du robot de mise à jour.</p></div>${identity}`
    : `${overview(e, f)}
      <div class="two-col">
        <div class="card"><h2>Pays</h2>${bars(f.countries, { limit: 10, more: "autres pays" })}</div>
        <div class="card"><h2>Secteurs</h2>${bars(f.sectors, { limit: 11, help: SECTOR_HELP, more: "autres secteurs" })}</div>
      </div>
      <div class="two-col">${topLines(f)}${overlapCard(e, f, byId)}</div>
      <div class="two-col">${insideCard(e, f)}${currencyCard(f)}</div>
      ${identity}`;
}

// Boutons « Voir les autres » et liens vers les autres ETF
export function bindFiche(openEtf) {
  const box = $("#view-fiche");
  const open = ev => { const li = ev.target.closest(".bars.links li[data-id]"); if (li) openEtf(li.dataset.id); };
  box.addEventListener("click", ev => {
    const more = ev.target.closest("button[data-more]");
    if (!more) return open(ev);
    const items = [...more.previousElementSibling.children];
    const closed = items.some(li => li.hidden);
    if (closed) more.dataset.shown = items.filter(li => !li.hidden).length;
    items.forEach((li, i) => { li.hidden = !closed && i >= +more.dataset.shown; });
    more.textContent = closed ? "Réduire la liste" : more.dataset.more;
  });
  box.addEventListener("keydown", ev => { if (ev.key === "Enter") open(ev); });
}
