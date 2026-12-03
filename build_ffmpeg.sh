#!/bin/bash
# Compila FFmpeg/FFprobe propios (LGPL, solo lo necesario para audio, Apple Silicon) a partir de
# las fuentes oficiales, que release.sh adjunta a cada release. Salida: build/cache/ffmpeg-bin/
set -euo pipefail
cd "$(dirname "$0")"

SRC="$PWD/build/cache/src"
OUT="$PWD/build/cache/ffmpeg-bin"
[ -x "$OUT/ffmpeg" ] && [ -x "$OUT/ffprobe" ] && [ "$OUT/ffmpeg" -nt "$0" ] && exit 0

mkdir -p "$SRC" "$OUT"
fetch() {  # url archivo sha256
    [ -f "$SRC/$2" ] || curl -fL --retry 3 --proto '=https' -o "$SRC/$2" "$1"
    echo "$3  $SRC/$2" | shasum -a 256 -c - >/dev/null || { echo "Checksum distinto: $2"; exit 1; }
}
fetch https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz ffmpeg-9.0.2.tar.xz 8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e
fetch https://downloads.sourceforge.net/project/lame/lame/3.100/lame-3.100.tar.gz lame-3.100.tar.gz ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
tar -xf "$SRC/ffmpeg-9.0.2.tar.xz" -C "$WORK"
tar -xf "$SRC/lame-3.100.tar.gz" -C "$WORK"
export MACOSX_DEPLOYMENT_TARGET=12.0
JOBS="$(sysctl -n hw.ncpu)"

echo "▶ LAME (codificador MP3)"
(cd "$WORK/lame-3.100" \
    && ./configure --prefix="$WORK/out" --build=aarch64-apple-darwin --disable-shared --enable-static \
        --disable-frontend --disable-dependency-tracking >configure.out \
    && make -j"$JOBS" >make.out 2>&1 && make install >>make.out 2>&1) || { tail -30 "$WORK"/lame-3.100/*.out; exit 1; }

echo "▶ FFmpeg"
# --disable-autodetect: nada de Homebrew dentro del binario; solo zlib, TLS de macOS y LAME
(cd "$WORK/ffmpeg-9.0.2" \
    && ./configure --prefix="$WORK/out" --disable-autodetect --disable-doc --disable-debug --disable-ffplay \
        --enable-zlib --enable-securetransport --enable-libmp3lame \
        --extra-cflags="-I$WORK/out/include" --extra-ldflags="-L$WORK/out/lib" >configure.out \
    && make -j"$JOBS" >make.out 2>&1) || { tail -30 "$WORK"/ffmpeg-9.0.2/*.out; exit 1; }

cp "$WORK/ffmpeg-9.0.2/ffmpeg" "$WORK/ffmpeg-9.0.2/ffprobe" "$OUT/"
strip -x "$OUT/ffmpeg" "$OUT/ffprobe"
cp "$WORK/ffmpeg-9.0.2/COPYING.LGPLv2.1" "$OUT/LGPL-2.1.txt"
cp "$WORK/lame-3.100/COPYING" "$OUT/LAME-LGPL-2.0.txt"
echo "✅ FFmpeg compilado en $OUT"
