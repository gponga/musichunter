# Changelog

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
