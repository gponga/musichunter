import re
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

PROVIDERS = {
    "youtu.be": "YT",
    "youtube.com": "YT",
    "soundcloud.com": "SC",
    "mixcloud.com": "MC",
    "bandcamp.com": "BC",
    "spotify.com": "SPT",
}


def get_provider(url: str) -> str:
    for domain, code in PROVIDERS.items():
        if domain in url:
            return code
    return "WEB"


def clean_url(url: str) -> str:
    """Strip tracking/playlist params from URLs, keeping only what's needed."""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()

    if "youtube.com" in host:
        # Keep only v= (video ID), drop list, start_radio, si, index, pp, etc.
        params = parse_qs(parsed.query)
        v = params.get("v", [None])[0]
        clean_query = urlencode({"v": v}) if v else ""
        return urlunparse(parsed._replace(query=clean_query))

    if "youtu.be" in host:
        # Short URL: path IS the video ID, drop all query params
        return urlunparse(parsed._replace(query=""))

    return url  # other providers: leave as-is


def sanitize(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    return cleaned.strip().rstrip(".")


def shorten_title(title: str, max_len: int = 55) -> str:
    if len(title) <= max_len:
        return title
    cut = title[:max_len]
    for sep in [" | ", ", ", " - ", " "]:
        idx = cut.rfind(sep)
        if idx > max_len // 2:
            return cut[:idx]
    return cut.rstrip()


def make_folder_name(provider: str, uploader: str, title: str) -> str:
    safe_uploader = sanitize(uploader)
    short_title = shorten_title(sanitize(title))
    return f"[{provider}] {safe_uploader} - {short_title}"


def make_track_filename(index: int, artist: str, song: str, ext: str) -> str:
    return f"{index:02d}. {sanitize(artist)} - {sanitize(song)}.{ext}"


_TS_LINE_RE = re.compile(r'^(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+)$')
_NUMBERED_RE = re.compile(r'^\d+[\.\)\-]\s*')
_ARTIST_TITLE_RE = re.compile(r'^(.+?)\s*[-–—]\s*(.+)$')
_SKIP_PREFIXES = ('Fuente:', 'Sesión:', 'Extraído:', 'TRACKLIST', '─', '━', '=', '#')


def parse_tracklist_text(text: str) -> list[dict]:
    """Parse a pasted tracklist into track dicts. Supports timestamps, numbered lists, artist - title."""
    tracks = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(_SKIP_PREFIXES):
            continue

        timestamp = "00:00:00"
        content = line

        m = _TS_LINE_RE.match(line)
        if m:
            timestamp = m.group(1)
            content = m.group(2).strip()

        content = _NUMBERED_RE.sub('', content).strip()

        m2 = _ARTIST_TITLE_RE.match(content)
        if m2:
            tracks.append({
                "artist": m2.group(1).strip(),
                "song_name": m2.group(2).strip(),
                "time_in_mix": timestamp,
            })

    return tracks


def write_tracklist_txt(folder: Path, url: str, tracks: list, mix_title: str = ""):
    lines = [
        f"Fuente:   {url}",
        f"Sesión:   {mix_title}",
        f"Extraído: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
        "TRACKLIST",
        "─" * 50,
    ]
    for t in tracks:
        lines.append(f"{t['time_in_mix']}  {t['artist']} - {t['song_name']}")

    (folder / "tracklist.txt").write_text("\n".join(lines), encoding="utf-8")


def append_not_found_to_txt(folder: Path, not_found: list[dict]) -> None:
    if not not_found:
        return
    txt_path = folder / "tracklist.txt"
    section = [
        "",
        "",
        "NO ENCONTRADOS EN SOULSEEK",
        "─" * 50,
    ]
    for t in not_found:
        section.append(f"  {t['artist']} - {t['song_name']}")
    current = txt_path.read_text(encoding="utf-8") if txt_path.exists() else ""
    txt_path.write_text(current + "\n".join(section), encoding="utf-8")
