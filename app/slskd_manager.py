"""Arranca y para slskd como subproceso local (sin Docker)."""
import asyncio
import logging
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

_proc: asyncio.subprocess.Process | None = None

# Clave que musicHunter manda a slskd (cabecera X-API-Key). Nueva en cada arranque de la app
# y solo válida desde este Mac: ni la Wi-Fi ni una web pueden controlar slskd sin ella.
API_KEY = secrets.token_urlsafe(32)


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


async def start(username: str, password: str, downloads_dir: str):
    global _proc
    if _proc and _proc.returncode is None:
        return  # ya está corriendo

    slskd_bin = find_slskd()
    if not slskd_bin:
        logger.warning("slskd no encontrado — descargas Soulseek no disponibles")
        return

    # Un slskd huérfano de un cierre forzado ocuparía el puerto 5030 con una clave ya perdida
    subprocess.run(["pkill", "-f", str(slskd_bin)], check=False)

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
        "SLSKD_HTTP_PORT": "5030",
        "SLSKD_NO_HTTPS": "true",
        # Login del panel web aleatorio: anula el slskd/slskd por defecto
        "SLSKD_USERNAME": secrets.token_hex(8),
        "SLSKD_PASSWORD": secrets.token_urlsafe(24),
        "SLSKD_CONFIG": str(data_dir / "slskd.yml"),
    })

    # slskd escucha en todas las interfaces y no permite limitar su web a 127.0.0.1,
    # así que la protección es la API key restringida a localhost (cidr).
    (data_dir / "slskd.yml").write_text(
        "web:\n  authentication:\n    api_keys:\n      musichunter:\n"
        f"        key: {API_KEY}\n        role: administrator\n        cidr: 127.0.0.1/32,::1/128\n"
    )
    _proc = await asyncio.create_subprocess_exec(
        str(slskd_bin),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
    )
    logger.info(f"slskd iniciado (pid {_proc.pid})")


def kill_now():
    """Parada síncrona para cuando macOS cierra la app (Cmd+Q) sin pasar por asyncio."""
    if _proc and _proc.returncode is None:
        _proc.terminate()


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


async def restart(username: str, password: str, downloads_dir: str):
    await stop()
    await asyncio.sleep(1)
    await start(username, password, downloads_dir)
