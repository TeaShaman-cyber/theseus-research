import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEV_CHECK = ROOT / "tools" / "dev" / "check"


def run(*args, cwd=None):
    return subprocess.run(
        args,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


class DevCheckTests(unittest.TestCase):
    def test_untracked_embedded_git_directory_is_checked_recursively(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(0, run("git", "init", "-q", cwd=root).returncode)

            vendor = root / "vendor"
            vendor.mkdir()
            self.assertEqual(0, run("git", "init", "-q", cwd=vendor).returncode)
            (vendor / "file.txt").write_text("bad trailing whitespace   \n", encoding="utf-8")

            listed = run(
                "git", "ls-files", "--others", "--exclude-standard", "-z", cwd=root
            )
            self.assertEqual(0, listed.returncode, listed.stderr)
            self.assertIn("vendor/", listed.stdout)

            probe = run(
                "bash",
                "-c",
                'source "$1"; cd "$2"; check_untracked_whitespace',
                "bash",
                str(DEV_CHECK),
                str(root),
            )
            self.assertNotEqual(0, probe.returncode)
            self.assertIn("trailing whitespace", probe.stdout + probe.stderr)

    def test_recursive_find_failure_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(0, run("git", "init", "-q", cwd=root).returncode)

            vendor = root / "vendor"
            vendor.mkdir()
            self.assertEqual(0, run("git", "init", "-q", cwd=vendor).returncode)
            (vendor / "file.txt").write_text("clean\n", encoding="utf-8")

            fakebin = root / "fakebin"
            fakebin.mkdir()
            fake_find = fakebin / "find"
            fake_find.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
            fake_find.chmod(0o755)

            probe = run(
                "bash",
                "-c",
                'PATH="$3:$PATH"; source "$1"; cd "$2"; check_untracked_whitespace',
                "bash",
                str(DEV_CHECK),
                str(root),
                str(fakebin),
            )
            self.assertNotEqual(0, probe.returncode)
            self.assertIn("untracked traversal failed", probe.stdout + probe.stderr)

    def test_missing_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            probe = run("bash", "-c",
                        'source "$1"; check_untracked_file "$2"',
                        "bash", str(DEV_CHECK), str(root / "missing.txt"))
            self.assertNotEqual(0, probe.returncode)
            self.assertTrue(probe.stdout + probe.stderr)

    def test_git_enumeration_failure_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "git"
            fake.write_text("#!/bin/sh\nprintf 'enumeration failed\\n' >&2\nexit 128\n",
                            encoding="utf-8")
            fake.chmod(0o755)
            probe = run("bash", "-c",
                        'PATH="$2:$PATH"; source "$1"; check_untracked_whitespace',
                        "bash", str(DEV_CHECK), str(root))
            self.assertNotEqual(0, probe.returncode)
            self.assertIn("enumeration failed", probe.stdout + probe.stderr)

    def test_enumerated_missing_path_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "git"
            fake.write_text("#!/bin/sh\nprintf 'vanished.txt\\000'\n",
                            encoding="utf-8")
            fake.chmod(0o755)
            probe = run("bash", "-c",
                        'PATH="$2:$PATH"; source "$1"; cd "$2"; check_untracked_whitespace',
                        "bash", str(DEV_CHECK), str(root))
            self.assertNotEqual(0, probe.returncode)
            self.assertIn("vanished.txt", probe.stdout + probe.stderr)

    def test_clean_and_empty_files_are_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, content in (("space name.txt", "clean\n"), ("empty", "")):
                path = root / name
                path.write_text(content, encoding="utf-8")
                probe = run("bash", "-c",
                            'source "$1"; check_untracked_file "$2"',
                            "bash", str(DEV_CHECK), str(path))
                self.assertEqual(0, probe.returncode, probe.stdout + probe.stderr)

    def test_clean_untracked_embedded_git_directory_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(0, run("git", "init", "-q", cwd=root).returncode)

            vendor = root / "vendor"
            vendor.mkdir()
            self.assertEqual(0, run("git", "init", "-q", cwd=vendor).returncode)
            (vendor / "file.txt").write_text("clean\n", encoding="utf-8")

            probe = run(
                "bash",
                "-c",
                'source "$1"; cd "$2"; check_untracked_whitespace',
                "bash",
                str(DEV_CHECK),
                str(root),
            )
            self.assertEqual(0, probe.returncode, probe.stdout + probe.stderr)


if __name__ == "__main__":
    unittest.main()
