"""Arranca y para slskd como subproceso local (sin Docker)."""
import asyncio
import logging
import os
import shutil
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

_proc: asyncio.subprocess.Process | None = None


def find_slskd() -> Path | None:
    """Busca el binario slskd: var de entorno → bin/ local → PATH del sistema."""
    if env := os.environ.get("MUSICHUNTER_SLSKD_BIN"):
        p = Path(env)
        if p.exists():
            return p

    # Junto al ejecutable (bundle) o en bin/ del proyecto
    here = Path(sys.executable).parent
    project_root = Path(__file__).parent.parent
    for candidate in [
        here / "slskd",
        here / "bin" / "slskd",
        project_root / "bin" / "slskd",
    ]:
        if candidate.exists():
            return candidate

    # PATH del sistema (Homebrew, instalación manual)
    found = shutil.which("slskd")
    return Path(found) if found else None


async def start(username: str, password: str, api_key: str, downloads_dir: str):
    global _proc
    if _proc and _proc.returncode is None:
        return  # ya está corriendo

    slskd_bin = find_slskd()
    if not slskd_bin:
        logger.warning("slskd no encontrado — descargas Soulseek no disponibles")
        return

    # Directorio de datos de slskd (dentro del directorio de la app)
    data_dir = Path(downloads_dir).parent / ".slskd"
    data_dir.mkdir(parents=True, exist_ok=True)
    Path(downloads_dir).mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env.update({
        "SLSKD_SLSK_USERNAME": username,
        "SLSKD_SLSK_PASSWORD": password,
        "SLSKD_DOWNLOADS_DIR": downloads_dir,
        "SLSKD_SHARED_DIR": downloads_dir,
        "SLSKD_APP_DIR": str(data_dir),
        "SLSKD_HTTP_LISTEN_PORT": "5030",
        "SLSKD_NO_HTTPS": "true",
    })

    # No existe env var SLSKD_API_KEY en esta versión de slskd (verificado con
    # --envars). La API de slskd solo se expone en localhost para esta app
    # desktop, así que desactivamos auth con --no-auth en vez de generar
    # un slskd.yml con la sección web.authentication.api_keys.
    _proc = await asyncio.create_subprocess_exec(
        str(slskd_bin), "--no-auth",
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
    )
    logger.info(f"slskd iniciado (pid {_proc.pid})")


async def stop():
    global _proc
    if _proc and _proc.returncode is None:
        _proc.terminate()
        try:
            await asyncio.wait_for(_proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            _proc.kill()
        logger.info("slskd detenido")
    _proc = None


async def restart(username: str, password: str, api_key: str, downloads_dir: str):
    await stop()
    await asyncio.sleep(1)
    await start(username, password, api_key, downloads_dir)
