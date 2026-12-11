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

    def test_deletion_only_has_removal_patch(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        path = repo / "rules.py"
        path.write_text("REMOVED = 1\n")
        base = self._commit(repo, "base")
        path.unlink()
        head = self._commit(repo, "delete")
        out = repo / "trace"
        manifest = build_manifest(repo, base, head, out, "owner/repo", "delete",
                                  max_files=20, max_total_bytes=262144,
                                  max_file_bytes=65536)
        self.assertEqual("READY", manifest["status"])
        self.assertEqual(1, manifest["changed_path_count"])
        self.assertEqual(["rules.py"], [c["source_path"] for c in manifest["selected"]])
        self.assertIn("-REMOVED = 1", (out / manifest["selected"][0]["patch_file"]).read_text())

    def test_git_paths_are_literal_for_patch_and_binary_detection(self):
        temp, repo = self._repo()
        self.addCleanup(temp.cleanup)
        (repo / "[ab].py").write_text("BRACKET_VALUE = 1\n")
        (repo / "a.py").write_text("PLAIN_VALUE = 1\n")
        base = self._commit(repo, "base")
        (repo / "[ab].py").write_text("BRACKET_VALUE = 2\n")
        (repo / "a.py").write_text("PLAIN_VALUE = 2\n")
        head = self._commit(repo, "both")
        output = tempfile.TemporaryDirectory()
        self.addCleanup(output.cleanup)
        out = Path(output.name)
        def manifest_for(revision):
            return build_manifest(repo, base, revision, out, "owner/repo", "paths",
                                  max_files=20, max_total_bytes=262144,
                                  max_file_bytes=65536)
        manifest = manifest_for(head)
        patches = {c["source_path"]: (out / c["patch_file"]).read_text()
                   for c in manifest["selected"]}
        self.assertIn("BRACKET_VALUE", patches["[ab].py"])
        self.assertNotIn("PLAIN_VALUE", patches["[ab].py"])
        self.assertIn("PLAIN_VALUE", patches["a.py"])
        self.assertNotIn("BRACKET_VALUE", patches["a.py"])
        (repo / "a.py").write_bytes(b"binary\x00content")
        head = self._commit(repo, "binary")
        manifest = manifest_for(head)
        self.assertEqual(["[ab].py"], [c["source_path"] for c in manifest["selected"]])
        self.assertEqual([{"source_path": "a.py", "reason": "binary"}], manifest["skipped"])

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
