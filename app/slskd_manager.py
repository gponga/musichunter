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


def folder_error(path: str, share: bool) -> str | None:
    """Motivo para rechazar una carpeta de descargas, o None si sirve."""
    if not os.path.isabs(path):
        return "Elige una carpeta con el botón o escribe su ruta completa."
    if not share:
        return None
    home = Path.home().resolve()
    personal = [Path("/"), Path("/Users"), Path("/Volumes"), home]
    personal += [home / name for name in ("Desktop", "Documents", "Downloads", "Library")]
    # Escritorio o Documentos pueden ser enlaces (iCloud): resolver los dos lados
    if Path(path).resolve() in [p.resolve() for p in personal]:
        return ("Esa carpeta tiene archivos personales y se compartiría entera. "
                "Elige o crea una carpeta solo para música.")
    return None


def build_env(username: str, password: str, downloads_dir: str, data_dir: Path, share: bool) -> dict:
    env = os.environ.copy()
    env.pop("SLSKD_SHARED_DIR", None)  # solo se comparte si el usuario lo activa
    env.update({
        "SLSKD_SLSK_USERNAME": username,
        "SLSKD_SLSK_PASSWORD": password,
        "SLSKD_DOWNLOADS_DIR": downloads_dir,
        "SLSKD_APP_DIR": str(data_dir),
        "SLSKD_HTTP_PORT": "5030",
        "SLSKD_NO_HTTPS": "true",
        # Login del panel web aleatorio: anula el slskd/slskd por defecto
        "SLSKD_USERNAME": secrets.token_hex(8),
        "SLSKD_PASSWORD": secrets.token_urlsafe(24),
        "SLSKD_CONFIG": str(data_dir / "slskd.yml"),
    })
    if share:
        env["SLSKD_SHARED_DIR"] = downloads_dir
    return env


async def start(username: str, password: str, downloads_dir: str, share: bool = False):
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

    env = build_env(username, password, downloads_dir, data_dir, share)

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


async def restart(username: str, password: str, downloads_dir: str, share: bool = False):
    await stop()
    await asyncio.sleep(1)
    await start(username, password, downloads_dir, share)


def summarize_shares(shares: dict, contents: list) -> list[dict]:
    """Respuesta de slskd (/shares y /shares/contents) → carpetas reales del Mac con su nº de archivos."""
    roots = {s["remotePath"]: s["localPath"] for s in shares.get("local", []) if not s.get("isExcluded")}
    folders = []
    for directory in contents:
        alias, *rest = directory["name"].split("\\")
        if alias in roots:
            folders.append({"path": "/".join([roots[alias], *rest]), "files": len(directory.get("files") or [])})
    # una carpeta raíz sin archivos sueltos puede no venir en contents: se muestra igualmente
    listed = {f["path"] for f in folders}
    folders += [{"path": path, "files": 0} for path in roots.values() if path not in listed]
    return sorted(folders, key=lambda f: f["path"].lower())
