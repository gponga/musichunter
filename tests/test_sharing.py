import os
import unittest
from pathlib import Path
from unittest import mock

from app import slskd_manager
from app.config import AppConfig


def env(share):
    return slskd_manager.build_env("u", "p", "/musica", Path("/datos"), share)


class SharingTest(unittest.TestCase):
    def test_on_by_default(self):
        self.assertTrue(AppConfig().slsk_share)

    def test_off_shares_nothing_even_if_inherited(self):
        with mock.patch.dict(os.environ, {"SLSKD_SHARED_DIR": "/todo"}):
            self.assertNotIn("SLSKD_SHARED_DIR", env(False))

    def test_on_shares_download_folder(self):
        self.assertEqual(env(True)["SLSKD_SHARED_DIR"], "/musica")

    def test_personal_folders_cannot_be_shared(self):
        home = Path.home()
        for path in ("/", str(home), str(home / "Documents"), str(home / "Downloads") + "/", "", "musica"):
            self.assertIsNotNone(slskd_manager.folder_error(path, True), path)
        self.assertIsNone(slskd_manager.folder_error(str(home / "Music" / "musicHunter"), True))
        self.assertIsNone(slskd_manager.folder_error(str(home / "Documents"), False))

    def test_summary_maps_to_local_folders(self):
        shares = {"local": [{"remotePath": "musica", "localPath": "/Users/x/musica", "isExcluded": False}]}
        contents = [{"name": "musica\\set", "files": [{}, {}]}]
        self.assertEqual(slskd_manager.summarize_shares(shares, contents), [
            {"path": "/Users/x/musica", "files": 0}, {"path": "/Users/x/musica/set", "files": 2}])
        self.assertEqual(slskd_manager.summarize_shares({"local": []}, []), [])


if __name__ == "__main__":
    unittest.main()
