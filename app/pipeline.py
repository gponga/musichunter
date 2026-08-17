import asyncio
import json
import logging
import os
import re
import shutil
import sys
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
    write_tracklist_txt,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).parent.parent
DOWNLOADS_DIR = PROJECT_ROOT / "downloads"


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


Emit = Callable[[str, dict], Awaitable[None]]


async def run_pipeline(
    config: AppConfig,
    emit: Emit,
    mode: str = "full",
    url: str | None = None,
    tracklist_text: str | None = None,
    session_name: str | None = None,
):
    """
    mode="full"           — URL → fingerprint → Soulseek download
    mode="tracklist_only" — URL → fingerprint → folder + txt (no download)
    mode="download_only"  — pasted tracklist text → Soulseek download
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
        folder_name = make_folder_name("WEB", "", title).replace("[WEB]  - ", "[MAN] ") if not session_name else f"[MAN] {session_name}"
        session_folder = Path(config.download_path) / folder_name
        session_folder.mkdir(parents=True, exist_ok=True)
        write_tracklist_txt(session_folder, url or "", tracks, title)
        await emit("folder", {"folder": str(session_folder), "name": folder_name})
        await emit("tracklist", {"tracks": tracks, "mix_info": {"title": title}})
        await _download_tracks(tracks, session_folder, config, emit)
        return

    # ── Modes: full / tracklist_only — need URL fingerprint ──────────
    if not url:
        await emit("error", {"message": "Se requiere una URL."})
        return

    await emit("step", {"step": "downloading", "message": "Descargando audio...", "progress": 0})
    tracks, mix_info = await _run_tracklistify(url, emit)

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
    await _download_tracks(tracks, session_folder, config, emit)


async def _download_tracks(tracks: list, session_folder: Path, config: AppConfig, emit: Emit):
    client = SlskdClient(config.slskd_url, config.slskd_api_key)
    results: list[bool] = [False] * len(tracks)
    # Limit to 2 concurrent track searches to avoid slskd 429 rate-limiting
    search_sem = asyncio.Semaphore(2)

    async def _process_track(i: int, track: dict):
        artist = track["artist"]
        song = track["song_name"]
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
                moved = _move_downloaded_file(filename, session_folder, dest_filename)
                results[i] = True
                await emit("step", {
                    "step": "soulseek",
                    "message": f"[{i+1}/{len(tracks)}] ✓ Descargado: {artist} — {song}",
                })
                await emit("track_status", {
                    "index": i, "status": "done", "filename": dest_filename, "moved": moved,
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


def _move_downloaded_file(remote_path: str, dest_folder: Path, dest_filename: str) -> bool:
    basename = remote_path.replace("\\", "/").split("/")[-1]
    matches = list(DOWNLOADS_DIR.rglob(basename))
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


async def _run_tracklistify(url: str, emit: Emit) -> tuple[list, dict]:
    mix_info: dict = {}
    # Llamamos al Python del venv directamente para evitar dependencia
    # del shebang hardcodeado en el script tracklistify (se rompe al renombrar carpeta)
    python = _venv_python()
    cmd = [str(python), "-c",
           "from tracklistify.cli import cli; import sys; sys.exit(cli())",
           url, "-f", "json", "-v"]

    env = os.environ.copy()
    # Use ACRCloud if credentials are present — much better coverage for electronic/DJ music.
    # Falls back to Shazam (default) when no ACRCloud keys are set.
    if env.get("TRACKLISTIFY_ACRCLOUD_ACCESS_KEY") and env.get("TRACKLISTIFY_ACRCLOUD_ACCESS_SECRET"):
        env.setdefault("TRACKLISTIFY_PRIMARY_PROVIDER", "acrcloud")
    # Raise the minimum confidence threshold — the 0.5% default accepts garbage matches.
    # 60% means ACRCloud/Shazam is reasonably sure; below that it's usually a false positive.
    env.setdefault("TRACKLISTIFY_MIN_CONFIDENCE", "0.60")
    # Extend dedup window: same track identified within 60s → keep only the best match.
    # Default 30s is too short when segments are 60s, causing duplicate entries.
    env.setdefault("TRACKLISTIFY_TIME_THRESHOLD", "60")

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
