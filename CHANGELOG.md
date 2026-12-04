# Changelog

## [1.0.0] - 2026-12-03

### ✨ Novedades
- **musicHunter 1.0**: salimos de beta
- **Barra de progreso al actualizar**, con el porcentaje descargado y el paso en curso
- **Carpeta de descarga más clara**: botón Elegir y aviso de que todo su contenido se comparte automáticamente en Soulseek mientras compartir esté activado
- Ya no se pueden compartir carpetas personales completas (tu usuario, Escritorio, Documentos, Descargas)

---
## [0.9.5] - 2026-12-03

### 🔧 Mejoras
- FFmpeg compilado por el propio proyecto (versión LGPL, solo con lo necesario): el instalador pesa menos y el código fuente se adjunta a cada versión

---
## [0.9.4] - 2026-12-02

### ✨ Novedades
- **Actualización a pantalla completa**: cuando hay versión nueva, una ventana cubre la app con el resumen de mejoras y el botón Actualizar. Solo se puede saltar si la instalación no es posible o falla
- El resumen incluye las novedades de todas las versiones posteriores a la instalada

---
## [0.9.3] - 2026-12-02

### 🔧 Mejoras
- Licencias de los programas incluidos: FFmpeg (GPL-3.0) y slskd (AGPL-3.0), con enlaces a su código fuente, en la carpeta `licencias/`, dentro de la app y del .dmg, y enlazadas desde Ajustes y la web

---
## [0.9.2] - 2026-12-02

### 🔧 Mejoras
- Los enlaces "Ver guía de configuración" apuntan a la guía publicada en GitHub Pages (`https://gponga.github.io/musichunter/guia.html`), que sale del mismo repo

---
## [0.9.1] - 2026-12-02

### ✨ Novedades
- **Compartir en Soulseek es opcional**: nuevo interruptor en Ajustes para desactivarlo. Viene activado por defecto, como en versiones anteriores. Sin compartir, es posible que no puedas intercambiar archivos con algunos usuarios
- Ajustes muestra qué carpetas se están compartiendo y cuántos archivos tiene cada una
- Aviso en Ajustes, guía y web: una cuenta de Soulseek solo admite una conexión a la vez

---
## [0.9.0] - 2026-12-02

### ✨ Novedades
- **Descarga por enlace directo**: en la pestaña Descargar, además de pegar un tracklist, se puede pegar un enlace (YouTube, SoundCloud, Mixcloud, Bandcamp…) y baja ese audio en el formato elegido, dentro de la carpeta `[Directas]`
- **Actualizador**: al abrir, la app consulta la última release de GitHub. Si hay versión nueva muestra un aviso con botón; descarga el .dmg, verifica el checksum, reemplaza la app y la reabre
- `release.sh` construye el .dmg y publica la release

---
## [0.8.1] - 2026-10-04

### 🔧 Mejoras
- Los enlaces "Ver guía de configuración" de Ajustes apuntan a `https://arcandj.com/musichunter/guia.html` (#3 Soulseek, #5 ACRCloud). Hay que publicar `static/guia.html` en esa ruta

---
## [0.8.0] - 2026-10-04

### 🔧 Mejoras
- **Reparto 70/30**: la columna izquierda (enlace + tracklist) ocupa el 70% del ancho y la derecha (estado, actividad, sesión) el 30% (`minmax(0,7fr) minmax(340px,3fr)` en `.app`). Vinilo, brazo y titular escalan con la ventana (`clamp`) para no pisarse en la columna estrecha
- **Guía solo fuera de la app**: se quita el botón grande de Ajustes y el enlace del aviso inicial; en su lugar, un enlace pequeño "Ver guía de configuración →" bajo la sección Soulseek (paso 3) y bajo ACRCloud (paso 5). La guía completa va en el DMG

---
## [0.7.0] - 2026-10-04

### ✨ Novedades
- **Tour de bienvenida** — la primera vez que se abre la app, un recorrido de 10 pasos ilumina cada zona (modos, enlace, YouTube, botón, estado, actividad, carpeta, tracklist, ajustes) y explica para qué sirve. Se repite con el nuevo botón **?** junto al engranaje. Se recuerda en `config.json` (`tour_seen`) porque el puerto cambia en cada arranque y `localStorage` no persistiría
- **Spotify acepta canciones sueltas** además de playlists y álbumes (el backend ya lo soportaba; textos, placeholder y botón de la UI actualizados)
- **Guía de instalación paso a paso** (`static/guia.html` rediseñada): 6 pasos, uno por pantalla, con barra de progreso y flechas. Incluida en el DMG como `Importante - Guía de Instalación.html` para poder leerla antes de abrir la app; desde la app se abre en el paso 3

---
## [0.6.0] - 2026-10-04

### ✨ Novedades
- **Guía de configuración** (`static/guia.html`): abrir la app la primera vez (Gatekeeper), cuenta de Soulseek, carpeta de descargas, claves de ACRCloud, modos de uso y problemas comunes. Enlazada desde Ajustes y desde el aviso "Configura el entorno"; se abre en el navegador para no interrumpir un análisis en curso

---
## [0.5.0] - 2026-10-04

### ✨ Novedades
- **Claves de ACRCloud en Ajustes** — nueva sección "Reconocimiento (ACRCloud)" con access key, access secret (enmascarado, igual que la contraseña de Soulseek) y host. Cada usuario usa sus propias claves; sin claves se usa Shazam. Nuevo campo `acrcloud_host` en `AppConfig`, pasado como `TRACKLISTIFY_ACRCLOUD_HOST`

### 🏁 Punto de retomada
> La app ya se puede compartir: cada persona mete su cuenta de Soulseek y sus claves de ACRCloud en Ajustes. Pendiente: probar en un Mac limpio y medir un análisis de 1 h con ACRCloud.

---
## [0.4.3] - 2026-10-03

### 🐛 Correcciones
- ACRCloud fallaba en la app instalada: `providers/factory.py` de tracklistify crea `ACRCloudProvider()` sin claves (en `.venv` estaba parcheado a mano, en el bundle no). `app/tracklistify_run.py` ahora también parchea `__init__` para leer las claves de `TRACKLISTIFY_ACRCLOUD_*`

---
## [0.4.2] - 2026-10-03

### 🐛 Correcciones
- **Vuelve ACRCloud en vez de Shazam**: las claves vivían en `.env` del proyecto y la app instalada no las veía, así que identificaba con Shazam (lento: 1 consulta cada ~2 s). Ahora se guardan en `config.json` (`acrcloud_access_key` / `acrcloud_access_secret`) y `_run_tracklistify` las pasa a tracklistify
- **Fix del proveedor ACRCloud de tracklistify 0.7.0** (fallaba siempre: le pasaba el objeto segmento en vez de los bytes de audio). Nuevo `app/tracklistify_run.py` lo parchea y lanza el CLI
- Restaurados los ajustes para electrónica de la versión Docker: segmentos de 120 s, confianza mínima 0.75, dedup 100 s

### 🏁 Punto de retomada
> Probar un análisis de una sesión larga con ACRCloud y medir tiempos. Quien instale el DMG sin claves de ACRCloud usa Shazam (más lento); falta UI para meter claves propias si se quiere.

---
## [0.4.1] - 2026-10-03

### 🐛 Correcciones
- Título "Tracklist" invisible (negro sobre fondo oscuro): `.tl-title` no tenía color propio; ahora usa `var(--text)` en `static/index.html`

### 🏁 Punto de retomada
> Igual que 0.4.0: pendiente probar una descarga completa desde la app instalada y validar el modo Spotify end-to-end.

---
## [0.4.0] - 2026-10-03

### ✨ Novedades
- **App de Mac autocontenida** — `desktop.py` (servidor en `127.0.0.1` con puerto libre + ventana nativa pywebview) y `build_mac.sh`, que genera `dist/musicHunter.app` y `dist/musicHunter-<versión>.dmg` con Python 3.13 embebido, dependencias idénticas a `.venv`, slskd y ffmpeg/ffprobe estáticos. Solo Apple Silicon, firma ad-hoc
- Datos de usuario de la app en `~/Library/Application Support/musicHunter/` (config, `.tracklistify/`, log)
- **Aviso de fiabilidad** bajo el tracklist (`.tl-disclaimer` en `static/index.html`): la identificación automática puede confundir temas parecidos
- La versión de la UI sale del archivo `VERSION` (placeholder `__VERSION__` sustituido en `app/main.py`), ya no `v1.1` fijo

### 🔒 Seguridad
- **slskd protegido** (`app/slskd_manager.py`): sin `--no-auth`; API key aleatoria por arranque (`API_KEY`) válida solo desde localhost vía `slskd.yml`, login web aleatorio (anula `slskd/slskd`). Antes cualquier equipo de la Wi-Fi o cualquier web podía controlar la cuenta de Soulseek. `SlskdClient` y `/api/status` envían `X-API-Key`
- **Botón "Abrir carpeta"**: `GET /api/open-folder?path=` (abría cualquier ruta/app/URL, explotable desde cualquier web) sustituido por `POST /api/jobs/{job_id}/open-folder`: la carpeta la decide el servidor, debe estar dentro de la carpeta de descargas y se abre siempre con Finder
- `run.py` (modo desarrollo) escucha en `127.0.0.1` en vez de `0.0.0.0`

### 🐛 Correcciones
- slskd se apaga al cerrar la app (Cmd+Q) y un slskd huérfano se limpia al arrancar (`kill_now`, `pkill` en `start()`)
- `_move_downloaded_file` va a la ruta exacta de slskd en vez de buscar el nombre por todo el disco (podía mover archivos de otras sesiones)
- Nombre de sesión manual saneado (`sanitize`) — evitaba escribir fuera de la carpeta de descargas
- Cambiar la carpeta de descargas reinicia slskd
- Usuarios de Soulseek con espacios/símbolos codificados en la URL (`quote`)
- Variable de puerto corregida: `SLSKD_HTTP_PORT` (`SLSKD_HTTP_LISTEN_PORT` no existía)
- Aviso nativo si el servidor no arranca (antes ventana en blanco); jobs terminados se limpian a los 5 min
- Botón "Abrir carpeta" apuntaba a un helper en `:8001` que ya no existía

### 🗑️ Eliminado
- `Dockerfile`, `docker-compose.yml`, `Abrir Tracklistify.command`, lanzador `musicHunter.app` antiguo (icono movido a `assets/AppIcon.icns`)
- Campo `slskd_api_key` de la config y `SLSKD_API_KEY` de `.env.example` (no hacía nada con `--no-auth`)
- Contenedor e imagen Docker `slskd` antiguos (ocupaban el puerto 5030)

### 📋 Estado del proyecto
musicHunter se distribuye como `.app` de Mac sin dependencias (Python, Docker ni Homebrew). Revisión de código y auditoría de seguridad (39 agentes) completadas y sus hallazgos corregidos; verificado con la cuenta real de Soulseek (búsqueda OK, acceso desde la Wi-Fi bloqueado). Instalada en `/Applications`.

### 🏁 Punto de retomada
> **Build:** `./build_mac.sh` (necesita red; sube versión en `VERSION`). **Entrada app:** `desktop.py`; **dev:** `run.py`. **Archivos clave:** `app/slskd_manager.py` (arranque/auth slskd), `app/pipeline.py`, `app/main.py`, `static/index.html`. **Pendiente:** probar una descarga completa de una sesión desde la app instalada; validar modo Spotify end-to-end; quien reciba el DMG debe hacer `xattr -cr /Applications/musicHunter.app` o "Abrir igualmente" (sin Developer ID).

---
## [0.3.0] - 2026-08-21

### ✨ Novedades
- **Modo Spotify** — nuevo modo en `app/pipeline.py` / `app/main.py` / `static/index.html`: lee metadata de playlists/álbumes de Spotify vía `spotdl save` (sin descargar audio de ahí) y descarga cada track por Soulseek como los demás modos. Nueva dependencia `spotdl>=4.2.0` en `requirements.txt`
- **Checkbox "usar YouTube en vez de Soulseek"** (`use_youtube` en `JobRequest`) — sustituto completo por trabajo, no fallback: si está marcado, se salta Soulseek entero y descarga de YouTube vía yt-dlp con `--audio-quality 0` (bitrate real, sin fingir 320kbps)
- Formato de nombre de carpeta específico para modo Spotify: `[Spotify]NombreLista-usuario` (con "Spotify" como fallback fijo, porque spotdl no expone el dueño real de la playlist)

### 🐛 Correcciones críticas
- **Fix descargas en carpeta equivocada** — `_move_downloaded_file` en `app/pipeline.py` usaba una carpeta `downloads/` fija del repo en vez de la carpeta de sesión real configurada por el usuario. Ahora recibe `downloads_dir` como parámetro
- **Fix errores genéricos de spotdl** — `_run_spotdl` ahora propaga la razón real del fallo en vez de un mensaje genérico
- **Fix ffmpeg no encontrado en spotdl** — `_run_spotdl` pasa `--ffmpeg <ruta>` explícito (via `_find_bin("ffmpeg")`) porque el subprocess no heredaba bien el `PATH` del sistema

### 🧹 Limpieza
- Eliminada la reliquia `downloads/` del repo (carpeta fija de un bug antiguo): 143 mp3 sueltos rescatados a `~/Soulseek Downloads/Tracklistify/REVISAR IMPORTANTE/`, carpeta borrada del repo
- Limpiados `__pycache__/` y `.DS_Store` sueltos

### 📋 Estado del proyecto
Pipeline con tres fuentes de entrada (YouTube/SoundCloud, texto libre, Spotify) y dos rutas de descarga (Soulseek o YouTube directo). Bug de carpeta de descarga incorrecta resuelto — las descargas van a la carpeta de sesión real. `.tracklistify/output/` conserva 6 tracklists JSON de sesiones pasadas.

### 🏁 Punto de retomada
> **Stack:** FastAPI + uvicorn (Python 3.13, `0.0.0.0:8000`) + slskd (proceso local, sin Docker) + tracklistify + spotdl + yt-dlp + ffmpeg. **Archivos clave:** `app/pipeline.py` (orquestación, modos análisis/tracklist/Spotify, descarga Soulseek/YouTube), `app/main.py` (endpoints, `JobRequest`), `static/index.html` (UI). **Próximos pasos:** validar modo Spotify con una playlist real end-to-end, revisar si conviene mover los JSON de `.tracklistify/output/` a un lugar persistente fuera del working dir.

---

## [0.2.0] - 2026-08-14

### ✨ Novedades
- **Mac .app launcher** (`musicHunter.app`) — abre la app con doble clic desde Finder o Applications, arranca Docker automáticamente si no está corriendo
- **Rediseño UI completo** con identidad de marca musicHunter: tres paneles, vinilo CSS animado, tipografía Bebas Neue + Manrope, acento verde
- **Assets estáticos** (`static/assets/`) — logo mark y recursos de marca

### 🐛 Correcciones críticas
- **Fix ERR_EMPTY_RESPONSE tras reinicio de Docker** — uvicorn estaba enlazado a `127.0.0.1` (solo loopback), inaccesible desde el host. Corregido a `0.0.0.0` en `run.py`
- **Fix fingerprinting roto** — `TRACKLISTIFY_MIN_CONFIDENCE` usaba escala 0-100 en lugar de 0.0-1.0. El valor `75` hacía crashear tracklistify en el arranque, devolviendo siempre "Unknown - Unknown Session". Corregido a `0.75` en `docker-compose.yml` y `0.60` como fallback en `pipeline.py`
- **Fix archivos atrapados en el contenedor** — `download_path` personalizado fuera de `./downloads` no estaba montado. Añadido bind mount de `/Users/gabiponga/Soulseek Downloads` en `docker-compose.yml`

### 🔧 Mejoras
- Fingerprinting ajustado para electrónica: segmentos de 120s (`TRACKLISTIFY_SEGMENT_LENGTH=120`), ventana de deduplicación de 100s (`TRACKLISTIFY_TIME_THRESHOLD=100`)
- Renombrado proyecto de Tracklistify → musicHunter en todo el codebase (contenedor, título FastAPI, paths de config)
- `session_log.txt` escrito automáticamente en cada carpeta de sesión al completar
- Ruta de descarga por defecto: `~/Music/musicHunter`
- Límite de búsquedas paralelas en Soulseek reducido a `Semaphore(2)` para evitar rate-limiting 429

### 📋 Estado del proyecto
Pipeline completo verificado end-to-end. El fix de `MIN_CONFIDENCE` resolvió el bug principal que impedía el fingerprinting en URLs de YouTube. El Mac .app launcher está en `/Applications/musicHunter.app` y en `~/Playground/musicHunter/musicHunter.app`. Pendiente: instalador multi-plataforma (Mac .dmg + Windows .exe) y opción VPS para uso compartido con compañeros.

### 🏁 Punto de retomada
> **Stack:** FastAPI + uvicorn (Python 3.13, `0.0.0.0:8000`) + slskd (Docker) + tracklistify + yt-dlp + ffmpeg. **Archivos clave:** `app/pipeline.py` (orquestación + env vars fingerprinting), `app/slskd.py` (búsqueda/descarga Soulseek), `docker-compose.yml` (bind mounts + env vars). **Próximos pasos:** (1) instalador Mac .dmg / Windows .exe sin Docker, (2) VPS para uso compartido.

---

## [0.1.0] - 2026-06-19

### ✨ Novedades
- App web local dark-themed en `localhost:8000` con tres modos: Análisis Completo, Solo Tracklist y Descargar Tracklist
- Fingerprinting de audio via `tracklistify` (shazamio) con progreso en tiempo real por SSE
- Descarga de tracks desde Soulseek via `slskd` REST API con búsqueda en cascada (de query más específica a más general)
- Priorización de versiones Extended/Club sobre radio edits usando keywords + duración estimada
- Carpeta de sesión creada automáticamente (`[YT] Uploader - Título`) con `tracklist.txt` incluido
- Limpieza automática de URLs de YouTube (elimina `list=`, `start_radio=`, `si=`, etc.)
- Modo "Descargar Tracklist": pega texto libre con el tracklist y descarga directo a Soulseek
- Botón "■ Detener" que cancela el proceso inmediatamente
- Configuración persistente: ruta de descarga, formato (mp3/flac/wav), calidad, credenciales Soulseek
- Selector de carpeta nativo macOS (osascript)
- Docker Compose completo: slskd + app en un único `docker compose up`
- Script `Abrir Tracklistify.command` para arranque con doble clic desde Finder

### 🔧 Técnico
- Polling de búsqueda Soulseek hasta estado `Completed` (fix: sleep fijo de 12s era insuficiente — las búsquedas tardan 36-40s en pasar de Queued a Completed)
- Lectura de stdout en chunks de 512 bytes para capturar progress `\r` de yt-dlp
- Timeout de 45 min en tracklistify con kill del subprocess en cancelación
- Binarios detectados via `shutil.which()` para funcionar tanto en local (`.venv/`) como en Docker (PATH del sistema)
- Variables de entorno `SLSKD_URL`, `SLSKD_API_KEY`, `DOWNLOAD_PATH` para configuración en Docker

### 📋 Estado del proyecto
La app funciona end-to-end en local: descarga audio de YouTube/SoundCloud, extrae el tracklist por fingerprinting y descarga cada track de Soulseek priorizando versiones extended. El empaquetado Docker está listo para distribución.

### 🏁 Punto de retomada
> **Stack:** FastAPI + uvicorn (Python 3.13) + slskd (Docker) + tracklistify + yt-dlp + ffmpeg. **Archivos clave:** `app/pipeline.py` (orquestación), `app/slskd.py` (búsqueda/descarga Soulseek), `static/index.html` (UI completa). **Próximos pasos posibles:** probar el pipeline completo end-to-end con una sesión real, ajustar tiempos de búsqueda según resultados, añadir historial de sesiones descargadas.
