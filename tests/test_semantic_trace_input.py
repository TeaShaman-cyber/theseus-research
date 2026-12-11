from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.semantic_qa.trace_input import build_manifest


class SemanticTraceInputTests(unittest.TestCase):
    def _repo(self):
        temp = tempfile.TemporaryDirectory()
        repo = Path(temp.name)
        subprocess.run(["git", "init", "-q", repo], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.name", "test"], check=True)
        subprocess.run(
            ["git", "-C", repo, "config", "user.email", "test@example.invalid"],
            check=True,
        )
        return temp, repo

    def _commit(self, repo: Path, message: str) -> str:
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", repo, "commit", "-q", "-m", message],
            check=True,
        )
        return subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "HEAD"], text=True
        ).strip()

    def test_changed_patch_manifest_is_deterministic_and_binds_shas(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        (repo / "a.py").write_text("def f():\n    return 1\n")
        base = self._commit(repo, "base")
        (repo / "a.py").write_text("def f():\n    return 2\n")
        head = self._commit(repo, "head")

        out = repo / "trace"
        manifest = build_manifest(
            repo,
            base,
            head,
            out,
            "owner/repo",
            "pr-1",
            max_files=20,
            max_total_bytes=262144,
            max_file_bytes=65536,
        )

        self.assertEqual(manifest["status"], "READY")
        self.assertEqual(manifest["base_sha"], base)
        self.assertEqual(manifest["candidate_sha"], head)
        self.assertEqual(len(manifest["selected"]), 1)
        self.assertEqual(manifest["selected"][0]["source_path"], "a.py")
        self.assertTrue((out / manifest["selected"][0]["patch_file"]).is_file())

    def _patches(self, repo, base, head):
        output = tempfile.TemporaryDirectory()
        self.addCleanup(output.cleanup)
        out = Path(output.name)
        manifest = build_manifest(repo, base, head, out, "owner/repo", "exact-path",
                                  max_files=20, max_total_bytes=262144,
                                  max_file_bytes=65536)
        patches = {case["source_path"]: (out / case["patch_file"]).read_text()
                   for case in manifest["selected"]}
        return manifest, patches

    def test_deletion_only_is_not_no_signal(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        path = repo / "removed.py"
        path.write_text("REMOVED = 1\n")
        base = self._commit(repo, "base")
        path.unlink()
        head = self._commit(repo, "delete")
        manifest, patches = self._patches(repo, base, head)
        self.assertEqual("READY", manifest["status"])
        self.assertEqual({"removed.py"}, set(patches))
        self.assertIn("-REMOVED = 1", patches["removed.py"])

    def test_wildcard_characters_in_filenames_are_literal(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        (repo / "[ab].py").write_text("BRACKET = 1\n")
        (repo / "a.py").write_text("PLAIN = 1\n")
        base = self._commit(repo, "base")
        (repo / "[ab].py").write_text("BRACKET = 2\n")
        (repo / "a.py").write_text("PLAIN = 2\n")
        head = self._commit(repo, "both")
        _, patches = self._patches(repo, base, head)
        self.assertEqual({"[ab].py", "a.py"}, set(patches))
        self.assertIn("BRACKET = 2", patches["[ab].py"])
        self.assertNotIn("PLAIN", patches["[ab].py"])
        self.assertIn("PLAIN = 2", patches["a.py"])
        self.assertNotIn("BRACKET", patches["a.py"])

    def test_file_directory_replacements_are_exact_paths(self):
        for binary_child in (False, True):
            with self.subTest(binary_child=binary_child):
                temp, repo = self._repo()
                self.addCleanup(temp.cleanup)
                path = repo / "[pkg]"
                path.write_text("PARENT_CONTENT\n")
                base = self._commit(repo, "file")
                path.unlink()
                path.mkdir()
                child = path / "new.py"
                child.write_bytes(b"CHILD_CONTENT\x00" if binary_child else b"CHILD_CONTENT\n")
                head = self._commit(repo, "directory")
                # Both file->directory and directory->file.
                for left, right in ((base, head), (head, base)):
                    with self.subTest(left=left):
                        manifest, patches = self._patches(repo, left, right)
                        self.assertEqual("READY", manifest["status"])
                        self.assertEqual(2, manifest["changed_path_count"])
                        self.assertIn("PARENT_CONTENT", patches["[pkg]"])
                        self.assertNotIn("CHILD_CONTENT", patches["[pkg]"])
                        if binary_child:
                            self.assertEqual({"[pkg]"}, set(patches))
                            self.assertEqual([{"source_path": "[pkg]/new.py", "reason": "binary"}],
                                             manifest["skipped"])
                        else:
                            self.assertEqual({"[pkg]", "[pkg]/new.py"}, set(patches))
                            self.assertIn("CHILD_CONTENT", patches["[pkg]/new.py"])
                            self.assertNotIn("PARENT_CONTENT", patches["[pkg]/new.py"])

    def test_rename_is_explicit_removal_and_addition(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        old = repo / "old.py"
        old.write_text("VALUE = 1\n")
        base = self._commit(repo, "base")
        old.rename(repo / "new.py")
        head = self._commit(repo, "rename")
        manifest, patches = self._patches(repo, base, head)
        self.assertEqual(2, manifest["changed_path_count"])
        self.assertEqual({"old.py", "new.py"}, set(patches))
        self.assertIn("-VALUE = 1", patches["old.py"])
        self.assertIn("+VALUE = 1", patches["new.py"])

    def test_budget_overflow_is_explicitly_degraded(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        (repo / "a.txt").write_text("a\n")
        base = self._commit(repo, "base")
        (repo / "a.txt").write_text("x" * 200 + "\n")
        head = self._commit(repo, "head")

        out = repo / "trace"
        manifest = build_manifest(
            repo,
            base,
            head,
            out,
            "owner/repo",
            "pr-2",
            max_files=20,
            max_total_bytes=10,
            max_file_bytes=65536,
        )

        self.assertEqual(manifest["status"], "DEGRADED")
        self.assertEqual(manifest["selected"], [])
        self.assertEqual(manifest["skipped"][0]["reason"], "total_byte_budget")

    def test_binary_marker_text_does_not_make_text_patch_binary(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        path = repo / "probe.py"
        path.write_text('VALUE = "ordinary text"\n')
        base = self._commit(repo, "base")
        path.write_text('VALUE = "Binary files are still text"\n')
        head = self._commit(repo, "head")

        out = repo / "trace"
        manifest = build_manifest(
            repo,
            base,
            head,
            out,
            "owner/repo",
            "pr-3",
            max_files=20,
            max_total_bytes=262144,
            max_file_bytes=65536,
        )

        self.assertEqual(manifest["status"], "READY")
        self.assertEqual(
            [item["source_path"] for item in manifest["selected"]],
            ["probe.py"],
        )
        self.assertFalse(
            any(item["reason"] == "binary" for item in manifest["skipped"])
        )


if __name__ == "__main__":
    unittest.main()
