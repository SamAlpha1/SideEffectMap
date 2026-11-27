import sys
from pathlib import Path
import tempfile
import unittest

from sideeffectmap.core import FileState, diff_snapshots, run_and_measure, snapshot


class CoreTests(unittest.TestCase):
    def test_snapshot_and_diff(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "a.txt"
            target.write_text("before", encoding="utf-8")
            before = snapshot(root)
            target.write_text("after", encoding="utf-8")
            (root / "new.txt").write_text("new", encoding="utf-8")
            diff = diff_snapshots(before, snapshot(root))
            self.assertEqual([item["path"] for item in diff["modified"]], ["a.txt"])
            self.assertEqual([item["path"] for item in diff["created"]], ["new.txt"])

    def test_deleted_file(self):
        before = {"gone": FileState(1, "-rw-r--r--", "abc")}
        self.assertEqual(diff_snapshots(before, {})["deleted"][0]["path"], "gone")

    def test_run_and_measure_records_real_effects(self):
        with tempfile.TemporaryDirectory() as folder:
            report = run_and_measure(folder, [
                sys.executable, "-c", "from pathlib import Path; Path('made.txt').write_text('hello')"
            ])
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(report["summary"], {"created": 1, "modified": 0, "deleted": 0})
            self.assertEqual(report["effects"]["created"][0]["path"], "made.txt")
            self.assertEqual(len(report["effects_sha256"]), 64)

    def test_excluded_directory_is_not_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ignored = root / "node_modules"
            ignored.mkdir()
            (ignored / "x.js").write_text("x", encoding="utf-8")
            self.assertEqual(snapshot(root), {})

    def test_snapshot_does_not_follow_file_symlinks(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as outside:
            root = Path(folder)
            external = Path(outside) / "external.txt"
            external.write_text("outside", encoding="utf-8")
            link = root / "linked.txt"
            try:
                link.symlink_to(external)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks are unavailable on this platform")
            self.assertEqual(snapshot(root), {})


if __name__ == "__main__":
    unittest.main()
