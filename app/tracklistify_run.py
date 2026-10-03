"""Lanza tracklistify con su proveedor ACRCloud arreglado.

tracklistify 0.7.0 tiene dos bugs que hacen imposible usar ACRCloud:
1. providers/factory.py crea ACRCloudProvider() sin claves → TypeError.
   Aquí las claves se leen de las variables TRACKLISTIFY_ACRCLOUD_* si no se pasan.
2. identify_track recibe el objeto AudioSegment (con file_path) en vez de los bytes
   de audio → "object of type 'AudioSegment' has no len()". Aquí se leen los bytes.
"""
import os
import sys
from pathlib import Path

from tracklistify.cli import cli
from tracklistify.providers.acrcloud import ACRCloudProvider

_original_init = ACRCloudProvider.__init__
_original_identify = ACRCloudProvider.identify_track


def _init(self, access_key=None, access_secret=None, host=None, **kwargs):
    _original_init(
        self,
        access_key or os.environ.get("TRACKLISTIFY_ACRCLOUD_ACCESS_KEY", ""),
        access_secret or os.environ.get("TRACKLISTIFY_ACRCLOUD_ACCESS_SECRET", ""),
        host or os.environ.get("TRACKLISTIFY_ACRCLOUD_HOST", "identify-eu-west-1.acrcloud.com"),
        **kwargs,
    )


async def _identify_track(self, segment, start_time=0):
    if hasattr(segment, "file_path"):
        return await _original_identify(self, Path(segment.file_path).read_bytes(), segment.start_time)
    return await _original_identify(self, segment, start_time)


ACRCloudProvider.__init__ = _init
ACRCloudProvider.identify_track = _identify_track

if __name__ == "__main__":
    sys.exit(cli())
