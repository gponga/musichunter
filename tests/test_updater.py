import subprocess
import tempfile
import unittest
from pathlib import Path

from app import updater


def release(tag, url=updater.DOWNLOAD_PREFIX + "v9/musicHunter.dmg"):
    return {"tag_name": tag, "assets": [{"name": "musicHunter.dmg", "browser_download_url": url}]}


class UpdaterTest(unittest.TestCase):
    def test_newer_release_is_available(self):
        self.assertTrue(updater.parse_release(release("v0.10.0"), "0.9.0")["available"])

    def test_same_or_older_is_not(self):
        for tag in ("v0.9.0", "v0.8.9", "basura"):
            self.assertFalse(updater.parse_release(release(tag), "0.9.0")["available"])

    def test_download_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            dmg = Path(tmp) / "a.dmg"
            dmg.write_bytes(b"x" * 25)
            try:
                updater._state.update(phase="download", file=dmg, size=100)
                self.assertEqual(updater.progress(), {"phase": "download", "percent": 25})
                updater._state["phase"] = "verify"
                self.assertIsNone(updater.progress()["percent"])
            finally:
                updater._state.update(phase="", file=None, size=0)

    def test_foreign_download_url_is_ignored(self):
        data = release("v9.0.0", "https://example.com/musicHunter.dmg")
        self.assertFalse(updater.parse_release(data, "0.9.0")["available"])

    def test_changelog_lists_every_newer_version(self):
        text = "# C\n\n## [0.10.1] - x\n- futura\n\n## [0.10.0] - x\n- b\n\n---\n## [0.9.2]\n- a\n\n## [0.9.0]\n- vieja\n"
        changes = updater.parse_changelog(text, "0.9.0", "0.10.0")
        self.assertEqual(changes, [{"version": "0.10.0", "notes": "- b"}, {"version": "0.9.2", "notes": "- a"}])

    def test_bundle_detection_and_blockers(self):
        self.assertIsNone(updater.app_bundle(Path("/x/repo")))
        self.assertEqual(updater.app_bundle(Path("/x/m.app/Contents/Resources")), Path("/x/m.app"))
        self.assertIn("Aplicaciones", updater.install_blocker(Path("/Volumes/mh/m.app")))

    def test_swap_script_replaces_app(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "con espacio"
            app, new = root / "m.app", root / ".m.update.app"
            app.mkdir(parents=True)
            new.mkdir()
            (app / "v").write_text("old")
            (new / "v").write_text("new")
            dead = subprocess.Popen(["true"])
            dead.wait()
            script = "open() { :; }\n" + updater.swap_script(dead.pid, app, new, root / "x.dmg")
            subprocess.run(["/bin/bash", "-c", script], check=True)
            self.assertEqual((app / "v").read_text(), "new")
            self.assertEqual([p.name for p in root.iterdir()], ["m.app"])


if __name__ == "__main__":
    unittest.main()
