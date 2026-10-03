# Roadmap — musicHunter

## Última sesión
**Fecha:** 2026-08-21
**Versión:** 0.3.0
**Resumen:** Integración de Spotify como fuente de entrada (metadata vía `spotdl save`, descarga por Soulseek), checkbox para descargar de YouTube directo en vez de Soulseek, fix del bug de descargas cayendo en `downloads/` del repo en vez de la carpeta de sesión real, fixes de manejo de errores y ffmpeg en spotdl, limpieza de la reliquia `downloads/` del repo.

## Próximos pasos
- [ ] Validar el modo Spotify end-to-end con una playlist real
- [x] Instalador Mac .dmg sin Docker (v0.4.0)
- [ ] Instalador Windows .exe
- [ ] Probar una descarga completa desde la app instalada
- [ ] VPS para uso compartido con compañeros
- [ ] Revisar si conviene mover `.tracklistify/output/` (JSONs de tracklists pasados) fuera del working dir

## Errores resueltos
| Error | Causa | Solución | Fecha |
|-------|-------|----------|-------|
| Descargas de Soulseek en carpeta equivocada | `_move_downloaded_file` usaba `downloads/` fija del repo en vez de la carpeta de sesión configurada | Recibe `downloads_dir` como parámetro | 2026-08-21 |
| spotdl fallaba sin razón clara | `_run_spotdl` devolvía mensaje genérico de error | Propaga la razón real del fallo | 2026-08-21 |
| spotdl no encontraba ffmpeg | subprocess no heredaba bien el `PATH` del sistema | `_run_spotdl` pasa `--ffmpeg <ruta>` explícito vía `_find_bin("ffmpeg")` | 2026-08-21 |
| slskd no conectaba | `SLSKD_API_KEY` no existe como env var | Ver commit `9250b04` | 2026-08-21 (sesión previa) |
| Descargas fallaban | API de slskd cambió de formato | Ver commit `4f3196b` | 2026-08-21 (sesión previa) |

## Historial de sesiones
| Sesión | Fecha | Versión | Resumen |
|--------|-------|---------|---------|
| S008 | 2026-08-21 | 0.3.0 | Integración Spotify, modo YouTube directo, fix carpeta de descargas, limpieza `downloads/` del repo |
