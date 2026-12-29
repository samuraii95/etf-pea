#!/usr/bin/env bash
# Boucle du robot GitHub (voir .github/workflows/update.yml).
# À chaque tour : récupère le code à jour, télécharge les données, les publie sur la branche « data ».
# S'arrête au bout de DUREE_MAX secondes (le workflow se relance alors) ou dès qu'une exécution
# plus récente a pris le relais. De 23 h à 8 h (heure de Paris), la Bourse est fermée : le robot dort.

set -u

DUREE_MAX=${DUREE_MAX:-19800}          # 5 h 30 : on passe le relais avant la limite de 6 h d'une tâche GitHub
PAUSE_SEANCE=${PAUSE_SEANCE:-900}      # 15 min de 8 h 55 à 23 h, du lundi au vendredi
PAUSE_HORS_SEANCE=${PAUSE_HORS_SEANCE:-3600}
PUB="${RUNNER_TEMP:-/tmp}/publication"
DEPOT=${DEPOT:-"https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"}
depart=${DEPART:-maintenant}           # « maintenant » : un premier passage tout de suite, même la nuit
debut=$(date +%s)

heure() { echo $((10#$(TZ=Europe/Paris date +%H%M))); }   # 8 h 05 -> 805

la_nuit() {
  local h
  h=$(heure)
  [ "$h" -ge 2300 ] || [ "$h" -lt 800 ]
}

en_seance() {
  local h
  h=$(heure)
  [ "$(TZ=Europe/Paris date +%u)" -le 5 ] && [ "$h" -ge 855 ] && [ "$h" -lt 2300 ]
}

minutes_avant_8h() {
  local h
  h=$(heure)
  echo $(( (480 - h / 100 * 60 - h % 100 + 1440) % 1440 ))
}

compter() {   # nombre d'autres exécutions de ce robot qui remplissent la condition $1
  local n
  n=$(gh run list --repo "$GITHUB_REPOSITORY" --workflow "$WORKFLOW" --limit 30 --json databaseId,number,status,event,startedAt \
        --jq "[.[] | select(.databaseId != $GITHUB_RUN_ID and ($1))] | length" 2>/dev/null)
  echo "${n:-0}"
}

# Une exécution plus récente (lancée à la main, par un envoi de code ou par relais) prend la main.
# Une exécution du cron s'arrête d'elle-même si une boucle tourne : elle ne compte que si elle a duré plus de 5 min.
releve_arrivee() {
  [ "$(compter ".number > $GITHUB_RUN_NUMBER and (.status == \"in_progress\" or .status == \"queued\")
                and (.event != \"schedule\" or (.startedAt | fromdate) < now - 300)")" -gt 0 ]
}

terminer() {   # $1 = suite à donner : non, maintenant, minuterie ou sommeil (voir « depart » dans update.yml)
  echo "relais=$1" >> "$GITHUB_OUTPUT"
  exit 0
}

charger_donnees() {   # reprend les dernières données publiées (historiques, score, actualités déjà analysées)
  if git fetch -q --depth=1 origin data 2>/dev/null; then
    mkdir -p data
    git archive FETCH_HEAD | tar -x -C data
    git checkout -q -- data/etfs.json data/fomc.json data/composition_base.json   # la configuration vient toujours de main
    echo "Données précédentes reprises depuis la branche data"
  else
    echo "Pas encore de branche data : téléchargement complet"
  fi
}

mettre_a_jour_le_code() {   # scripts et liste des ETF à jour sans attendre le prochain relais
  if git fetch -q --depth=1 origin main; then
    # (pas ce script lui-même : on ne remplace pas un script en cours d'exécution)
    git checkout -q -f FETCH_HEAD -- 'scripts/*.py' data/etfs.json data/fomc.json data/composition_base.json || true
  fi
}

publier() {
  rm -rf "$PUB" && mkdir -p "$PUB" && cp -r data/. "$PUB"/
  git -C "$PUB" init -q -b data
  git -C "$PUB" add -A
  git -C "$PUB" -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
      commit -q -m "Données du $(date -u +'%Y-%m-%d %H:%M') UTC"
  git -C "$PUB" push -q -f "$DEPOT" data && echo "Données publiées"
}

entretien() {   # une fois par jour : copie de secours du site à jour, cron de secours gardé actif
  local jour fait=data/entretien.txt   # publié avec les données, pour que le relais suivant sache que c'est fait
  jour=$(TZ=Europe/Paris date +%F)
  [ "$jour" = "$(cat "$fait" 2>/dev/null)" ] && return
  gh workflow run deploy.yml --repo "$GITHUB_REPOSITORY" --ref main || true
  gh workflow enable "$WORKFLOW" --repo "$GITHUB_REPOSITORY" || true
  echo "$jour" > "$fait"
}

attendre() {   # $1 = secondes ; on s'arrête dès que la nuit commence et, hors séance, dès l'ouverture
  local fin=$(( $(date +%s) + $1 ))
  while [ "$(date +%s)" -lt "$fin" ] && ! la_nuit; do
    sleep 60
    if [ "$2" = "hors" ] && en_seance; then break; fi
  done
}

# Si l'environnement GitHub « nuit » a une minuterie (facultatif, voir le README), une nouvelle exécution attend le
# matin à notre place sans occuper de machine. Sinon, ou s'il reste moins de temps que la minuterie, on dort ici.
dormir() {
  local minuterie
  if [ "$(compter '.status == "waiting"')" -gt 0 ]; then
    echo "Une autre exécution attend déjà le matin : arrêt."
    terminer non
  fi
  minuterie=$(gh api "repos/$GITHUB_REPOSITORY/environments/nuit" --jq '[.protection_rules[].wait_timer // 0] | max' 2>/dev/null)
  if [[ "$minuterie" =~ ^[1-9][0-9]*$ ]] && [ "$(minutes_avant_8h)" -ge "$minuterie" ]; then
    terminer minuterie
  fi
  echo "Pause jusqu'à 8 h"
  while la_nuit; do
    if releve_arrivee; then terminer non; fi
    if [ $(( $(date +%s) - debut )) -ge "$DUREE_MAX" ]; then terminer sommeil; fi
    sleep 120
  done
}

charger_donnees
while true; do
  if releve_arrivee; then
    echo "Une exécution plus récente prend le relais : arrêt."
    terminer non
  fi
  if la_nuit && [ "$depart" != maintenant ]; then
    dormir
    continue
  fi
  depart=fait

  mettre_a_jour_le_code
  python scripts/update_data.py   || echo "::warning::Cours des ETF : échec de ce passage"
  python scripts/update_composition.py || echo "::warning::Fiches des ETF : échec de ce passage"
  python scripts/update_market.py || echo "::warning::Market Thermometer : échec de ce passage"
  python scripts/update_news.py   || echo "::warning::Actualités : échec de ce passage"
  publier || echo "::warning::Publication impossible à ce passage"
  entretien

  la_nuit && continue
  if en_seance; then pause=$PAUSE_SEANCE; mode=seance; else pause=$PAUSE_HORS_SEANCE; mode=hors; fi
  # pas le temps de faire une pause et un tour de plus : on passe le relais maintenant
  if [ $(( $(date +%s) - debut + pause + 300 )) -ge "$DUREE_MAX" ]; then
    terminer maintenant
  fi
  attendre "$pause" "$mode"
done
