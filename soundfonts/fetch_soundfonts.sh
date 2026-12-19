#!/usr/bin/env bash
# Télécharge les soundfonts libres utilisés par TakeOne.
#
# Usage : ./fetch_soundfonts.sh [dossier_de_destination]
# Par défaut, les fichiers sont placés dans le dossier qui contient ce script.
#
# Les six soundfonts Saint James Orchestra sont distribués sous licence GPL-3.0
# par le projet open-soundfonts. Le piano SalamanderC5 n'est PAS inclus : sa
# licence du fabricant (hed-sounds) est non commerciale. Pour l'obtenir, télécharge
# SalamanderC5-Lite depuis https://sites.google.com/view/hed-sounds/salamander-c5-light
# et place le fichier SalamanderC5.sf2 dans ce dossier.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${1:-$SCRIPT_DIR}"
BASE_URL="https://raw.githubusercontent.com/open-soundfonts/Saint_James_Orchestra_soundfonts/master"

mkdir -p "$DEST"

FILES=(
    "SJO_Strings.sf2"
    "SJO_French_Horn.sf2"
    "SJO_Choir_Aahs.sf2"
    "SJO_Flute.sf2"
    "SJO_Harp.sf2"
    "SJO_Marimbas.sf2"
)

for file in "${FILES[@]}"; do
    if [[ -f "$DEST/$file" ]]; then
        echo "Déjà présent : $file"
        continue
    fi
    echo "Téléchargement de $file…"
    curl -fL --retry 3 --max-time 120 -o "$DEST/$file" "$BASE_URL/$file"
done

if [[ ! -f "$DEST/LICENSE-Saint-James-Orchestra.txt" ]]; then
    echo "Téléchargement de la licence…"
    curl -fL --retry 3 --max-time 60 -o "$DEST/LICENSE-Saint-James-Orchestra.txt" "$BASE_URL/LICENSE"
fi

cat <<EOF

Terminé. Soundfonts installés dans : $DEST

Rappel : le piano SalamanderC5.sf2 n'est pas fourni avec TakeOne (licence
non commerciale du fabricant). Télécharge-le depuis la page officielle
hed-sounds et place-le dans ce dossier pour l'activer dans l'onglet MIDI.
EOF
