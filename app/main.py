import asyncio
import json
import logging
import os
import subprocess
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import AppConfig
from .pipeline import run_pipeline
from . import slskd_manager, updater

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = AppConfig.load()
    if config.slsk_username and config.slsk_password:
        await slskd_manager.start(
            config.slsk_username, config.slsk_password, config.download_path, config.slsk_share,
        )
    yield
    await slskd_manager.stop()


app = FastAPI(title="musicHunter", lifespan=lifespan)

STATIC_DIR = Path(__file__).parent.parent / "static"
VERSION = (Path(__file__).parent.parent / "VERSION").read_text().strip()
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_jobs: dict[str, dict] = {}  # {job_id: {"queue": Queue, "task": Task}}
_job_folders: dict[str, str] = {}  # {job_id: carpeta de sesión} — sobrevive a la limpieza de _jobs


@app.get("/", response_class=HTMLResponse)
async def index():
    return (STATIC_DIR / "index.html").read_text().replace("__VERSION__", VERSION)


@app.get("/api/update")
async def check_update():
    try:
        info = await updater.check()
    except Exception as e:  # sin red o sin releases: la app sigue igual
        logger.info(f"Update check failed: {e}")
        return {"available": False}
    info["blocker"] = updater.install_blocker(updater.app_bundle())
    return info


@app.post("/api/update")
async def install_update(x_musichunter: str = Header()):
    """La cabecera propia obliga a preflight CORS: una web externa no puede disparar esto."""
    if any(not job["task"].done() for job in _jobs.values()):
        raise HTTPException(409, "Hay un proceso en marcha. Espera a que termine.")
    try:
        await updater.install()
    except Exception as e:
        logger.exception("Update failed")
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.get("/api/update/progress")
async def update_progress():
    return updater.progress()


@app.get("/api/config")
async def get_config():
    return AppConfig.load().to_dict()


@app.post("/api/jobs/{job_id}/open-folder")
async def open_job_folder(job_id: str):
    """Abre en Finder la carpeta de sesión de un job.
    Seguridad: el navegador no manda ninguna ruta; solo el job_id (UUID imposible de adivinar
    para una web externa) y la carpeta la decide el servidor. Además se exige que esté dentro
    de la carpeta de descargas y se abre siempre con Finder (nunca lanza apps ni enlaces)."""
    folder = _job_folders.get(job_id)
    if not folder:
        raise HTTPException(404, "Job not found")
    p = Path(folder).resolve()
    root = Path(AppConfig.load().download_path).expanduser().resolve()
    if not p.is_dir() or not p.is_relative_to(root) or p.suffix.lower() == ".app":
        raise HTTPException(400, "Carpeta no permitida")
    subprocess.Popen(["open", "-a", "Finder", str(p)])
    return {"ok": True}


@app.get("/api/pick-folder")
async def pick_folder():
    """Open native macOS folder picker and return the selected path."""
    proc = await asyncio.create_subprocess_exec(
        "osascript", "-e",
        'POSIX path of (choose folder with prompt "Elige la carpeta de descarga. Si compartes en Soulseek, todo lo que haya dentro será visible para otros usuarios.")',
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode == 0:
        return {"path": stdout.decode().strip()}
    return {"path": None}


@app.get("/api/config/status")
async def config_status():
    config = AppConfig.load()
    return {
        "configured": config.is_configured(),
        "has_credentials": bool(config.slsk_username and config.slsk_password),
        "has_download_path": bool(config.download_path),
    }


@app.get("/api/status")
async def slskd_status():
    config = AppConfig.load()
    connected = False
    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{config.slskd_url}/api/v0/application",
                headers={"X-API-Key": slskd_manager.API_KEY},
                timeout=aiohttp.ClientTimeout(total=3),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    state = data.get("server", {}).get("state", "")
                    connected = "Connected" in state
    except Exception:
        pass
    return {"connected": connected}


@app.get("/api/shares")
async def shared_folders():
    """Lo que slskd está ofreciendo ahora mismo (no lo que dicen los ajustes)."""
    config = AppConfig.load()
    try:
        import aiohttp
        async with aiohttp.ClientSession(
            headers={"X-API-Key": slskd_manager.API_KEY},
            timeout=aiohttp.ClientTimeout(total=5), raise_for_status=True,
        ) as session:
            async with session.get(f"{config.slskd_url}/api/v0/shares") as resp:
                shares = await resp.json()
            async with session.get(f"{config.slskd_url}/api/v0/shares/contents") as resp:
                contents = await resp.json()
    except Exception:
        return {"running": False, "folders": []}
    return {"running": True, "folders": slskd_manager.summarize_shares(shares, contents)}


class ConfigUpdate(BaseModel):
    download_path: str | None = None
    format: str | None = None
    quality: int | None = None
    quality_fallback: bool | None = None
    slsk_username: str | None = None
    slsk_password: str | None = None
    slsk_share: bool | None = None
    acrcloud_access_key: str | None = None
    acrcloud_access_secret: str | None = None
    acrcloud_host: str | None = None
    tour_seen: bool | None = None


@app.put("/api/config")
async def update_config(body: ConfigUpdate):
    config = AppConfig.load()
    updates = body.model_dump(exclude_none=True)

    if "download_path" in updates:
        updates["download_path"] = os.path.expanduser(updates["download_path"].strip())
    new_path = updates.get("download_path", config.download_path)
    new_share = updates.get("slsk_share", config.slsk_share)
    # solo al cambiar carpeta o activar compartir: una config antigua puede seguir guardando lo demás
    if new_path != config.download_path or (new_share and not config.slsk_share):
        if error := slskd_manager.folder_error(new_path, new_share):
            raise HTTPException(400, error)

    # slskd needs restart if credentials, its downloads dir or sharing changed
    creds_changed = (
        ("download_path" in updates and updates["download_path"] != config.download_path)
        or ("slsk_share" in updates and updates["slsk_share"] != config.slsk_share)
        or ("slsk_username" in updates and updates["slsk_username"] != config.slsk_username)
        or ("slsk_password" in updates and updates["slsk_password"] not in ("", "***", config.slsk_password))
    )

    for field, val in updates.items():
        if field == "slsk_password" and val == "***":
            continue  # ignore masked value, keep existing
        setattr(config, field, val)

    config.save()

    if creds_changed:
        asyncio.create_task(_restart_slskd(config))

    return config.to_dict()


async def _restart_slskd(config: AppConfig):
    """Reinicia slskd con las nuevas credenciales."""
    try:
        await slskd_manager.restart(
            config.slsk_username, config.slsk_password, config.download_path, config.slsk_share,
        )
    except Exception as e:
        logger.error(f"Failed to restart slskd: {e}")


class JobRequest(BaseModel):
    mode: str = "full"  # "full" | "tracklist_only" | "download_only" | "spotify" | "direct"
    url: str | None = None
    tracklist_text: str | None = None
    session_name: str | None = None
    use_youtube: bool = False


@app.post("/api/jobs")
async def create_job(req: JobRequest):
    config = AppConfig.load()
    needs_slskd = req.mode in ("full", "download_only", "spotify") and not req.use_youtube
    if needs_slskd and not config.is_configured():
        raise HTTPException(400, "App not configured. Set your Soulseek credentials first.")
    if req.mode in ("full", "tracklist_only", "spotify", "direct") and not req.url:
        raise HTTPException(400, "Se requiere una URL para este modo.")
    if req.mode == "download_only" and not req.tracklist_text:
        raise HTTPException(400, "Se requiere el texto del tracklist.")

    job_id = str(uuid.uuid4())
    queue: asyncio.Queue = asyncio.Queue()
    task = asyncio.create_task(_run_job(job_id, req, queue))
    _jobs[job_id] = {"queue": queue, "task": task}
    return {"job_id": job_id}


@app.delete("/api/jobs/{job_id}")
async def cancel_job(job_id: str):
    if job_id not in _jobs:
        raise HTTPException(404, "Job not found")
    _jobs[job_id]["task"].cancel()
    return {"cancelled": True}


@app.get("/api/jobs/{job_id}/stream")
async def stream_job(job_id: str):
    if job_id not in _jobs:
        raise HTTPException(404, "Job not found")
    return StreamingResponse(
        _sse_generator(_jobs[job_id]["queue"]),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _sse_generator(queue: asyncio.Queue) -> AsyncGenerator[str, None]:
    while True:
        try:
            event = await asyncio.wait_for(queue.get(), timeout=25.0)
        except asyncio.TimeoutError:
            yield ": keepalive\n\n"
            continue

        if event is None:
            yield 'data: {"type":"stream_end"}\n\n'
            break
        yield f"data: {json.dumps(event)}\n\n"


async def _run_job(job_id: str, req: JobRequest, queue: asyncio.Queue):
    config = AppConfig.load()

    async def emit(event_type: str, data: dict):
        if event_type == "folder":
            _job_folders[job_id] = data["folder"]
        await queue.put({"type": event_type, **data})

    try:
        await run_pipeline(
            config=config,
            emit=emit,
            mode=req.mode,
            url=req.url,
            tracklist_text=req.tracklist_text,
            session_name=req.session_name,
            use_youtube=req.use_youtube,
        )
    except asyncio.CancelledError:
        await queue.put({"type": "cancelled", "message": "Proceso cancelado"})
    except Exception as e:
        logger.exception(f"Job {job_id} failed")
        await emit("error", {"message": str(e)})
    finally:
        await queue.put(None)
        # ponytail: 5 min margin so a late SSE client still finds the job
        asyncio.get_running_loop().call_later(300, _jobs.pop, job_id, None)
