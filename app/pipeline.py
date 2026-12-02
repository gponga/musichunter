import asyncio
import json
import logging
import os
import re
import shutil
import sys
from glob import escape as glob_escape
from pathlib import Path
from typing import Any, Awaitable, Callable

from .config import AppConfig
from .slskd import SlskdClient
from .utils import (
    append_not_found_to_txt,
    clean_url,
    get_provider,
    make_folder_name,
    make_track_filename,
    parse_tracklist_text,
    sanitize,
    shorten_title,
    write_tracklist_txt,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).parent.parent


def _find_bin(name: str) -> Path:
    """Find binary: env override → bundled bin/ → .venv → system PATH."""
    if env := os.environ.get(f"MUSICHUNTER_{name.upper().replace('-','_')}_BIN"):
        return Path(env)
    for candidate in [
        PROJECT_ROOT / "bin" / name,
        PROJECT_ROOT / ".venv" / "bin" / name,
    ]:
        if candidate.exists():
            return candidate
    found = shutil.which(name)
    return Path(found) if found else PROJECT_ROOT / ".venv" / "bin" / name


def _venv_python() -> Path:
    """Devuelve el Python del venv (sin depender del shebang de los scripts)."""
    for candidate in [
        PROJECT_ROOT / ".venv" / "bin" / "python3",
        PROJECT_ROOT / ".venv" / "bin" / "python",
        Path(sys.executable),  # Python actual del proceso (bundle)
    ]:
        if candidate.exists():
            return candidate
    return Path(sys.executable)


YTDLP_BIN = _find_bin("yt-dlp")
FFMPEG_BIN = _find_bin("ffmpeg")


Emit = Callable[[str, dict], Awaitable[None]]


async def run_pipeline(
    config: AppConfig,
    emit: Emit,
    mode: str = "full",
    url: str | None = None,
    tracklist_text: str | None = None,
    session_name: str | None = None,
    use_youtube: bool = False,
):
    """
    mode="full"           — URL → fingerprint → Soulseek download
    mode="tracklist_only" — URL → fingerprint → folder + txt (no download)
    mode="download_only"  — pasted tracklist text → Soulseek download
    mode="direct"         — URL (YouTube, SoundCloud…) → descarga ese audio tal cual
    mode="spotify"        — URL de canción, playlist o álbum de Spotify → metadata (spotdl) → Soulseek download
    """
    from datetime import datetime as _dt

    _log: list[str] = []
    _folder: list[Path | None] = [None]
    _real_emit = emit

    async def emit(event_type: str, data: dict):
        ts = _dt.now().strftime('%H:%M:%S')
        msg = data.get('message', '')
        if event_type in ('step', 'error') and msg:
            _log.append(f"[{ts}]  {msg}")
        if event_type == 'folder':
            _folder[0] = Path(data['folder'])
        if event_type == 'complete' and _folder[0]:
            _log.append(f"[{ts}]  Completado — {data.get('done', 0)}/{data.get('total', 0)} descargados")
            try:
                (_folder[0] / 'session_log.txt').write_text('\n'.join(_log), encoding='utf-8')
            except Exception as e:
                logger.warning(f"Could not write session_log.txt: {e}")
        await _real_emit(event_type, data)

    if url:
        url = clean_url(url)

    # ── Mode: direct (un enlace → su audio, sin identificar nada) ─────
    if mode == "direct":
        await _download_direct(url or "", config, emit)
        return

    # ── Mode: download_only (pasted tracklist) ────────────────────────
    if mode == "download_only":
        if not tracklist_text:
            await emit("error", {"message": "No se proporcionó ningún tracklist."})
            return

        tracks = parse_tracklist_text(tracklist_text)
        if not tracks:
            await emit("error", {"message": "No se pudo parsear ningún track del texto. Formato esperado: Artista - Título"})
            return

        title = session_name or "Sesión Manual"
        folder_name = make_folder_name("WEB", "", title).replace("[WEB]  - ", "[MAN] ") if not session_name else f"[MAN] {sanitize(session_name)}"
        session_folder = Path(config.download_path) / folder_name
        session_folder.mkdir(parents=True, exist_ok=True)
        write_tracklist_txt(session_folder, url or "", tracks, title)
        await emit("folder", {"folder": str(session_folder), "name": folder_name})
        await emit("tracklist", {"tracks": tracks, "mix_info": {"title": title}})
        await _download_tracks(tracks, session_folder, config, emit, use_youtube)
        return

    # ── Mode: spotify (playlist/álbum/track vía spotdl, solo metadata) ─
    if mode == "spotify":
        if not url:
            await emit("error", {"message": "Se requiere una URL."})
            return

        tracks, mix_info = await _run_spotdl(url, emit)
        if not tracks:
            return  # _run_spotdl ya emitió el error

        title = mix_info.get("title", "Unknown Playlist")
        # ponytail: spotdl no expone el dueño real de la playlist en su JSON de salida
        # (solo list_name); "uploader" queda como fallback genérico hasta que haya una fuente real.
        folder_name = f"[Spotify]{shorten_title(sanitize(title))}-{sanitize(mix_info.get('uploader', 'Spotify'))}"
        session_folder = Path(config.download_path) / folder_name
        session_folder.mkdir(parents=True, exist_ok=True)
        write_tracklist_txt(session_folder, url, tracks, title)
        await emit("folder", {"folder": str(session_folder), "name": folder_name})
        await emit("tracklist", {"tracks": tracks, "mix_info": mix_info})
        await _download_tracks(tracks, session_folder, config, emit, use_youtube)
        return

    # ── Modes: full / tracklist_only — need URL fingerprint ──────────
    if not url:
        await emit("error", {"message": "Se requiere una URL."})
        return

    await emit("step", {"step": "downloading", "message": "Descargando audio...", "progress": 0})
    tracks, mix_info = await _run_tracklistify(url, emit, config)

    provider = get_provider(url)
    uploader = mix_info.get("uploader", "Unknown")
    title = mix_info.get("title", "Unknown Session")
    folder_name = make_folder_name(provider, uploader, title)
    session_folder = Path(config.download_path) / folder_name
    session_folder.mkdir(parents=True, exist_ok=True)
    write_tracklist_txt(session_folder, url, tracks, title)
    await emit("folder", {"folder": str(session_folder), "name": folder_name})

    if not tracks:
        await emit("error", {"message": f"No se identificaron pistas en el audio. Carpeta creada en: {session_folder}"})
        return

    await emit("tracklist", {"tracks": tracks, "mix_info": mix_info})

    if mode == "tracklist_only":
        await emit("complete", {"folder": str(session_folder), "total": len(tracks), "done": 0})
        return

    # ── mode == "full": download from Soulseek ────────────────────────
    await _download_tracks(tracks, session_folder, config, emit, use_youtube)


async def _download_tracks(
    tracks: list, session_folder: Path, config: AppConfig, emit: Emit,
    use_youtube: bool = False,
):
    # ponytail: no instanciar el cliente de Soulseek si el job es 100% YouTube
    client = None if use_youtube else SlskdClient(config.slskd_url)
    results: list[bool] = [False] * len(tracks)
    # Limit to 2 concurrent track searches to avoid slskd 429 rate-limiting
    search_sem = asyncio.Semaphore(2)

    async def _process_track(i: int, track: dict):
        artist = track["artist"]
        song = track["song_name"]

        if use_youtube:
            dest_filename = make_track_filename(i + 1, artist, song, config.format)
            await emit("track_status", {"index": i, "status": "searching", "query": f"{artist} {song}"})
            ok = await _download_from_youtube(
                artist, song, session_folder, dest_filename, config, emit, i, len(tracks)
            )
            if ok:
                results[i] = True
                await emit("track_status", {
                    "index": i, "status": "done", "filename": dest_filename,
                    "moved": True, "source": "youtube",
                })
            else:
                await emit("track_status", {"index": i, "status": "not_found"})
                await emit("step", {
                    "step": "youtube",
                    "message": f"[{i+1}/{len(tracks)}] ✗ No encontrado: {artist} — {song}",
                })
            return

        queries = _build_search_queries(artist, song)
        candidates = []

        async with search_sem:
            # Max 2 queries per track: primary + one fallback.
            # More queries = more Soulseek network traffic = higher ban risk.
            for q_idx, query in enumerate(queries[:2]):
                await emit("track_status", {"index": i, "status": "searching", "query": query})
                timeout = 50.0 if q_idx == 0 else 35.0
                responses = await client.search(query, timeout=timeout)
                candidates = client.best_candidates(
                    responses, config.format, config.quality, config.quality_fallback
                )
                if candidates:
                    break

        if not candidates:
            await emit("track_status", {"index": i, "status": "not_found"})
            await emit("step", {
                "step": "soulseek",
                "message": f"[{i+1}/{len(tracks)}] ✗ No encontrado: {artist} — {song}",
            })
            return

        for username, filename, size in candidates[:3]:
            file_label = filename.replace("\\", "/").split("/")[-1]
            await emit("track_status", {
                "index": i, "status": "downloading",
                "user": username, "file": file_label,
            })

            async def on_progress(pct, speed, state, _i=i):
                await emit("track_progress", {
                    "index": _i,
                    "progress": round(pct, 1),
                    "speed_kb": round(speed / 1024),
                })

            success = await client.download_track(username, filename, size, on_progress)
            if success:
                dest_filename = make_track_filename(i + 1, artist, song, config.format)
                moved = _move_downloaded_file(filename, session_folder, dest_filename, config.download_path)
                results[i] = True
                await emit("step", {
                    "step": "soulseek",
                    "message": f"[{i+1}/{len(tracks)}] ✓ Descargado: {artist} — {song}",
                })
                await emit("track_status", {
                    "index": i, "status": "done", "filename": dest_filename, "moved": moved,
                    "source": "soulseek",
                })
                return

        await emit("track_status", {"index": i, "status": "not_found"})
        await emit("step", {
            "step": "soulseek",
            "message": f"[{i+1}/{len(tracks)}] ✗ No encontrado: {artist} — {song}",
        })

    await asyncio.gather(*[_process_track(i, track) for i, track in enumerate(tracks)])

    not_found_tracks = [
        {"artist": tracks[i]["artist"], "song_name": tracks[i]["song_name"]}
        for i, ok in enumerate(results) if not ok
    ]
    append_not_found_to_txt(session_folder, not_found_tracks)

    await emit("complete", {
        "folder": str(session_folder),
        "total": len(tracks),
        "done": sum(results),
        "not_found": not_found_tracks,
    })


def _move_downloaded_file(remote_path: str, dest_folder: Path, dest_filename: str, downloads_dir: str) -> bool:
    # slskd guarda en <downloads>/<carpeta remota>/<archivo>: ir directo a esa ruta
    # en vez de buscar el nombre por todo el disco (podía mover un archivo de otra sesión).
    parts = [p for p in remote_path.replace("\\", "/").split("/") if p]
    root = Path(downloads_dir)
    source = root.joinpath(*parts[-2:])
    if not source.is_file():
        # Fallback por si slskd cambia su esquema: buscar el nombre, pero nunca dentro
        # de carpetas de sesión ya organizadas ("[MAN] …", "[YT] …", "[Spotify]…").
        matches = [m for m in root.rglob(glob_escape(parts[-1]))
                   if not m.relative_to(root).parts[0].startswith("[")]
        if not matches:
            return False
        source = max(matches, key=lambda p: p.stat().st_mtime)

    dest = dest_folder / dest_filename
    try:
        shutil.move(str(source), str(dest))
        try:
            source.parent.rmdir()
        except OSError:
            pass
        return True
    except Exception as e:
        logger.error(f"Move failed {source} → {dest}: {e}")
        return False


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mK]")
_PARENS_RE = re.compile(r'\s*[\(\[].*?[\)\]]')
_FEAT_RE = re.compile(r'[&,]|\bfeat\.?|\bft\.?|\bvs\.?', re.I)


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _build_search_queries(artist: str, title: str) -> list[str]:
    """Return search queries from specific to broad for Soulseek."""
    clean_title = _PARENS_RE.sub('', title).strip()
    first_artist = _FEAT_RE.split(artist)[0].strip()

    seen: set[str] = set()
    queries: list[str] = []

    def add(q: str):
        q = q.strip()
        if q and q not in seen:
            seen.add(q)
            queries.append(q)

    # Most likely to match: first artist + clean title
    add(f"{first_artist} {clean_title}")
    # Title before artist (common in Soulseek filenames)
    add(f"{clean_title} {first_artist}")
    # First artist + full title (with parentheses)
    if title != clean_title:
        add(f"{first_artist} {title}")
    # Full artist + clean title
    if artist != first_artist:
        add(f"{artist} {clean_title}")
    # Fallback: full artist + full title
    add(f"{artist} {title}")

    return queries


async def _run_tracklistify(url: str, emit: Emit, config: AppConfig) -> tuple[list, dict]:
    mix_info: dict = {}
    # Llamamos al Python del venv directamente para evitar dependencia
    # del shebang hardcodeado en el script tracklistify (se rompe al renombrar carpeta)
    python = _venv_python()
    # app.tracklistify_run = tracklistify con el fix de ACRCloud (cwd=PROJECT_ROOT lo hace importable)
    cmd = [str(python), "-m", "app.tracklistify_run", url, "-f", "json", "-v"]

    env = os.environ.copy()
    # ACRCloud si hay claves en config.json: mucho mejor cobertura para electrónica/DJ
    # y más rápido que Shazam (concurrente). Sin claves, tracklistify usa Shazam.
    if config.acrcloud_access_key and config.acrcloud_access_secret:
        env["TRACKLISTIFY_ACRCLOUD_ACCESS_KEY"] = config.acrcloud_access_key
        env["TRACKLISTIFY_ACRCLOUD_ACCESS_SECRET"] = config.acrcloud_access_secret
        env["TRACKLISTIFY_ACRCLOUD_HOST"] = config.acrcloud_host
        env["TRACKLISTIFY_PRIMARY_PROVIDER"] = "acrcloud"
    # Ajustes para electrónica (los que tenía la versión Docker): segmentos de 120s,
    # confianza mínima 75% (menos falsos positivos), dedup del mismo tema en 100s.
    env.setdefault("TRACKLISTIFY_SEGMENT_LENGTH", "120")
    env.setdefault("TRACKLISTIFY_MIN_CONFIDENCE", "0.75")
    env.setdefault("TRACKLISTIFY_TIME_THRESHOLD", "100")

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=str(PROJECT_ROOT),
        env=env,
    )

    output_file = None
    buf = b""
    TIMEOUT = 45 * 60  # 45 minutes max

    try:
        async with asyncio.timeout(TIMEOUT):
            while True:
                chunk = await proc.stdout.read(512)
                if not chunk:
                    break
                buf += chunk
                # Split on \r and \n, keep last incomplete piece in buffer
                parts = re.split(rb"[\r\n]", buf)
                buf = parts[-1]
                for raw in parts[:-1]:
                    text = _strip_ansi(raw.decode("utf-8", errors="replace")).strip()
                    if not text:
                        continue

                    if "Downloading:" in text and "%" in text:
                        m = re.search(r"(\d+\.?\d*)%", text)
                        pct = float(m.group(1)) if m else 0
                        await emit("step", {"step": "downloading", "message": f"Descargando audio... {pct:.0f}%", "progress": pct})

                    elif "Post-processing audio" in text:
                        await emit("step", {"step": "processing", "message": "Procesando y convirtiendo audio...", "progress": 100})

                    elif "Post-processing done" in text:
                        await emit("step", {"step": "processing", "message": "Conversión completada", "progress": 100})

                    elif "Downloaded:" in text:
                        m = re.search(r"Downloaded: (.+?) \(\d+s\)", text)
                        if m:
                            mix_info["title"] = m.group(1).strip()
                        await emit("step", {"step": "processing", "message": "Audio descargado. Dividiendo en segmentos...", "progress": 100})

                    elif "Splitting:" in text:
                        m = re.search(r"Splitting: (\d+)/(\d+)", text)
                        if m:
                            done, total = int(m.group(1)), int(m.group(2))
                            pct = done / total * 100
                            await emit("step", {"step": "splitting", "message": f"Dividiendo audio en segmentos... {done}/{total}", "progress": pct})

                    elif "Split audio into" in text:
                        m = re.search(r"Split audio into (\d+) segments", text)
                        if m:
                            await emit("step", {"step": "splitting", "message": f"Audio dividido en {m.group(1)} segmentos. Iniciando fingerprinting...", "progress": 100})

                    elif "Identifying segment at" in text:
                        m = re.search(r"Identifying segment at (\d+)s", text)
                        if m:
                            await emit("step", {"step": "identifying", "message": f"Analizando segmento en {m.group(1)}s..."})

                    elif "Added new track to matcher:" in text:
                        m = re.search(r"Added new track to matcher: (.+?) \(Confidence", text)
                        if m:
                            await emit("step", {"step": "identifying", "message": f"Track detectado: {m.group(1)}"})

                    elif "Identified" in text and "tracks" in text:
                        m = re.search(r"Identified (\d+) tracks", text)
                        if m:
                            await emit("step", {"step": "done_identifying", "message": f"Tracklist extraído: {m.group(1)} tracks identificados"})

                    elif "Saved JSON tracklist to:" in text:
                        m = re.search(r"Saved JSON tracklist to: (.+)", text)
                        if m:
                            output_file = m.group(1).strip()

    except asyncio.TimeoutError:
        logger.error("tracklistify timed out after 45 minutes")
        proc.kill()
        await proc.wait()
        await emit("error", {"message": "Timeout: el análisis tardó demasiado (>45 min). Prueba con un set más corto."})
        return [], mix_info
    except asyncio.CancelledError:
        proc.kill()
        await proc.wait()
        raise

    await proc.wait()

    if proc.returncode != 0 or not output_file:
        return [], mix_info

    try:
        data = json.loads(Path(output_file).read_text())
        tracks = data.get("tracks", [])
        if not mix_info.get("title"):
            mix_info["title"] = data.get("mix_info", {}).get("title", "Unknown")
        mix_info = await _enrich_metadata(url, mix_info)
        return tracks, mix_info
    except Exception as e:
        logger.error(f"Failed to read tracklistify output: {e}")
        return [], mix_info


async def _enrich_metadata(url: str, mix_info: dict) -> dict:
    """Fetch uploader name and title from yt-dlp."""
    try:
        python = _venv_python()
        proc = await asyncio.create_subprocess_exec(
            str(python), "-m", "yt_dlp", "--print", "%(uploader)s|||%(title)s", "--no-download", url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await proc.communicate()
        parts = stdout.decode().strip().split("|||")
        if len(parts) == 2:
            mix_info["uploader"] = parts[0].strip()
            if not mix_info.get("title"):
                mix_info["title"] = parts[1].strip()
    except Exception as e:
        logger.warning(f"yt-dlp metadata failed: {e}")
    return mix_info


def _spotdl_error_reason(output: str) -> str:
    """Best-effort short reason from spotdl's raw output for the user-facing error."""
    low = output.lower()
    if "429" in low or "rate" in low and "limit" in low:
        return "límite de peticiones de Spotify alcanzado (credenciales compartidas de spotdl). Probá de nuevo en unos minutos."
    if "private" in low:
        return "la playlist es privada o requiere login."
    if "invalid" in low and ("token" in low or "client" in low):
        return "credenciales de Spotify inválidas o expiradas."
    if "404" in low or "not found" in low:
        return "no se encontró la playlist/álbum/track (¿URL correcta?)."
    # Fallback: last non-empty output line, trimmed.
    for line in reversed(output.strip().splitlines()):
        line = line.strip()
        if line:
            return line[:200]
    return "razón desconocida (ver logs del servidor)."


async def _run_spotdl(url: str, emit: Emit) -> tuple[list, dict]:
    """Obtiene el tracklist de una playlist/álbum/track de Spotify vía spotdl (solo metadata, no descarga audio)."""
    import tempfile

    await emit("step", {"step": "downloading", "message": "Consultando Spotify...", "progress": 0})

    python = _venv_python()
    with tempfile.NamedTemporaryFile(suffix=".spotdl", delete=False) as tmp:
        save_file = tmp.name

    cmd = [str(python), "-m", "spotdl", "save", url, "--save-file", save_file, "--ffmpeg", str(FFMPEG_BIN)]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(PROJECT_ROOT),
        )
        async with asyncio.timeout(120):
            stdout, _ = await proc.communicate()
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        await emit("error", {"message": "Timeout consultando Spotify (>2 min)."})
        return [], {}
    except Exception as e:
        await emit("error", {"message": f"Error ejecutando spotdl: {e}"})
        return [], {}

    if proc.returncode != 0 or not Path(save_file).exists():
        output = stdout.decode(errors="replace")
        logger.error(f"spotdl save failed (exit={proc.returncode}): {output}")
        await emit("error", {"message": f"No se pudo obtener el tracklist de Spotify: {_spotdl_error_reason(output)}"})
        return [], {}

    try:
        songs = json.loads(Path(save_file).read_text())
    except Exception as e:
        await emit("error", {"message": f"Error leyendo metadata de Spotify: {e}"})
        return [], {}
    finally:
        Path(save_file).unlink(missing_ok=True)

    if not songs:
        await emit("error", {"message": "La playlist/álbum de Spotify no tiene canciones."})
        return [], {}

    tracks = [
        {
            "artist": ", ".join(s.get("artists", [])) or "Unknown",
            "song_name": s.get("name", "Unknown"),
            "time_in_mix": "00:00:00",
        }
        for s in songs
    ]
    mix_info = {"title": songs[0].get("list_name") or songs[0].get("name", "Spotify"), "uploader": "Spotify"}

    await emit("step", {"step": "done_identifying", "message": f"Tracklist obtenido: {len(tracks)} tracks"})
    return tracks, mix_info


async def _download_from_youtube(
    artist: str, song: str, dest_folder: Path, dest_filename: str,
    config: AppConfig, emit: Emit, index: int, total: int,
) -> bool:
    """Busca y descarga el track en YouTube vía yt-dlp.
    No es 320kbps garantizado: usa --audio-quality 0 (mejor esfuerzo real del extractor)."""
    python = _venv_python()
    dest_path = dest_folder / dest_filename
    cmd = [
        str(python), "-m", "yt_dlp", f"ytsearch1:{artist} {song}",
        "-x", "--audio-format", config.format, "--audio-quality", "0",
        "-o", str(dest_path),
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.wait(), timeout=90)
    except (asyncio.TimeoutError, Exception) as e:
        try:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
        logger.warning(f"YouTube fallback failed for {artist} - {song}: {e}")
        return False

    if proc.returncode != 0 or not dest_path.exists():
        return False

    await emit("step", {
        "step": "youtube",
        "message": f"[{index+1}/{total}] ✓ Descargado (YouTube): {artist} — {song}",
    })
    return True


async def _download_direct(url: str, config: AppConfig, emit: Emit):
    """Descarga el audio del propio enlace con yt-dlp. Una lista (set de SoundCloud…) baja entera."""
    if not url.lower().startswith(("http://", "https://")):
        await emit("error", {"message": "Pega un enlace que empiece por http:// o https://"})
        return
    if "spotify.com" in url.lower():
        await emit("error", {"message": "Spotify no permite descarga directa: usa la pestaña Spotify."})
        return

    folder = Path(config.download_path) / "[Directas]"
    folder.mkdir(parents=True, exist_ok=True)
    await emit("folder", {"folder": str(folder), "name": folder.name})
    await emit("step", {"step": "downloading", "message": "Descargando audio...", "progress": 0})

    quality = f"{config.quality}K" if config.format == "mp3" else "0"
    cmd = [
        str(_venv_python()), "-m", "yt_dlp",
        "-x", "--audio-format", config.format, "--audio-quality", quality,
        "--embed-metadata", "--ffmpeg-location", str(FFMPEG_BIN),
        "--newline", "--progress",
        "--progress-template", "download:MH|P|%(progress._percent_str)s",
        "--print", "before_dl:MH|T|%(uploader|)s|%(title)s",
        "--print", "after_move:MH|F|%(filepath)s",
        "-o", str(folder).replace("%", "%%") + "/%(title).150B [%(id)s].%(ext)s",
        "--", url,
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    tracks: list[dict] = []
    done = 0
    error = ""
    try:
        async for raw in proc.stdout:
            line = raw.decode(errors="replace").strip()
            if line.startswith("MH|T|"):
                _, _, uploader, title = line.split("|", 3)
                tracks.append({"artist": uploader or "—", "song_name": title, "time_in_mix": "—"})
                await emit("tracklist", {"tracks": tracks, "mix_info": {"title": title}})
                for i in range(done):
                    await emit("track_status", {"index": i, "status": "done"})
                await emit("track_status", {"index": len(tracks) - 1, "status": "downloading"})
            elif line.startswith("MH|P|") and tracks:
                try:
                    pct = float(line[5:].strip().rstrip("%"))
                except ValueError:
                    continue
                await emit("track_progress", {"index": len(tracks) - 1, "progress": pct})
            elif line.startswith("MH|F|"):
                done += 1
                await emit("track_status", {
                    "index": len(tracks) - 1, "status": "done", "filename": Path(line[5:]).name,
                })
            elif line.startswith("ERROR:"):
                error = line[6:].strip()[:300]
        await proc.wait()
    finally:
        if proc.returncode is None:  # cancelado por el usuario
            proc.kill()
            await proc.wait()

    if not done:
        await emit("error", {"message": f"No se pudo descargar: {error or 'enlace no soportado'}"})
        return
    await emit("complete", {"folder": str(folder), "total": max(len(tracks), done), "done": done})
