# -*- coding: utf-8 -*-
"""Tests for skilldriftbaran - standard library only."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import skilldrift_baran as drift  # noqa: E402


def write(tmp, name, text):
    path = os.path.join(tmp, name)
    os.makedirs(os.path.dirname(path) or tmp, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def statuses(findings):
    return {item["status"]: item for item in findings}


class HelperTests(unittest.TestCase):
    def test_sha256_known_vector(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "a.txt", "abc")
            self.assertEqual(drift.sha256_file(path),
                             "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_scan_files_skips_noise(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, ".git/config", "x")
            write(tmp, ".hidden", "x")
            write(tmp, "manifest.json", "{}")
            write(tmp, ".last-complete-round", "x")
            write(tmp, "a.txt", "1")
            write(tmp, "sub/b.txt", "2")
            found = drift.scan_files(tmp)
        self.assertEqual(found, ["a.txt", "sub/b.txt"])


class SnapshotTests(unittest.TestCase):
    def test_snapshot_then_check_is_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "SKILL.md", "# Skill\n")
            write(tmp, "scripts/run.py", "print(1)\n")
            manifest = drift.snapshot(tmp, name="demo")
            self.assertEqual(len(manifest["files"]), 2)
            self.assertTrue(os.path.isfile(os.path.join(tmp, drift.MANIFEST)))
            self.assertTrue(os.path.isfile(os.path.join(tmp, drift.ROUND_MARKER)))
            self.assertEqual(drift.check_skill(tmp), [])

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "SKILL.md", "# Skill\n")
            drift.snapshot(tmp)
            write(tmp, "SKILL.md", "# Skill v2 (the description changed)\n")
            findings = drift.check_skill(tmp)
        self.assertIn("ERROR", statuses(findings))
        self.assertIn("DRIFT", statuses(findings)["ERROR"]["detail"])

    def test_check_detects_missing_and_extra(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "SKILL.md", "# Skill\n")
            write(tmp, "old.py", "print(1)\n")
            drift.snapshot(tmp)
            os.remove(os.path.join(tmp, "old.py"))
            write(tmp, "new.py", "print(2)\n")
            findings = drift.check_skill(tmp)
        details = " ".join(item["detail"] for item in findings)
        self.assertIn("MISSING", details)
        self.assertIn("EXTRA", details)

    def test_incomplete_round_when_marker_is_older(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "SKILL.md", "x")
            drift.snapshot(tmp)
            path = os.path.join(tmp, drift.MANIFEST)
            with open(path, encoding="utf-8") as fh:
                manifest = json.load(fh)
            manifest["round"] = "2099-01-01T00:00:00Z"
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(manifest, fh)
            findings = drift.check_skill(tmp)
        self.assertTrue(any("INCOMPLETE" in item["detail"] for item in findings))

    def test_incomplete_round_when_marker_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "SKILL.md", "x")
            drift.snapshot(tmp)
            os.remove(os.path.join(tmp, drift.ROUND_MARKER))
            findings = drift.check_skill(tmp)
        self.assertTrue(any("marker is missing" in item["detail"] for item in findings))

    def test_invalid_and_missing_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("MISSING", drift.check_skill(tmp)[0]["detail"])
            write(tmp, drift.MANIFEST, "{broken")
            self.assertIn("INVALID", drift.check_skill(tmp)[0]["detail"])


class CompareTests(unittest.TestCase):
    def test_compare_trees(self):
        with tempfile.TemporaryDirectory() as tmp:
            left = os.path.join(tmp, "cache")
            right = os.path.join(tmp, "app")
            write(left, "a.txt", "same")
            write(right, "a.txt", "same")
            write(left, "b.txt", "old")
            write(right, "b.txt", "new")
            write(left, "only-left.txt", "x")
            write(right, "only-right.txt", "y")
            rows = {row["file"]: row["status"] for row in drift.compare_trees(left, right)}
        self.assertEqual(rows["a.txt"], "SAME")
        self.assertEqual(rows["b.txt"], "DIFFERENT")
        self.assertEqual(rows["only-left.txt"], "ONLY_IN_LEFT")
        self.assertEqual(rows["only-right.txt"], "ONLY_IN_RIGHT")


class CliTests(unittest.TestCase):
    def test_check_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "SKILL.md", "x")
            drift.snapshot(tmp)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(drift.main(["check", tmp]), 0)
            write(tmp, "SKILL.md", "y")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(drift.main(["check", tmp, "--json"]), 1)
            data = json.loads(buffer.getvalue())
        self.assertTrue(data["findings"])

    def test_compare_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = os.path.join(tmp, "a"), os.path.join(tmp, "b")
            write(left, "x.txt", "1")
            write(right, "x.txt", "2")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(drift.main(["compare", left, right]), 1)
        self.assertIn("DIFFERENT", buffer.getvalue())

    def test_snapshot_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "SKILL.md", "x")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(drift.main(["snapshot", tmp, "--name", "demo"]), 0)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(drift.main(["check", tmp]), 0)
        self.assertIn("pinned 1 file(s)", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
