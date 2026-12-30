#!/usr/bin/env bash
# Motore (llama.cpp, licenza MIT) e modello aperto (Qwen3.5-4B, Apache 2.0) per la redazione automatica locale.
# Tutto resta in .runtime/modello: circa 4 GB. Nessun account, nessun costo, nessun testo inviato fuori.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=.runtime/modello
sha=217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14
url=https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf
mkdir -p "$dest"
[[ -x .runtime/bin/micromamba ]] || { echo "Avvia prima scripts/local.sh start: prepara micromamba."; exit 1; }
if [[ ! -x "$dest/env/bin/llama-server" ]]; then
  MAMBA_ROOT_PREFIX=.runtime/mamba .runtime/bin/micromamba create -y -q -p "$dest/env" -c conda-forge "llama.cpp=13731=cpu*"
fi
if [[ ! -f "$dest/modello.gguf" ]]; then
  curl -L --fail --retry 3 -C - -o "$dest/modello.parziale" "$url"
  echo "$sha  $dest/modello.parziale" | sha256sum -c - || { echo "Impronta del modello errata: file non usato."; exit 1; }
  mv "$dest/modello.parziale" "$dest/modello.gguf"
fi
# Correttore ortografico (Hunspell) e dizionario italiano di LibreItalia (GPL 3), usati come programmi separati.
if [[ ! -x "$dest/env/bin/hunspell" ]]; then
  MAMBA_ROOT_PREFIX=.runtime/mamba .runtime/bin/micromamba install -y -q -p "$dest/env" -c conda-forge hunspell
fi
mkdir -p "$dest/dizionario"
for file in it_IT.dic:bae1e3501dcd2a923669592493b3fde6c02aae7c7aab83bf5e5b49077e73dd64 \
            it_IT.aff:951afaa19272f13555b8823e8bcf9ccf78f8fe1a07835bdfb912ab3e4d537c2b; do
  name=${file%%:*}
  [[ -f "$dest/dizionario/$name" ]] && continue
  curl -sL --fail --retry 3 -o "$dest/dizionario/$name.parziale" \
    "https://raw.githubusercontent.com/LibreOffice/dictionaries/master/it_IT/$name"
  echo "${file#*:}  $dest/dizionario/$name.parziale" | sha256sum -c - || { echo "Impronta del dizionario errata."; exit 1; }
  mv "$dest/dizionario/$name.parziale" "$dest/dizionario/$name"
done
echo "Modello locale pronto."
