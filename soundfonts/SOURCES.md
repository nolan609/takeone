# Sources des soundfonts

TakeOne propose sept sons dans l’onglet **MIDI → Son de l’instrument**.

| Option | Fichier | Source | Licence |
| --- | --- | --- | --- |
| Salamander C5 — Piano | `SalamanderC5.sf2` | https://sites.google.com/view/hed-sounds/salamander-c5-light | Non commerciale (fabricant) |
| Cordes | `SJO_Strings.sf2` | https://github.com/open-soundfonts/Saint_James_Orchestra_soundfonts | GPL-3.0 |
| Cor d’harmonie | `SJO_French_Horn.sf2` | même dépôt Saint James Orchestra | GPL-3.0 |
| Chœur | `SJO_Choir_Aahs.sf2` | même dépôt Saint James Orchestra | GPL-3.0 |
| Flûte | `SJO_Flute.sf2` | même dépôt Saint James Orchestra | GPL-3.0 |
| Harpe | `SJO_Harp.sf2` | même dépôt Saint James Orchestra | GPL-3.0 |
| Marimba | `SJO_Marimbas.sf2` | même dépôt Saint James Orchestra | GPL-3.0 |

## Installation des soundfonts

Les soundfonts ne sont **pas inclus** dans l’archive de TakeOne. Pour installer
les six soundfonts libres Saint James Orchestra et leur licence :

```bash
./soundfonts/fetch_soundfonts.sh
```

Le script télécharge les fichiers depuis le dépôt officiel `open-soundfonts`
et les place dans le dossier `soundfonts/`.

## SalamanderC5.sf2

Le piano SalamanderC5 est sous **licence non commerciale** du fabricant
(hed-sounds) : il n’est pas redistribué avec TakeOne. Pour l’utiliser :

1. Télécharge SalamanderC5-Lite depuis la [page officielle](https://sites.google.com/view/hed-sounds/salamander-c5-light).
2. Place le fichier `SalamanderC5.sf2` dans le dossier `soundfonts/`.
3. Consulte les conditions de licence avant toute redistribution ou utilisation commerciale.

Sur une installation existante, le fichier peut aussi se trouver dans
`~/Musique/piano` : le catalogue sait le retrouver à cet emplacement si le
fichier est absent du dossier `soundfonts/`.

La compensation adoucie des graves de SalamanderC5 est définie dans
`salamander-bass-router.cfg`. Elle utilise le routeur MIDI de FluidSynth pour
renforcer légèrement les vélocités des notes graves (maximum ×1.2), sans
modifier les fichiers MIDI enregistrés.

## FluidSynth

FluidSynth est extrait localement dans `.deps/fluidsynth` par `run.sh`, sans
installation système. Sa licence LGPL est fournie avec les fichiers du paquet
dans `.deps/fluidsynth/usr/share/licenses`.
