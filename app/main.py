import asyncio
import json
import logging
import re
import uuid
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import AppConfig
from .pipeline import run_pipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="musicHunter")

STATIC_DIR = Path(__file__).parent.parent / "static"
PROJECT_ROOT = Path(__file__).parent.parent
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_jobs: dict[str, dict] = {}  # {job_id: {"queue": Queue, "task": Task}}


@app.get("/", response_class=HTMLResponse)
async def index():
    return (STATIC_DIR / "index.html").read_text()


@app.get("/api/config")
async def get_config():
    return AppConfig.load().to_dict()


@app.get("/api/open-folder")
async def open_folder(path: str):
    """Open a local folder in the system file manager."""
    import subprocess, sys
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return {"ok": True}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/pick-folder")
async def pick_folder():
    """Open native macOS folder picker and return the selected path."""
    proc = await asyncio.create_subprocess_exec(
        "osascript", "-e",
        'POSIX path of (choose folder with prompt "Elige la carpeta de descarga:")',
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
                headers={"X-API-Key": config.slskd_api_key},
                timeout=aiohttp.ClientTimeout(total=3),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    state = data.get("server", {}).get("state", "")
                    connected = "Connected" in state or state == "Connected"
    except Exception:
        pass
    return {"connected": connected}


class ConfigUpdate(BaseModel):
    download_path: str | None = None
    format: str | None = None
    quality: int | None = None
    quality_fallback: bool | None = None
    slsk_username: str | None = None
    slsk_password: str | None = None
    slskd_api_key: str | None = None


@app.put("/api/config")
async def update_config(body: ConfigUpdate):
    config = AppConfig.load()
    updates = body.model_dump(exclude_none=True)

    # Track if Soulseek credentials changed
    creds_changed = (
        ("slsk_username" in updates and updates["slsk_username"] != config.slsk_username)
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
    """Update .env with new Soulseek credentials and restart slskd."""
    env_path = PROJECT_ROOT / ".env"
    try:
        content = env_path.read_text()
        content = re.sub(r"^SLSK_USERNAME=.*$", f"SLSK_USERNAME={config.slsk_username}", content, flags=re.MULTILINE)
        content = re.sub(r"^SLSK_PASSWORD=.*$", f"SLSK_PASSWORD={config.slsk_password}", content, flags=re.MULTILINE)
        env_path.write_text(content)

        proc = await asyncio.create_subprocess_exec(
            "docker", "compose", "up", "-d", "--force-recreate",
            cwd=str(PROJECT_ROOT),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()
        logger.info("slskd restarted with new credentials")
    except Exception as e:
        logger.error(f"Failed to restart slskd: {e}")


class JobRequest(BaseModel):
    mode: str = "full"  # "full" | "tracklist_only" | "download_only"
    url: str | None = None
    tracklist_text: str | None = None
    session_name: str | None = None


@app.post("/api/jobs")
async def create_job(req: JobRequest):
    config = AppConfig.load()
    needs_slskd = req.mode in ("full", "download_only")
    if needs_slskd and not config.is_configured():
        raise HTTPException(400, "App not configured. Set your Soulseek credentials first.")
    if req.mode in ("full", "tracklist_only") and not req.url:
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
        await queue.put({"type": event_type, **data})

    try:
        await run_pipeline(
            config=config,
            emit=emit,
            mode=req.mode,
            url=req.url,
            tracklist_text=req.tracklist_text,
            session_name=req.session_name,
        )
    except asyncio.CancelledError:
        await queue.put({"type": "cancelled", "message": "Proceso cancelado"})
    except Exception as e:
        logger.exception(f"Job {job_id} failed")
        await emit("error", {"message": str(e)})
    finally:
        await queue.put(None)
