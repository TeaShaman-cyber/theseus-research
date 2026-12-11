"""Contract input and output integrity regressions."""
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import project_contract as pc


class ContractIOTests(unittest.TestCase):
    def test_yaml_keys_must_be_strings(self):
        for raw in ("1: value\n", "? [a, b]\n: value\n",
                    "Scope:\n  true: value\n"):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / "source.yaml"
                source.write_text(raw, encoding="utf-8")
                with self.assertRaisesRegex(pc.ContractError, "YAML mapping key"):
                    pc.load_source(source)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux file-size fault injection")
    def test_failed_output_preserves_previous_file(self):
        for operation in ("render", "migrate"):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "output.txt"
                previous = b"previous accepted content\n"
                target.write_bytes(previous)
                script = """
import resource, signal, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import project_contract as pc
target = Path(sys.argv[2])
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (64, 64))
try:
    if sys.argv[3] == 'render':
        pc.render_file(projection_path=target)
    else:
        pc.SOURCE = target
        pc.migrate_from_legacy()
except OSError:
    sys.exit(7)
sys.exit(0)
"""
                result = subprocess.run(
                    [sys.executable, "-c", script, str(ROOT / "tools"),
                     str(target), operation],
                    capture_output=True, timeout=10,
                )
                self.assertEqual(7, result.returncode, result.stderr)
                self.assertEqual(previous, target.read_bytes())
                self.assertEqual([target], list(Path(tmp).iterdir()))

    def test_successful_migration_preserves_legacy_source_and_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "source.yaml"
            target.write_text("old", encoding="utf-8")
            target.chmod(0o640)
            with mock.patch.object(pc, "SOURCE", target):
                pc.migrate_from_legacy()
            self.assertEqual(pc.load_pinned_legacy(), pc.load_source(target))
            self.assertEqual(0o640, target.stat().st_mode & 0o777)
            self.assertEqual([target], list(Path(tmp).iterdir()))

    def test_new_output_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "projection.txt"
            pc.render_file(projection_path=target)
            self.assertEqual(pc.PROJECTION.read_bytes(), target.read_bytes())
            self.assertEqual(0o600, target.stat().st_mode & 0o777)

    def test_symlink_output_is_rejected_without_changing_referent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            referent = root / "existing.txt"
            referent.write_text("old", encoding="utf-8")
            target = root / "projection.txt"
            target.symlink_to(referent)
            with self.assertRaisesRegex(pc.ContractError, "regular file"):
                pc.render_file(projection_path=target)
            self.assertTrue(target.is_symlink())
            self.assertEqual("old", referent.read_text(encoding="utf-8"))

    def test_successful_render_preserves_mode_and_exact_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "projection.txt"
            target.write_text("old", encoding="utf-8")
            target.chmod(0o640)
            pc.render_file(projection_path=target)
            self.assertEqual(pc.PROJECTION.read_bytes(), target.read_bytes())
            self.assertEqual(0o640, target.stat().st_mode & 0o777)
            self.assertEqual([target], list(Path(tmp).iterdir()))


if __name__ == "__main__":
    unittest.main()
