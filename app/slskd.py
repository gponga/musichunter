import asyncio
import logging
import random
import re
from typing import Callable, Optional

import aiohttp
from urllib.parse import quote

from .slskd_manager import API_KEY

logger = logging.getLogger(__name__)

_HEADERS = {"X-API-Key": API_KEY}

# Keywords that signal a long/DJ-friendly version
_EXTENDED_RE = re.compile(
    r'\b(extended|club\s*mix|original\s*mix|dub\s*mix|full\s*(length|version)|'
    r'12"\s*mix|12\s*inch|maxi|instrumental|long\s*version)\b',
    re.I,
)
# Keywords that signal a short/radio version (deprioritized)
_SHORT_RE = re.compile(
    r'\b(radio\s*(edit|version|mix)|single\s*(edit|version|mix)|'
    r'short\s*(edit|version|mix)|tv\s*(track|version)|edit)\b',
    re.I,
)
_MIN_EXTENDED_SECS = 4 * 60  # tracks < 4 min are likely radio edits


def _ext_score(filename: str, size: int, bitrate: int) -> int:
    """0 = extended/long (best), 1 = neutral, 2 = short/radio (worst)."""
    name = filename.replace("\\", "/").split("/")[-1]
    if _EXTENDED_RE.search(name):
        return 0
    if _SHORT_RE.search(name):
        return 2
    # Estimate duration from size + bitrate
    if bitrate and bitrate > 0:
        duration_secs = size * 8 / (bitrate * 1000)
        if duration_secs > _MIN_EXTENDED_SECS:
            return 0
        if duration_secs > 0 and duration_secs < 3.5 * 60:
            return 2  # suspiciously short
    return 1


class SlskdClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        # Serialise all search POSTs: one at a time with human-like random delays
        self._search_lock = asyncio.Lock()
        self._last_search_t = 0.0
        self._search_count = 0  # cooldown counter

    async def search(self, query: str, timeout: float = 60.0) -> list[dict]:
        """Search Soulseek and poll until the search completes (Queued→InProgress→Completed)."""
        async with self._search_lock:
            loop = asyncio.get_event_loop()

            # Every 5 searches take a 25-35s cooldown — avoids bot-detection on Soulseek
            self._search_count += 1
            if self._search_count % 5 == 0:
                cooldown = random.uniform(25, 35)
                logger.info(f"Cooldown tras {self._search_count} búsquedas: {cooldown:.0f}s")
                await asyncio.sleep(cooldown)

            # Random human-like delay between requests (6–14s)
            gap = random.uniform(6, 14) - (loop.time() - self._last_search_t)
            if gap > 0:
                await asyncio.sleep(gap)

            async with aiohttp.ClientSession(headers=_HEADERS) as session:
                search_id = None
                for attempt in range(5):
                    try:
                        async with session.post(
                            f"{self.base_url}/api/v0/searches",
                            json={"searchText": query},
                        ) as resp:
                            if resp.status == 429:
                                wait = 5 * (attempt + 1)
                                logger.warning(f"Search rate-limited (429), retrying in {wait}s…")
                                await asyncio.sleep(wait)
                                continue
                            if resp.status not in (200, 201):
                                logger.warning(f"Search POST failed: {resp.status}")
                                return []
                            data = await resp.json()
                            search_id = data["id"]
                            self._last_search_t = loop.time()
                            break
                    except Exception as e:
                        logger.warning(f"Search POST exception: {e}")
                        return []

                if not search_id:
                    return []

                deadline = loop.time() + timeout

                while loop.time() < deadline:
                    await asyncio.sleep(3)
                    try:
                        async with session.get(
                            f"{self.base_url}/api/v0/searches/{search_id}",
                        ) as resp:
                            if resp.status != 200:
                                continue
                            state_data = await resp.json()
                    except Exception:
                        continue

                    state = state_data.get("state", "")
                    logger.debug(
                        f"Search '{query}': state={state} "
                        f"responses={state_data.get('responseCount', 0)} "
                        f"files={state_data.get('fileCount', 0)}"
                    )
                    if state not in ("Queued", "InProgress"):
                        break

                async with session.get(
                    f"{self.base_url}/api/v0/searches/{search_id}/responses",
                ) as resp:
                    if resp.status != 200:
                        return []
                    return await resp.json()

    def best_candidates(
        self, responses: list, fmt: str, quality: int, fallback: bool
    ) -> list[tuple[str, str, int]]:
        """Returns (username, filename, size) tuples ordered by preference.

        Priority: format/quality match first, then extended versions before
        radio edits, then by bitrate descending.
        """
        primary: list[tuple] = []    # exact format + quality
        secondary: list[tuple] = []  # fallback quality or format

        for r in responses:
            username = r["username"]
            for f in r.get("files", []):
                filename = f["filename"]
                ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
                size = f.get("size", 0)
                bitrate = f.get("bitRate") or 0
                escore = _ext_score(filename, size, bitrate)

                if ext == fmt:
                    if fmt in ("flac", "wav"):
                        primary.append((username, filename, size, escore, 999))
                    elif bitrate >= (quality - 4):
                        primary.append((username, filename, size, escore, bitrate))
                    elif bitrate == 0:
                        # Unknown bitrate — slskd doesn't always report it.
                        # Accept as last-resort rather than silently reject.
                        secondary.append((username, filename, size, escore, 0))
                    elif fallback and bitrate >= 128:
                        secondary.append((username, filename, size, escore, bitrate))
                # flac → mp3 fallback
                elif fallback and fmt == "flac" and ext == "mp3" and bitrate >= 320:
                    secondary.append((username, filename, size, escore, bitrate))

        # Sort: ext_score ascending (0=extended first), then bitrate descending
        primary.sort(key=lambda x: (x[3], -x[4]))
        secondary.sort(key=lambda x: (x[3], -x[4]))

        return [(u, fn, s) for u, fn, s, _, __ in primary + secondary]

    async def _queue_download(
        self, username: str, filename: str, size: int
    ) -> Optional[str]:
        # POST devuelve 201 con body vacío (esta versión de slskd no incluye
        # el id encolado en la respuesta) — hay que sacarlo del listado del usuario.
        async with aiohttp.ClientSession(headers=_HEADERS) as session:
            async with session.post(
                f"{self.base_url}/api/v0/transfers/downloads/{quote(username, safe='')}",
                json=[{"filename": filename, "size": size}],
            ) as resp:
                if resp.status != 201:
                    return None

            async with session.get(
                f"{self.base_url}/api/v0/transfers/downloads/{quote(username, safe='')}",
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                for directory in data.get("directories", []):
                    for f in directory.get("files", []):
                        if f.get("filename") == filename:
                            return f.get("id")
                return None

    async def _poll_transfer(
        self,
        username: str,
        transfer_id: str,
        on_progress: Optional[Callable] = None,
        timeout: float = 300.0,
    ) -> bool:
        loop = asyncio.get_event_loop()
        deadline = loop.time() + timeout

        async with aiohttp.ClientSession(headers=_HEADERS) as session:
            while loop.time() < deadline:
                await asyncio.sleep(3)
                try:
                    async with session.get(
                        f"{self.base_url}/api/v0/transfers/downloads/{quote(username, safe='')}/{transfer_id}",
                    ) as resp:
                        if resp.status != 200:
                            continue
                        t = await resp.json()
                except Exception:
                    continue

                state = t.get("state", "")
                pct = t.get("percentComplete", 0)
                speed = t.get("averageSpeed", 0)

                if on_progress:
                    await on_progress(pct, speed, state)

                if "Succeeded" in state:
                    return True
                if any(x in state for x in ("Aborted", "Errored", "Failed", "Cancelled")):
                    return False

        return False

    async def download_track(
        self,
        username: str,
        filename: str,
        size: int,
        on_progress: Optional[Callable] = None,
        timeout: float = 300.0,
    ) -> bool:
        transfer_id = await self._queue_download(username, filename, size)
        if not transfer_id:
            return False
        return await self._poll_transfer(username, transfer_id, on_progress, timeout)
