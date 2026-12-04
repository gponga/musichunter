"""Actualizador: compara VERSION con la última release de GitHub y reemplaza la .app instalada."""
import asyncio
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from .config import _data_dir

REPO = "gponga/musichunter"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
CHANGELOG_URL = f"https://raw.githubusercontent.com/{REPO}/{{tag}}/CHANGELOG.md"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
BUNDLE_ID = "com.musichunter.app"
ROOT = Path(__file__).parent.parent
VERSION = (ROOT / "VERSION").read_text().strip()

# desktop.py pone aquí el cierre de la ventana
quit_app: Callable[[], None] | None = None

# fase de la instalación en marcha y, mientras descarga, archivo y tamaño final
_state: dict = {"phase": "", "file": None, "size": 0}


def progress() -> dict:
    """Fase actual y porcentaje descargado (None si no se está descargando)."""
    percent = None
    if _state["phase"] == "download" and _state["size"]:
        try:
            percent = min(100, _state["file"].stat().st_size * 100 // _state["size"])
        except OSError:
            percent = 0
    return {"phase": _state["phase"], "percent": percent}


def parse_version(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.strip().lstrip("v").split("."))
    except ValueError:
        return ()


def app_bundle(root: Path = ROOT) -> Path | None:
    """La .app que se está ejecutando, o None en desarrollo."""
    if root.name == "Resources" and root.parent.name == "Contents" and root.parents[1].suffix == ".app":
        return root.parents[1]
    return None


def install_blocker(bundle: Path | None) -> str | None:
    """Motivo por el que no se puede reemplazar la app, o None si se puede."""
    if bundle is None:
        return "Solo la app instalada puede actualizarse sola."
    if "/AppTranslocation/" in str(bundle) or str(bundle).startswith("/Volumes/"):
        return "Mueve musicHunter a Aplicaciones y vuelve a abrirla."
    if not os.access(bundle.parent, os.W_OK):
        return f"Sin permiso para escribir en {bundle.parent}."
    return None


def parse_release(data: dict, current: str = VERSION) -> dict:
    latest = str(data.get("tag_name", "")).lstrip("v")
    asset = next((
        a for a in data.get("assets", [])
        if a.get("name", "").endswith(".dmg")
        and a.get("browser_download_url", "").startswith(DOWNLOAD_PREFIX)
    ), None)
    return {
        "current": current,
        "latest": latest,
        "available": bool(asset) and parse_version(latest) > parse_version(current),
        "url": asset["browser_download_url"] if asset else "",
        "digest": (asset.get("digest") or "") if asset else "",
        "size": (asset.get("size") or 0) if asset else 0,
    }


def parse_changelog(text: str, current: str, latest: str) -> list[dict]:
    """Entradas "## [x.y.z]" del CHANGELOG posteriores a la instalada y hasta la nueva."""
    changes = []
    for section in re.split(r"^## \[", text, flags=re.M)[1:]:
        version, _, rest = section.partition("]")
        if parse_version(current) < parse_version(version) <= parse_version(latest):
            body = rest.partition("\n")[2]
            changes.append({"version": version, "notes": re.sub(r"^---$", "", body, flags=re.M).strip()})
    return changes


async def _run(*cmd: str) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await proc.communicate()
    finally:
        if proc.returncode is None:
            proc.kill()
    if proc.returncode != 0:
        raise RuntimeError(err.decode(errors="replace").strip()[-300:] or f"{cmd[0]} falló")
    return out


async def _fetch(url: str) -> bytes:
    # curl del sistema: usa los certificados de macOS y no marca la descarga con cuarentena
    return await _run("/usr/bin/curl", "-fsSL", "--max-time", "10", url)


async def check() -> dict:
    release = json.loads(await _fetch(API_URL))
    info = parse_release(release)
    info["download_page"] = f"https://github.com/{REPO}/releases/latest"
    info["changes"] = []
    if info["available"]:
        try:
            text = (await _fetch(CHANGELOG_URL.format(tag=release["tag_name"]))).decode()
            info["changes"] = parse_changelog(text, info["current"], info["latest"])
        except Exception:
            pass  # sin CHANGELOG quedan las notas de la release
        info["changes"] = info["changes"] or [{"version": info["latest"], "notes": release.get("body") or ""}]
    return info


async def install() -> None:
    """Descarga, verifica y deja programado el reemplazo; después cierra la app."""
    bundle = app_bundle()
    if blocker := install_blocker(bundle):
        raise RuntimeError(blocker)
    info = await check()
    if not info["available"]:
        raise RuntimeError("Ya tienes la última versión.")

    work = _data_dir() / "update"
    shutil.rmtree(work, ignore_errors=True)
    mount = work / "mount"
    mount.mkdir(parents=True)
    dmg = work / "musicHunter.dmg"
    _state.update(phase="download", file=dmg, size=info["size"])
    await _run("/usr/bin/curl", "-fsSL", "--retry", "3", "--proto", "=https", "-o", str(dmg), info["url"])

    _state["phase"] = "verify"
    algo, _, expected = info["digest"].partition(":")
    if algo == "sha256":
        with dmg.open("rb") as fh:
            digest = await asyncio.to_thread(hashlib.file_digest, fh, "sha256")
            if digest.hexdigest() != expected:
                raise RuntimeError("La descarga está dañada (checksum distinto).")

    _state["phase"] = "install"
    staged = bundle.parent / f".{bundle.stem}.update.app"
    shutil.rmtree(staged, ignore_errors=True)
    await _run("/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-quiet",
               "-mountpoint", str(mount), str(dmg))
    try:
        await _run("/usr/bin/ditto", str(mount / "musicHunter.app"), str(staged))
    finally:
        await _run("/usr/bin/hdiutil", "detach", "-quiet", "-force", str(mount))

    import plistlib  # aquí: algunos Python de Homebrew no cargan expat y romperían el arranque

    plist = plistlib.loads((staged / "Contents" / "Info.plist").read_bytes())
    if (plist.get("CFBundleIdentifier") != BUNDLE_ID
            or parse_version(plist.get("CFBundleShortVersionString", "")) <= parse_version(VERSION)):
        shutil.rmtree(staged, ignore_errors=True)
        raise RuntimeError("El instalador descargado no es una versión nueva de musicHunter.")
    await _run("/usr/bin/codesign", "--verify", "--strict", str(staged))

    _state["phase"] = "restart"
    subprocess.Popen(
        ["/bin/bash", "-c", swap_script(os.getpid(), bundle, staged, dmg)],
        start_new_session=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if quit_app:
        asyncio.get_running_loop().call_later(1, quit_app)


def swap_script(pid: int, bundle: Path, staged: Path, dmg: Path) -> str:
    """Espera a que la app cierre, cambia la .app y la reabre. Si falla, deja la antigua y abre el dmg."""
    app, new, old, image = (shlex.quote(str(p)) for p in (
        bundle, staged, bundle.parent / f".{bundle.stem}.old.app", dmg))
    return f"""
for _ in $(seq 1 120); do kill -0 {pid} 2>/dev/null || break; sleep 0.5; done
kill -0 {pid} 2>/dev/null && exit 1
rm -rf {old}
if mv {app} {old}; then
  if mv {new} {app}; then rm -rf {old} {image}; else mv {old} {app}; open {image}; fi
else
  open {image}
fi
rm -rf {new}
open {app}
"""
