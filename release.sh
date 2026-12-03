#!/bin/bash
# Publica la versión de VERSION: construye el .dmg y crea la release que lee el actualizador.
# Uso: sube VERSION, añade la entrada en CHANGELOG.md, haz commit y ejecuta ./release.sh
set -euo pipefail
cd "$(dirname "$0")"

VERSION="$(cat VERSION)"
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "Hay cambios sin commit."; exit 1; }
NOTES="$(awk -v v="## [$VERSION]" 'index($0,v)==1{f=1;next} f&&/^## \[/{exit} f&&!/^---$/' CHANGELOG.md)"
[ -n "$NOTES" ] || { echo "Falta la entrada $VERSION en CHANGELOG.md"; exit 1; }

cmp -s static/guia.html docs/guia.html || { echo "docs/guia.html distinta de static/guia.html: cópiala y haz commit."; exit 1; }
./build_mac.sh
git push origin HEAD
# Las fuentes de FFmpeg y LAME acompañan al binario (obligación de la LGPL)
gh release create "v$VERSION" "dist/musicHunter-$VERSION.dmg" \
    build/cache/src/ffmpeg-9.0.2.tar.xz build/cache/src/lame-3.100.tar.gz build_ffmpeg.sh \
    --target "$(git rev-parse HEAD)" --title "musicHunter $VERSION" --notes "$NOTES"
