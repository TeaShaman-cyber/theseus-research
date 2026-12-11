"""Regression tests for output provenance with a deterministic tool double."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/semantic_qa/semdup_trace.py"
PROFILE = ROOT / "tools/semantic_qa/profiles.json"


class SemdupTraceTests(unittest.TestCase):
    def test_relative_output_and_reused_directory_do_not_mix_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            caller = root / "caller"
            caller.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            def commit(message):
                subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
                subprocess.run(["git", "-C", str(repo), "-c", "user.name=test",
                                "-c", "user.email=test@example.invalid", "commit",
                                "-qm", message], check=True)
                return subprocess.check_output(["git", "-C", str(repo),
                                                "rev-parse", "HEAD"], text=True).strip()
            (repo / "a.py").write_text("def f():\n    return 1\n")
            base = commit("base")
            (repo / "a.py").write_text("def f():\n    return 2\n")
            code_head = commit("code")
            bin_dir = root / "bin"
            bin_dir.mkdir()
            stub = bin_dir / "semdup"
            stub.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "from pathlib import Path\n"
                "if '--json' in sys.argv and os.environ['FAKE_SEMDUP_OUTPUT'] == 'yes':\n"
                "    Path(sys.argv[sys.argv.index('--json')+1]).write_text(json.dumps([{'finding':'code run'}]))\n"
            )
            stub.chmod(0o755)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"status": "READY"}))
            env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
                       SEMDUP_CACHE=str(root / "cache"))
            def trace(base_sha, head_sha, output, writes):
                cp = subprocess.run(
                    [sys.executable, str(SCRIPT), "--repo", str(repo),
                     "--base-sha", base_sha, "--candidate-sha", head_sha,
                     "--repository", "owner/repo", "--task-id", "test",
                     "--profile", str(PROFILE), "--input-manifest", str(manifest),
                     "--output-dir", str(output)],
                    cwd=caller, env=dict(env, FAKE_SEMDUP_OUTPUT=writes),
                    text=True, capture_output=True, timeout=30)
                self.assertEqual(0, cp.returncode, cp.stderr)
                return json.loads((caller / output / "receipt.json").read_text())

            # Absolute first run isolates stale-artifact handling from relative-path handling.
            reused = caller / "reused"
            first = trace(base, code_head, reused, "yes")
            self.assertEqual("OK", first["status"])
            self.assertEqual([{"finding": "code run"}], first["cold_findings"])
            (repo / "README.md").write_text("docs only\n")
            doc_head = commit("docs")
            fresh = trace(code_head, doc_head, caller / "fresh", "no")
            stale = trace(code_head, doc_head, reused, "no")
            self.assertEqual("NO_SIGNAL", fresh["status"])
            self.assertEqual(fresh["status"], stale["status"])
            self.assertEqual(fresh["cold_findings"], stale["cold_findings"])
            self.assertEqual(fresh["warm_findings"], stale["warm_findings"])
            self.assertFalse((reused / "raw-cold.json").exists())
            self.assertFalse((reused / "raw-warm.json").exists())

            relative = trace(code_head, doc_head, Path("relative"), "yes")
            self.assertEqual("OK", relative["status"])
            self.assertTrue((caller / "relative/raw-cold.json").is_file())
            self.assertFalse((repo / "relative").exists())


if __name__ == "__main__":
    unittest.main()
