# Mes ETF PEA

Site perso qui trace les cours de mes ETF depuis leur création, avec :

- **Suivi** : courbe par ETF (1J, 1S, 1M, 3M, 6M, 1A, 3A, 5A, Max), curseur de fenêtre pour zoomer, échelle log, stats court terme et long terme (perfs, volatilité, baisse max., moyennes mobiles, meilleures/pires années…), simulateur d'investissement programmé (« et si j'avais investi X € chaque mois ? ») et performances annuelles. Chaque ETF a son lien direct (`#suivi/WPEA`).
- **Fiche de chaque ETF** (`#fiche/WPEA`) : dans quoi on investit vraiment. Pays, secteurs, devises, 10 plus grosses lignes, ce que le fonds détient réellement quand il utilise un swap, part commune avec les autres ETF de la liste, frais, taille, éligibilité PEA et liens vers la page officielle.
- **Comparer & Top 10** : toutes les courbes sur le même graphique (base 0 % au début de la fenêtre), Top 10 sur 1 mois, 1 an, 3 ans et Max, tableau complet triable.
- **Market Thermometer** : score de 0 à 100 sur le contexte des marchés américains (un pour le Nasdaq 100, un pour le S&P 500), calculé à partir de 4 indicateurs (Fed et taux, VIX, Brent, tendance), avec la méthode affichée sur la page, l'évolution du score séance après séance, et un flux d'actualités filtrable.

Les données sont mises à jour automatiquement par GitHub : de 8 h à 23 h (heure de Paris), toutes les 15 minutes en semaine et toutes les heures le week-end. La nuit, la Bourse est fermée et le robot dort. Rien ne tourne sur ton PC. La pastille en haut du site indique l'âge des données. Elle affiche « Pause jusqu'à 8 h » la nuit et « Données en retard » si le robot s'est arrêté.

## Les ETF suivis

| Ticker | ETF | ISIN | PEA |
|---|---|---|---|
| PAASI | Amundi PEA Asie Émergente (MSCI Emerging Asia) | FR0013412012 | oui |
| BNK | Amundi STOXX Europe 600 Banks | LU1834983477 | oui |
| ESIT | iShares MSCI Europe Information Technology | IE00BMW42413 | oui |
| AEEM | Amundi MSCI Emerging Markets Swap | LU1681045370 | **non** |
| ESE | BNP Paribas Easy S&P 500 | FR0011550185 | oui |
| HLT | Amundi STOXX Europe 600 Healthcare | LU1834986900 | oui |
| IUSQ | iShares MSCI ACWI | IE00B6R52259 | **non** |
| GPEA | Amundi PEA Global (MSCI ACWI) | FR0014017NX3 | oui |
| WPEA | iShares MSCI World Swap PEA | IE0002XZSHO1 | oui |
| ETZ | BNP Paribas Easy STOXX Europe 600 | FR0011550193 | oui |
| PUST | Amundi PEA Nasdaq-100 | FR0011871110 | oui |
| PTPXE | Amundi PEA Japon (TOPIX) | FR0013411980 | oui |
| SPEA | iShares S&P 500 Swap PEA | IE000DQLYVB9 | oui |
| SLMA | iShares MSCI EMU Screened (ESG) | IE00BFNM3B99 | oui |
| SXR7 | iShares Core MSCI EMU | IE00B53QG562 | oui |
| DCAM | Amundi PEA Monde (MSCI World) | FR001400U5Q4 | oui |
| EXUS | Xtrackers MSCI World ex USA | IE0006WW1TQ4 | **non** |

Éligibilité vérifiée en décembre 2026 sur les sites des émetteurs et sur justETF. Pour les fonds Amundi et BNP Paribas, le robot la compare chaque jour à celle que publie l'émetteur, et la fiche affiche un avertissement en cas de désaccord. Elle peut changer : vérifie auprès de ton courtier.

## Mettre le site en ligne (gratuit, avec GitHub Pages)

1. Crée un compte sur <https://github.com> si tu n'en as pas.
2. Crée un **nouveau dépôt public** (par exemple `etf-pea`), sans README.
3. Envoie ce dossier dans le dépôt :
   ```bash
   git init -b main
   git add .
   git commit -m "Premier envoi"
   git remote add origin https://github.com/TON-PSEUDO/etf-pea.git
   git push -u origin main
   ```
4. Dans le dépôt : **Settings → Pages → Build and deployment → Source : GitHub Actions**.
5. Dans `index.html`, mets ton pseudo dans la balise `<meta name="data-remote" …>`.
6. Le site est alors sur `https://TON-PSEUDO.github.io/etf-pea/`. Ajoute-le à l'écran d'accueil de ton téléphone : il s'ouvre comme une application, avec son icône.

## Comment tournent les mises à jour

Deux robots GitHub Actions :

- **Mise à jour des données** (`.github/workflows/update.yml` + `scripts/boucle.sh`). Les déclenchements planifiés de GitHub sont très irréguliers (1 à 3 passages par jour constatés au lieu de 30). Le robot tourne donc en boucle : une fois lancé, il met à jour les données toutes les 15 minutes en semaine et se relance lui-même avant la limite de 6 heures d'une tâche. Le cron ne sert plus que de filet de sécurité pour relancer la boucle si elle s'arrête.
- **Mise en ligne du site** (`.github/workflows/deploy.yml`) : à chaque modification du code, et une fois par jour pour la copie de secours des données. Elle ajoute un numéro de version aux fichiers pour que le navigateur ne mélange pas deux versions du site.

Les données ne sont plus enregistrées dans `main` : le robot les publie sur la branche **`data`** (un seul commit, remplacé à chaque passage), que le site lit directement. La branche `main` ne contient que le code, donc plus besoin de `git pull` avant d'envoyer une modification. Si la branche `data` est injoignable, le site utilise la copie livrée avec la page.

La page lit les cours et les fiches dans un seul fichier, `data/site.json`, que le robot assemble à chaque passage. GitHub garde en effet chaque fichier en cache jusqu'à 5 minutes, indépendamment des autres : avec un fichier par ETF, la page pouvait mélanger les données de deux passages.

### La pause de nuit

De 23 h à 8 h, le robot ne fait aucun passage, sauf un seul juste après un envoi de code. Sans réglage particulier, il dort sur la machine que GitHub lui prête, ce qui la bloque pour rien. Pour la libérer, il faut une minuterie, à créer une seule fois dans le dépôt :

1. **Settings → Environments → New environment**, nom : `nuit`.
2. Coche **Wait timer**, écris `510` (minutes, soit 8 h 30), puis **Save protection rules**.

Le robot voit la minuterie tout seul : à 23 h il programme l'exécution du lendemain, GitHub la garde en attente sans réserver de machine, et elle démarre un peu avant 8 h.

### Arrêter les mises à jour

Pour arrêter les mises à jour : onglet **Actions → Mise à jour des données → ⋯ → Disable workflow**, puis annule l'exécution en cours.

## Market Thermometer

Sources, toutes gratuites et sans clé :

| Indicateur | Source |
|---|---|
| Taux directeur, taux effectif | Federal Reserve Bank of New York (API Markets Data) |
| Probabilités de la prochaine réunion | Calculées à partir des contrats à terme Fed Funds du CBOT (cours Yahoo Finance) avec la méthode publiée par CME FedWatch. L'API officielle FedWatch est payante, donc ce ne sont pas les chiffres officiels du CME, mais le même calcul. |
| Taux à 10 ans | U.S. Department of the Treasury (taux officiels quotidiens) |
| VIX | CBOE (clôtures officielles), complété par Yahoo Finance pour la dernière séance |
| Brent | Contrat ICE de l'échéance en cours (Yahoo Finance) |
| Nasdaq 100, S&P 500 | Yahoo Finance (cours différés) |

FRED n'est pas utilisé : son API demande une clé, et il ne fait que republier ces mêmes sources officielles.

La méthode du score (pondérations et règles) est détaillée sur la page, dans « Méthode de calcul du score », et dans `scripts/update_market.py`. Une donnée manquante n'est jamais remplacée : le score devient « partiel » ou n'est pas affiché.

Le calendrier des réunions de la Fed est dans `data/fomc.json` : à compléter chaque année avec les dates publiées sur <https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm>.

### Actualités (Market News)

Flux RSS publics : Federal Reserve, BEA (PIB, inflation PCE), CNBC, MarketWatch et Investing.com. Les articles sont filtrés par mots-clés, dédoublonnés et limités aux 3 derniers jours (10 jours pour les communiqués officiels).

Pour avoir le titre traduit, un résumé en français, la catégorie et l'impact estimé, il faut une clé API Claude :

1. Crée une clé sur <https://platform.claude.com> (compte payant à l'usage).
2. Dans le dépôt GitHub : **Settings → Secrets and variables → Actions → New repository secret**, nom `ANTHROPIC_API_KEY`.

La clé reste côté serveur (dans GitHub Actions) : elle n'apparaît jamais dans la page ni dans le dépôt. Sans clé, les articles s'affichent en anglais avec l'extrait d'origine et l'impact « non évalué ».

Modèle utilisé par défaut : `claude-opus-5-5`, avec un effort de réflexion réduit (`low`) et une relance automatique sur un autre modèle si une requête est refusée. Seuls les nouveaux articles sont envoyés (environ 100 par jour), soit à peu près 0,40 $ par jour (≈ 12 $ par mois). Pour réduire fortement le coût, crée une variable de dépôt `CLAUDE_MODEL` = `claude-haiku-5-5` (**Settings → Secrets and variables → Actions → Variables**) : on passe à moins de 0,50 $ par mois, avec des résumés un peu moins fins.

## Ajouter ou retirer un ETF

Modifie `data/etfs.json` (copie un bloc existant et change les champs), puis envoie la modif sur GitHub. Le robot télécharge tout l'historique du nouvel ETF au passage suivant et supprime celui des ETF retirés.

- `sources.boursorama` : `1rT` + ticker pour Euronext Paris (ex. `1rTWPEA`), `1z` + ticker pour Xetra
- `sources.yahoo` : ticker Yahoo Finance (ex. `WPEA.PA` pour Paris, `IUSQ.DE` pour Xetra)
- `primary` : la source retenue quand les deux diffèrent légèrement, l'autre sert de contrôle et de secours
- `inception` : date de création du fonds (les cours plus anciens sont ignorés), ou `firstQuote` si les premiers cours des sources sont faux
- `composition` : où lire la composition pour la fiche
  - `index` : code ISIN du fonds Amundi dont on lit la répartition officielle de l'indice
  - `lines` : numéro du fonds iShares dont on lit la liste des actions (il est dans l'adresse de sa page), ou `"dws"` pour Xtrackers
  - `basket` : pour un fonds à swap, où lire ce qu'il détient réellement (`"amundi"`, `"bnp"` ou numéro du fonds iShares)
- `about` et `page` : description de l'indice et page officielle, affichées dans la fiche

## Tester sur ton PC

```bash
py -m pip install -r requirements.txt
py scripts/update_data.py
py scripts/update_composition.py
py scripts/update_market.py
py scripts/update_news.py
py scripts/serve.py
```

Puis ouvre <http://localhost:8765>. En local, le site lit d'abord les fichiers du dossier `data/` (non versionnés), puis la branche `data` s'ils manquent.

## Sources des données

Chaque clôture est demandée à **Boursorama** et à **Yahoo Finance**, parce que chacune se trompe de temps en temps. Exemple constaté : juste après minuit, Boursorama renvoie toutes ses dates décalées d'un jour, et le cours du lundi se retrouve au dimanche. Le robot les remet en place, et rejette la réponse s'il reste un cours daté d'un jour de fermeture.

- si deux avis concordent (à 0,2 % près), c'est ce cours qui est retenu
- un cours déjà enregistré n'est remplacé que par une réponse qui colle mieux à l'autre source (Boursorama renvoie parfois d'anciennes clôtures non corrigées)
- les cours datés d'un week-end ou d'un jour férié sont refusés
- un cours isolé très éloigné des jours voisins est refusé
- les dernières semaines sont recontrôlées à chaque passage, tout l'historique deux fois par jour
- si une source se tait, l'autre prend le relais ; si les deux se taisent, les cours déjà enregistrés sont gardés

La composition des fiches vient des sites des émetteurs (Amundi, iShares/BlackRock, BNP Paribas AM, Xtrackers), relus une fois par jour par `scripts/update_composition.py`. Pour un fonds à swap, les pourcentages décrivent l'indice suivi, et le panier d'actions réellement détenu est donné à part. Si une source ne répond pas, la dernière composition connue reste affichée avec sa date (`data/composition_base.json` est la copie de départ).

Tous ces ETF sont capitalisants, donc le cours suffit pour calculer les performances : il n'y a pas de dividendes à réintégrer.
