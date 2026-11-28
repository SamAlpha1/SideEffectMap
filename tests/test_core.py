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

    def test_output_limit_zero_suppresses_stdout_and_stderr(self):
        with tempfile.TemporaryDirectory() as folder:
            report = run_and_measure(folder, [
                sys.executable, "-c",
                "import sys; print('visible stdout'); print('visible stderr', file=sys.stderr)",
            ], output_limit=0)
            self.assertEqual(report["stdout"], "")
            self.assertEqual(report["stderr"], "")

    def test_output_limit_keeps_only_trailing_characters(self):
        with tempfile.TemporaryDirectory() as folder:
            report = run_and_measure(folder, [
                sys.executable, "-c", "print('abcdefghij')",
            ], output_limit=4)
            self.assertEqual(len(report["stdout"]), 4)
            self.assertTrue(report["stdout"].endswith("ij" + chr(10)))

    def test_large_subprocess_output_is_truncated_to_configured_tail(self):
        with tempfile.TemporaryDirectory() as folder:
            report = run_and_measure(
                folder,
                [sys.executable, "-c", "print('x' * 2_000_000)"],
                output_limit=32,
            )
            self.assertEqual(len(report["stdout"]), 32)
            self.assertTrue(report["stdout"].endswith("x" * 31 + chr(10)))

    def test_generator_excludes_apply_to_before_and_after_snapshots(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "node_modules").mkdir()
            report = run_and_measure(
                root,
                [sys.executable, "-c",
                 "from pathlib import Path; Path('node_modules/ignored.js').write_text('x')"],
                excludes=(item for item in ("node_modules",)),
            )
            self.assertEqual(report["summary"], {"created": 0, "modified": 0, "deleted": 0})

    def test_snapshot_rejects_invalid_exclude_patterns(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "exclude patterns"):
                snapshot(folder, excludes=("",))

    def test_excluded_directory_is_not_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ignored = root / "node_modules"
            ignored.mkdir()
            (ignored / "x.js").write_text("x", encoding="utf-8")
            self.assertEqual(snapshot(root), {})


    def test_run_and_measure_rejects_invalid_timeout(self):
        with tempfile.TemporaryDirectory() as folder:
            for timeout in (0, -1, float("nan"), float("inf")):
                with self.subTest(timeout=timeout):
                    with self.assertRaisesRegex(ValueError, "timeout"):
                        run_and_measure(folder, [sys.executable, "-c", "pass"], timeout=timeout)

    def test_run_and_measure_rejects_invalid_output_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            for output_limit in (-1, 1.5, True):
                with self.subTest(output_limit=output_limit):
                    with self.assertRaisesRegex(ValueError, "output_limit"):
                        run_and_measure(folder, [sys.executable, "-c", "pass"], output_limit=output_limit)

    def test_run_and_measure_rejects_invalid_command(self):
        with tempfile.TemporaryDirectory() as folder:
            for command in ([], "echo hi", [sys.executable, ""]):
                with self.subTest(command=command):
                    with self.assertRaisesRegex(ValueError, "command"):
                        run_and_measure(folder, command)

    def test_snapshot_rejects_negative_hash_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "max_hash_bytes"):
                snapshot(folder, max_hash_bytes=-1)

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
