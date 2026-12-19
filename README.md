# TakeOne

TakeOne est un enregistreur desktop pour Linux, pensé pour être simple à comprendre et à modifier.

## Fonctions incluses

- sélection d’une entrée audio (microphone ou interface instrument) ;
- enregistrement mono en 44 100, 48 000 ou 96 000 Hz ;
- arrêt et lecture de la prise audio ;
- réglage du volume de lecture ;
- export audio en WAV 16 bits, MP3, FLAC ou OGG ;
- enregistrement sans câble avec le microphone intégré du PC ;
- choix de la sortie audio et de la latence ;
- enregistrement direct des notes MIDI via un clavier USB ou une interface MIDI ;
- lecture des notes vers une sortie MIDI, import, export et quantification ;
- choix de sept soundfonts : SalamanderC5.sf2, cordes, cor d’harmonie, chœur, flûte, harpe et marimba, avec **écoute du clavier sans enregistrement** ;
- onglet **Mes audios** avec recherche, tri, favoris, renommage, écoute, suppression et **organisation en dossiers** ;
- onglet **Mes MIDIs** pour garder, rechercher, réécouter, supprimer les enregistrements MIDI et les **organiser en dossiers** ;
- onglet **Éditeur audio** avec sélection, coupe, fondus, volume, inversion, normalisation, égaliseur, compression, réverbération et noise gate ;
- onglet **Pistes** pour superposer des prises avec décalage, volume, mute, solo et export du mix ;
- bouton **Signaler un problème** en haut de la fenêtre : ouvre dans le
  navigateur la page **nouvelle issue GitHub** du dépôt (compte GitHub
  requis, issues publiques). Si rien ne s'ouvre, l'adresse de contact est
  copiée dans le presse-papier ;
- métronome réglable ;
- sauvegarde et rechargement des projets `.takeone` ;
- curseur **Luminosité** avec transition progressive entre thème clair et mode nuit.

## Installation

Python 3.11 ou plus récent est recommandé.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Pour le MIDI, les outils ALSA `arecordmidi` et `aplaymidi` sont nécessaires (`aseqsend` peut servir à faire des tests). Sous Fedora ou Ubuntu/Debian, installe généralement :

```bash
sudo dnf install alsa-utils
# ou : sudo apt install alsa-utils
```

Pour lire ou écrire les formats MP3, FLAC et OGG, installe aussi `ffmpeg` (`sudo dnf install ffmpeg` ou `sudo apt install ffmpeg`).

Pour les soundfonts, FluidSynth est extrait localement dans `.deps/fluidsynth` ; aucune installation système n’est nécessaire. Les six soundfonts libres Saint James Orchestra ne sont **pas inclus** dans l’archive : télécharge-les avec le script fourni :

```bash
./soundfonts/fetch_soundfonts.sh
```

Le piano **SalamanderC5.sf2** n’est pas distribué avec TakeOne (licence non commerciale du fabricant). Télécharge-le depuis la [page officielle hed-sounds](https://sites.google.com/view/hed-sounds/salamander-c5-light) et place le fichier `SalamanderC5.sf2` dans le dossier `soundfonts/`. Les sources et licences sont documentées dans `soundfonts/SOURCES.md`.

## Lancer l’application

```bash
./run.sh
```

Le script charge aussi la copie locale de PortAudio présente dans `.deps` si elle existe. Sur une autre machine Linux, installe plutôt la bibliothèque système : `sudo dnf install portaudio` sous Fedora, ou `sudo apt install libportaudio2` sous Ubuntu/Debian. PipeWire ou PulseAudio doit être actif et l’application doit avoir accès au microphone.

## Utiliser TakeOne

### Audio

1. Pour enregistrer **sans câble**, ouvre l’onglet **Audio** et choisis **Microphone du PC (sans câble)** en haut de la liste **Périphérique**. Cette option est sélectionnée par défaut lorsqu’un microphone intégré est détecté.
2. Pour utiliser une autre entrée, clique sur **Actualiser**, puis choisis le microphone ou l’interface audio.
3. Vérifie la fréquence d’échantillonnage, puis clique sur **Enregistrer**.
4. Parle ou fais jouer l’instrument devant le microphone du PC, puis clique sur **Arrêter**.
5. Utilise **Lecture** et le curseur **Volume** pour vérifier la prise.
6. Clique sur **Garder dans Mes audios** pour conserver la prise dans la bibliothèque.
7. Clique sur **Exporter en WAV…** si tu veux aussi créer une copie à un autre emplacement.

### Éditeur audio

Choisis une prise dans **Mes audios** ou utilise **Ouvrir un WAV…**. Clique-glisse sur la forme d’onde pour sélectionner une partie, puis utilise **Couper la sélection** ou **Garder uniquement la sélection**. Les boutons **Fondu entrée**, **Fondu sortie**, **Inverser**, **Normaliser** et le curseur **Volume** modifient la sélection, ou toute la prise si aucune sélection n’est active. **Enregistrer une copie WAV…** crée une nouvelle version sans écraser l’original.

### Mes audios

L’onglet **Mes audios** affiche les prises gardées avec leur durée et leur date. Sélectionne une prise pour l’**écouter** ou la **supprimer**. Les fichiers sont conservés dans le dossier `library/` du projet, même après avoir fermé l’application. Utilise **Garder dans Mes audios** dans l’onglet Audio pour ajouter la prise courante.

### MIDI

1. Connecte ton clavier électronique en USB ou via une interface/câble MIDI.
2. Ouvre l’onglet **MIDI** et clique sur **Actualiser**.
3. Choisis ton clavier dans **Clavier / entrée**, puis choisis le **Son de l’instrument** : SalamanderC5.sf2 ou l’un des six autres soundfonts. Avec un soundfont, la lecture utilise la sortie audio par défaut ; avec **Sortie MIDI ALSA classique**, choisis aussi une sortie MIDI.
4. Utilise **Écoute du clavier** pour jouer sur ton clavier ou un autre instrument avec le son choisi, **sans enregistrer**.
5. Clique sur **Enregistrer MIDI** pour capturer une prise, puis sur **Garder dans Mes MIDIs** pour la conserver dans la bibliothèque.
6. Utilise **Lecture MIDI** pour vérifier la prise et **Exporter en MIDI…** pour sauvegarder le fichier `.mid`.

Dans **Mes MIDIs**, utilise la recherche pour retrouver une prise, puis **Réécouter** pour la lire avec le soundfont actuellement choisi. Les fichiers sont conservés dans `midi_library/`.

Pour **SalamanderC5**, une compensation progressive des notes graves est appliquée automatiquement à l’écoute et à la lecture via le routeur MIDI de FluidSynth. Les vélocités des fichiers MIDI sauvegardés ne sont pas modifiées.

Si aucun clavier n’apparaît, la commande `aconnect -i -a` permet de vérifier les ports MIDI visibles par Linux. Lorsque plusieurs entrées sont disponibles, TakeOne privilégie le clavier réel plutôt que le port virtuel **Midi Through**, afin que l’écoute FluidSynth et l’enregistrement capturent les mêmes notes.

## Intégration au menu applications (optionnel)

Pour lancer TakeOne depuis le menu de ton environnement de bureau, crée un
fichier `~/.local/share/applications/takeone.desktop` en adaptant les chemins
à ton installation :

```ini
[Desktop Entry]
Type=Application
Name=TakeOne
Comment=Enregistreur audio et MIDI
Exec=/chemin/vers/takeone/run.sh
Path=/chemin/vers/takeone
Icon=/chemin/vers/takeone/assets/takeone-logo-rounded.png
Terminal=false
Categories=AudioVideo;Audio;Music;
```

## Tests

```bash
./run.sh --tests
```

Les tests simulent les entrées audio et MIDI et vérifient aussi les bibliothèques persistantes audio et MIDI (ajout, recherche, rechargement et suppression) sans matériel. Les captures et lectures réelles dépendent des périphériques connectées.

## Licences

- **Code de TakeOne** : licence **MIT**, voir le fichier `LICENSE`.
- **Soundfonts Saint James Orchestra** (cordes, cor d’harmonie, chœur, flûte, harpe, marimba) : **GPL-3.0**, projet `open-soundfonts/Saint_James_Orchestra_soundfonts`. Téléchargés via `soundfonts/fetch_soundfonts.sh`, la licence est fournie avec les fichiers.
- **SalamanderC5.sf2** : licence **non commerciale** du fabricant (hed-sounds). Non inclus dans TakeOne ; à télécharger depuis la source officielle et à utiliser selon les conditions de cette licence.
- **FluidSynth** : licence **LGPL**, extrait localement dans `.deps/fluidsynth` au premier lancement de `run.sh` si nécessaire.
- **PortAudio**, **PySide6/Qt**, **NumPy**, **sounddevice**, **mido** : licences de leurs projets respectifs (MIT/LGPL/GPL selon les composants), disponibles dans les paquets Python installés.

## Technologies

- **Python** pour la logique de l’application ;
- **PySide6 / Qt** pour l’interface desktop ;
- **sounddevice / PortAudio** pour l’audio ;
- **mido** pour manipuler les fichiers MIDI ;
- **arecordmidi / aplaymidi** pour la capture et la lecture MIDI ALSA ;
- **FluidSynth** pour la lecture et l’écoute avec les soundfonts ;
- **NumPy** pour les échantillons audio ;
- module Python `wave` pour l’export WAV.

## Limites actuelles

- Le mixage des pistes est mono et les effets audio sont volontairement simples.
- Les formats MP3, FLAC et OGG nécessitent `ffmpeg`.
- Les tests automatisés simulent les périphériques ; les captures et lectures réelles dépendent du matériel connecté.
- Le volume audio réglé dans l’onglet Audio concerne la lecture ; l’export conserve le signal enregistré.
