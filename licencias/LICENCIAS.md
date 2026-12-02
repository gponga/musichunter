# Programas de terceros incluidos en musicHunter

El instalador incluye estos programas, sin modificar, y musicHunter los ejecuta como procesos aparte.
Cada uno conserva su propia licencia. Se distribuyen sin ninguna garantía.

## FFmpeg y FFprobe 9.0.2

- Copyright (c) 2000-2026 the FFmpeg developers
- Licencia: GNU General Public License, versión 3 o posterior: [GPL-3.0.txt](GPL-3.0.txt)
- Binarios compilados por Martin Riedl: https://ffmpeg.martin-riedl.de
- Código fuente de FFmpeg: https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz
- Scripts de compilación, que obtienen las bibliotecas incluidas (x264, x265, LAME y otras):
  https://git.martin-riedl.de/ffmpeg/build-script

Configuración de compilación:

```
configuration: --prefix=/Volumes/ffmpeg_arm64/out --pkg-config-flags=--static --extra-version='https://www.martin-riedl.de' --enable-gray --enable-libxml2 --enable-version3 --enable-gpl --enable-openssl --enable-libfreetype --enable-fontconfig --enable-libharfbuzz --enable-libbluray --enable-libsnappy --enable-libsrt --enable-libvmaf --enable-libass --enable-libklvanc --enable-libzimg --enable-libzvbi --enable-libaom --enable-libdav1d --enable-libopenh264 --enable-libopenjpeg --enable-librav1e --enable-libsvtav1 --enable-libvpx --enable-libvvenc --enable-libwebp --enable-libx264 --enable-libx265 --enable-libmp3lame --enable-libopus --enable-libvorbis --enable-libtheora
```

## slskd 0.22.4

- Cliente de Soulseek, de los autores del proyecto slskd: https://github.com/slskd/slskd
- Licencia: GNU Affero General Public License, versión 3: [AGPL-3.0.txt](AGPL-3.0.txt)
- Código fuente de esta versión (commit f63238c3):
  https://github.com/slskd/slskd/archive/refs/tags/0.22.4.tar.gz

## Bibliotecas de Python

Cada paquete incluido conserva sus metadatos y licencia en su carpeta `.dist-info`, dentro de
`musicHunter.app/Contents/Resources/python/lib/python3.13/site-packages/`.
