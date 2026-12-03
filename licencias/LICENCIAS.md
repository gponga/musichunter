# Programas de terceros incluidos en musicHunter

El instalador incluye estos programas, sin modificar su código, y musicHunter los ejecuta como procesos aparte.
Cada uno conserva su propia licencia. Se distribuyen sin ninguna garantía.

## FFmpeg y FFprobe 9.0.2

- Copyright (c) 2000-2026 the FFmpeg developers
- Licencia: GNU Lesser General Public License, versión 2.1 o posterior: [LGPL-2.1.txt](LGPL-2.1.txt)
- Incluyen LAME 3.100 (codificador MP3, https://lame.sourceforge.io), enlazado estáticamente.
  Licencia GNU Library General Public License, versión 2 o posterior: [LAME-LGPL-2.0.txt](LAME-LGPL-2.0.txt)
- Compilados por el proyecto musicHunter, sin modificar el código fuente.
- Código fuente: `ffmpeg-9.0.2.tar.xz` y `lame-3.100.tar.gz`, adjuntos a cada release desde la 0.9.5
  en https://github.com/gponga/musichunter/releases
- Compilación (para recompilarlos o enlazar otra versión de LAME):
  [build_ffmpeg.sh](https://github.com/gponga/musichunter/blob/main/build_ffmpeg.sh), con las opciones
  `--disable-autodetect --disable-doc --disable-debug --disable-ffplay --enable-zlib --enable-securetransport --enable-libmp3lame`

## slskd 0.22.4

- Cliente de Soulseek, de los autores del proyecto slskd: https://github.com/slskd/slskd
- Licencia: GNU Affero General Public License, versión 3: [AGPL-3.0.txt](AGPL-3.0.txt)
- Código fuente de esta versión (commit f63238c3):
  https://github.com/slskd/slskd/archive/refs/tags/0.22.4.tar.gz

## Bibliotecas de Python

Cada paquete incluido conserva sus metadatos y licencia en su carpeta `.dist-info`, dentro de
`musicHunter.app/Contents/Resources/python/lib/python3.13/site-packages/`.
