import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/screenshot/scripts/latest_screenshots.py"


class LatestScreenshots(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.shots = self.home / "ScreenShots"
        self.shots.mkdir()

    def add(self, folder, name, mtime):
        path = folder / name
        path.write_bytes(b"x")
        os.utime(path, (mtime, mtime))

    def run_script(self, *args):
        # TMPDIR keeps the link folders inside the throwaway home.
        env = {**os.environ, "HOME": str(self.home), "TMPDIR": str(self.home)}
        env.pop("XDG_CONFIG_HOME", None)
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=env,
                              capture_output=True, text=True)

    def names(self, result):
        return [l.split("\t")[2] for l in result.stdout.splitlines() if "\t" in l]

    def test_newest_first_and_skips_other_files(self):
        self.add(self.shots, "old.png", 100)
        self.add(self.shots, "Shot at 1.00\u202fPM.png", 300)
        self.add(self.shots, "mid.JPG", 200)
        self.add(self.shots, "movie.mov", 400)
        self.add(self.shots, ".hidden.png", 500)
        result = self.run_script("2")
        self.assertEqual(self.names(result), ["Shot at 1.00\u202fPM.png", "mid.JPG"])
        first = Path(result.stdout.splitlines()[1].split("\t")[0])
        self.assertEqual(first.name, "01.png")
        self.assertEqual(first.read_bytes(), b"x")

    def test_default_count_is_one(self):
        self.add(self.shots, "a.png", 100)
        self.add(self.shots, "b.png", 200)
        self.assertEqual(self.names(self.run_script()), ["b.png"])

    def test_positions(self):
        for n in range(1, 6):
            self.add(self.shots, f"{n}.png", 1000 - n)
        for selection, expected in (("1,3-4", [1, 3, 4]), ("3-3", [3]), ("4,1,4", [1, 4]),
                                    ("4-99", [4, 5])):
            result = self.run_script(selection)
            self.assertEqual(self.names(result), [f"{n}.png" for n in expected], selection)
        for selection in ("4-2", "0-1", "1,,3", "a", "9-10"):
            self.assertEqual(self.run_script(selection).returncode, 1, selection)

    def test_set_dir_persists_and_dir_overrides(self):
        other, third = self.home / "other", self.home / "third"
        other.mkdir()
        third.mkdir()
        self.add(self.shots, "default.png", 100)
        self.add(other, "saved.png", 100)
        self.add(third, "once.png", 100)
        self.assertEqual(self.run_script("--set-dir", str(other)).returncode, 0)
        self.assertEqual(self.names(self.run_script()), ["saved.png"])
        self.assertEqual(self.names(self.run_script("--dir", str(third))), ["once.png"])

    def test_errors(self):
        for args in (["0"], ["--dir", str(self.home / "missing")],
                     ["--set-dir", str(self.home / "missing")], ["1"]):
            result = self.run_script(*args)
            self.assertEqual(result.returncode, 1, args)
            self.assertIn("error:", result.stderr)


if __name__ == "__main__":
    unittest.main()
