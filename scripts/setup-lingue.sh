#!/usr/bin/env bash
# Modelli in locale. Eseguire dopo scripts/local.sh setup.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=.runtime/translation
mkdir -p "$dest"
if [[ ! -x "$dest/venv/bin/python" ]]; then
    uv venv --python .venv/bin/python "$dest/venv"
fi
uv pip install --python "$dest/venv/bin/python" ctranslate2==4.9.5 sentencepiece==0.2.3 numpy==2.5.5
packages=("$@")
if [[ $# -eq 0 ]]; then
    packages=(it_en-1_0 en_de-1_3 en_fr-1_9 en_es-1_0)
fi
for package in "${packages[@]}"; do
    [[ "$package" =~ ^[a-z]{2,3}_[a-z]{2,3}-[0-9]+_[0-9]+$ ]] || { echo "Pacchetto non valido"; exit 1; }
    if [[ -f "$dest/${package%-*}/model/model.bin" || -f "$dest/translate-$package/model/model.bin" ]]; then
        continue
    fi
    curl -fsSL --retry 2 "https://argos-net.com/v1/translate-$package.argosmodel" -o "$dest/$package.zip"
    .venv/bin/python -m zipfile -e "$dest/$package.zip" "$dest"
    rm "$dest/$package.zip"
done
.venv/bin/python manage.py catalogo
echo "Modelli pronti. Per aggiornare i testi usa $dest/venv/bin/python scripts/traduci.py"
