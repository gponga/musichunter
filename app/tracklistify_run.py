"""Lanza tracklistify con su proveedor ACRCloud arreglado.

tracklistify 0.7.0 pasa a ACRCloudProvider.identify_track el objeto AudioSegment
(con file_path) en vez de los bytes de audio, y toda identificación falla con
"object of type 'AudioSegment' has no len()". Aquí se leen los bytes del archivo
del segmento antes de llamar al método original.
"""
import sys
from pathlib import Path

from tracklistify.cli import cli
from tracklistify.providers.acrcloud import ACRCloudProvider

_original = ACRCloudProvider.identify_track


async def _identify_track(self, segment, start_time=0):
    if hasattr(segment, "file_path"):
        return await _original(self, Path(segment.file_path).read_bytes(), segment.start_time)
    return await _original(self, segment, start_time)


ACRCloudProvider.identify_track = _identify_track

if __name__ == "__main__":
    sys.exit(cli())
