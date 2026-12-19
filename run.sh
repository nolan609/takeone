#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# Charge PortAudio localement si le système ne le fournit pas.
if [[ -d .deps/root/usr/lib64 ]]; then
    export LD_LIBRARY_PATH="$PWD/.deps/root/usr/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export LIBRARY_PATH="$PWD/.deps/root/usr/lib64${LIBRARY_PATH:+:$LIBRARY_PATH}"
fi

# FluidSynth est extrait localement, sans installation système.
if [[ -d .deps/fluidsynth/usr/lib64 ]]; then
    export LD_LIBRARY_PATH="$PWD/.deps/fluidsynth/usr/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export PATH="$PWD/.deps/fluidsynth/usr/bin:$PATH"
fi

if [[ ! -x .venv/bin/python ]]; then
    echo "Environnement Python absent. Exécute : python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
    exit 1
fi

if [[ "${1:-}" == "--tests" ]]; then
    exec .venv/bin/python -m unittest discover -s tests -v
fi

exec .venv/bin/python app.py "$@"
