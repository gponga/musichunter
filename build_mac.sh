#!/bin/bash
# Construye dist/musicHunter.app (autocontenida, Apple Silicon) y dist/musicHunter-<versión>.dmg.
# Mete dentro: Python embebido + dependencias (idénticas a .venv), slskd, ffmpeg/ffprobe estáticos.
# Uso: ./build_mac.sh
set -euo pipefail
cd "$(dirname "$0")"

VERSION="$(cat VERSION)"
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20260929/cpython-3.13.15%2B20260929-aarch64-apple-darwin-install_only_stripped.tar.gz"
FFMPEG_URL="https://ffmpeg.martin-riedl.de/download/macos/arm64/1789931890_9.0.2"

CACHE="build/cache"
APP="dist/musicHunter.app"
RES="$APP/Contents/Resources"
mkdir -p "$CACHE"
rm -rf "$APP" dist/*.dmg

fetch() { [ -f "$CACHE/$2" ] || curl -fL --retry 3 -o "$CACHE/$2" "$1"; }
fetch "$PY_URL" python.tar.gz
fetch "$FFMPEG_URL/ffmpeg.zip" ffmpeg.zip
fetch "$FFMPEG_URL/ffprobe.zip" ffprobe.zip

echo "▶ Estructura del bundle"
mkdir -p "$APP/Contents/MacOS" "$RES/bin"
cp -R app static desktop.py VERSION "$RES/"
cp -R bin/slskd bin/wwwroot "$RES/bin/"
unzip -oq "$CACHE/ffmpeg.zip" -d "$RES/bin"
unzip -oq "$CACHE/ffprobe.zip" -d "$RES/bin"
cp assets/AppIcon.icns "$RES/"
cp -R licencias "$RES/"
find "$RES" -name "__pycache__" -prune -exec rm -rf {} + -o -name ".DS_Store" -delete

echo "▶ Python embebido + dependencias (mismas versiones que .venv)"
tar -xzf "$CACHE/python.tar.gz" -C "$RES"   # → $RES/python
PY="$RES/python/bin/python3"
# pip del Python embebido: el de .venv deja de funcionar cuando Homebrew actualiza expat
"$PY" -m pip freeze --path .venv/lib/python3.13/site-packages > build/requirements.lock
[ -s build/requirements.lock ] || { echo "requirements.lock vacío"; exit 1; }
# tracklistify: su repo de GitHub ya no existe, así que se copia el paquete instalado en .venv
grep -v '^tracklistify' build/requirements.lock > build/requirements.pip
"$PY" -m pip install --no-cache-dir --no-deps -q -r build/requirements.pip
SITE="lib/python3.13/site-packages"
cp -R .venv/$SITE/tracklistify .venv/$SITE/tracklistify-*.dist-info "$RES/python/$SITE/"
rm -rf "$RES/python/$SITE/tracklistify/.claude"
"$PY" -m compileall -q "$RES" >/dev/null || true

# El ejecutable de python vive en Contents/MacOS para que macOS lo trate como la app
# (nombre e icono en el Dock y la barra de menú, no "Python").
cp "$RES/python/bin/python3.13" "$APP/Contents/MacOS/python3"

cat > "$APP/Contents/MacOS/musicHunter" <<'EOF'
#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
RES="$DIR/../Resources"
DATA="$HOME/Library/Application Support/musicHunter"
mkdir -p "$DATA"
export MUSICHUNTER_DATA_DIR="$DATA"          # config.json
export TRACKLISTIFY_PROJECT_ROOT="$DATA"      # .tracklistify/{output,cache,temp,log}
export DOTNET_BUNDLE_EXTRACT_BASE_DIR="$DATA/.dotnet"  # extracción de slskd
export PYTHONHOME="$RES/python"
export PYTHONDONTWRITEBYTECODE=1              # no tocar el bundle firmado
export PATH="$RES/bin:$PATH"                  # ffmpeg/ffprobe para yt-dlp y tracklistify
cd "$RES"
exec "$DIR/python3" desktop.py >> "$DATA/musicHunter.log" 2>&1
EOF
chmod +x "$APP/Contents/MacOS/musicHunter"

cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key><string>musicHunter</string>
    <key>CFBundleIdentifier</key><string>com.musichunter.app</string>
    <key>CFBundleName</key><string>musicHunter</string>
    <key>CFBundleDisplayName</key><string>musicHunter</string>
    <key>CFBundleVersion</key><string>$VERSION</string>
    <key>CFBundleShortVersionString</key><string>$VERSION</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>LSMinimumSystemVersion</key><string>12.0</string>
    <key>LSArchitecturePriority</key><array><string>arm64</string></array>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
EOF

echo "▶ Firma ad-hoc"
# ponytail: firma ad-hoc (sin Apple Developer ID). Con Developer ID: --sign "Developer ID Application: …" --options runtime + notarytool.
find "$RES" -type f \( -perm +111 -o -name "*.so" -o -name "*.dylib" \) | while read -r f; do
    if file -b "$f" | grep -q Mach-O; then codesign --force --sign - "$f"; fi
done
codesign --force --sign - "$APP/Contents/MacOS/python3"
codesign --force --sign - "$APP"
codesign --verify --strict "$APP"

echo "▶ DMG"
STAGE="build/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp static/guia.html "$STAGE/Importante - Guía de Instalación.html"
cp -R licencias "$STAGE/Licencias"
hdiutil create -quiet -volname "musicHunter" -srcfolder "$STAGE" -format UDZO "dist/musicHunter-$VERSION.dmg"

du -sh "$APP" "dist/musicHunter-$VERSION.dmg"
echo "✅ Listo: dist/musicHunter-$VERSION.dmg"
