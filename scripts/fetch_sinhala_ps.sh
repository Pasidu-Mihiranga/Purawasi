#!/usr/bin/env bash
# Fetch the Sinhala PocketSphinx model (udayaw/sinhala-speech-recognition) into
# models/sinhala-ps/. Once present, Sinhala STT uses PocketSphinx (Whisper stays
# the fallback). Requires: ffmpeg on PATH and the pocketsphinx Python package
# (uv pip install pocketsphinx).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${SINHALA_PS_MODEL_DIR:-$ROOT/models/sinhala-ps}"
BASE="https://raw.githubusercontent.com/udayaw/sinhala-speech-recognition/master/models/sin-sl-v2"

mkdir -p "$DEST/sinhala.ci_cont"
files=(
  sinhala.ci_cont/feat.params sinhala.ci_cont/mdef sinhala.ci_cont/means
  sinhala.ci_cont/mixture_weights sinhala.ci_cont/noisedict
  sinhala.ci_cont/transition_matrices sinhala.ci_cont/variances
  sinhala.dic sinhala.lm
)
for f in "${files[@]}"; do
  echo "  fetching $f"
  curl -fsSL "$BASE/$f" -o "$DEST/$f"
done
echo "Sinhala PocketSphinx model ready at $DEST"
echo "Install the runtime:  uv pip install pocketsphinx   (and ensure ffmpeg is installed)"
