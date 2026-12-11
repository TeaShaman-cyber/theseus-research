import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import check_json, project_contract_formal
from tools.strict_json import loads_strict


class StrictJsonTests(unittest.TestCase):
    def test_decoded_duplicate_names_and_nonstandard_constants_fail(self):
        for raw in (
            r'{"a":1,"\u0061":2}',
            '{"outer":{"a":1,"a":2}}',
            '{"x":NaN}',
            '{"x":Infinity}',
            '{"x":-Infinity}',
            '{} {}',
            '{"a":1,}',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                loads_strict(raw)

    def test_distinct_nested_names_and_valid_types_pass(self):
        self.assertEqual(
            {"a": 1, "b": {"a": 2}, "c": [False, 0, None]},
            loads_strict('{"a":1,"b":{"a":2},"c":[false,0,null]}'),
        )

    def test_tracked_jsonl_records_and_utf8_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "records.jsonl"
            path.write_bytes(b'{"x":1}\r\n{"x":2}\n')
            self.assertEqual(2, check_json.verify_path(path))
            for invalid in (
                b"",
                b"{}\n\n",
                b"{}\n{",
                b'{"a":1,"a":2}\n',
                b'{"a":"\xff"}\n',
            ):
                with self.subTest(invalid=invalid):
                    path.write_bytes(invalid)
                    with self.assertRaises(ValueError):
                        check_json.verify_path(path)

    def test_formal_model_file_uses_strict_decoder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.json"
            text = project_contract_formal.MODEL.read_text(encoding="utf-8")
            self.assertTrue(text.lstrip().startswith("{"))
            path.write_text(text.replace("{", '{"revision":"duplicate",', 1), encoding="utf-8")
            with mock.patch.object(project_contract_formal, "MODEL", path):
                with self.assertRaisesRegex(ValueError, "duplicate JSON object key"):
                    project_contract_formal.main()

    def test_git_enumeration_failure_cannot_pass(self):
        with mock.patch.object(
            check_json.subprocess,
            "check_output",
            side_effect=subprocess.CalledProcessError(7, ["git"]),
        ):
            self.assertEqual(1, check_json.main())

    def test_tracked_invalid_file_cannot_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", tmp], check=True)
            path = root / "bad data.json"
            path.write_text('{"a":1,"a":2}', encoding="utf-8")
            subprocess.run(["git", "-C", tmp, "add", path.name], check=True)
            with mock.patch.object(check_json, "ROOT", root):
                self.assertEqual(1, check_json.main())
                path.write_text('{"a":1}', encoding="utf-8")
                self.assertEqual(0, check_json.main())


if __name__ == "__main__":
    unittest.main()
