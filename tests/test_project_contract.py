import copy
import json
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import project_contract as pc
import project_contract_formal as formal


class ProjectContractV13Tests(unittest.TestCase):
    def test_legacy_v10_fixture_remains_pinned(self):
        legacy = pc.load_pinned_legacy()
        self.assertEqual(legacy["Revision"], pc.ACCEPTED_V10_REVISION)
        self.assertEqual(legacy["Probe"]["Reply"], "PC_OK_V10")

    def test_v13_source_names_verified_routes(self):
        source = pc.load_source()
        self.assertEqual(source["Revision"], "2026-12-github-routing-v13")
        self.assertEqual(source["Probe"]["Reply"], "PC_OK_V13")
        self.assertIn("theseus-research/governance/chatgpt-project-contract.yaml", source["CanonicalSource"])
        self.assertIn("session-search-usage", source["Continuity"])
        self.assertIn("exe-dev-core-router", source["OperationalBootstrap"])
        self.assertIn("theseus-cloud-shell", source["OperationalBootstrap"])
        self.assertIn("Sprites", source["OperationalBootstrap"])
        self.assertIn("explain mechanism plainly", source["WorkingCulture"]["Feynman"].lower())
        self.assertIn("smallest actionable layer", source["WorkingCulture"]["FiveWhys"].lower())
        self.assertIn("not authority change", source["WorkingCulture"]["Blameless"].lower())
        self.assertIn("do not infer blame", source["WorkingCulture"]["Blameless"].lower())
        self.assertNotIn("prefer MarcoPolo", source["OperationalBootstrap"])
        self.assertIn("finite task-specific set of candidate routes", source["Fallback"])
        self.assertIn("previously untried route", source["Fallback"])

    def test_github_route_precedence_is_explicit_in_top_contract(self):
        routing = pc.load_source()["Routing"]
        self.assertIn("project-owned GitHub", routing)
        self.assertIn("native git/gh on verified exe.dev first", routing)
        self.assertIn("explicit request or observed insufficiency/capability mismatch", routing)
        self.assertIn("never bypass required approvals or refusals", routing)

    def test_projection_roundtrips_and_fits_project_settings(self):
        source = pc.load_source()
        projection = pc.build_validated_projection(source)
        self.assertEqual(pc.parse_wl(projection), source)
        self.assertLessEqual(len(projection), pc.MAX_PROJECT_SETTINGS_CHARS)
        self.assertEqual(pc.PROJECTION.read_text(encoding="utf-8"), projection)

    def test_duplicate_yaml_keys_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.yaml"
            path.write_text("Scope: x\nScope: y\n", encoding="utf-8")
            with self.assertRaises(pc.ContractError):
                pc.load_source(path)

    def test_rule_values_must_be_nonempty_text(self):
        for path, invalid in (
            (("Permission",), {}),
            (("Truth",), []),
            (("Action",), "   "),
            (("WorkingCulture", "DevOps"), {}),
            (("ChangeControl", "IssueFirst"), ""),
            (("Capabilities", "Rule"), []),
            (("Persistence", "Readback"), "   "),
        ):
            with self.subTest(path=path, invalid=invalid):
                source = pc.load_source()
                target = source
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = invalid
                with self.assertRaises(pc.ContractError):
                    pc.build_validated_projection(source)

    def test_current_structured_rule_maps_require_exact_keys(self):
        for field, key in (
            ("WorkingCulture", "Feynman"),
            ("Capabilities", "Rule"),
        ):
            with self.subTest(field=field):
                source = pc.load_source()
                source[field].pop(key)
                with self.assertRaises(pc.ContractError):
                    pc.validate_contract(source)
                source = pc.load_source()
                source[field]["Unexpected"] = "extra"
                with self.assertRaises(pc.ContractError):
                    pc.validate_contract(source)

    def test_accepted_legacy_contract_still_validates(self):
        legacy = pc.load_pinned_legacy()
        self.assertEqual(pc.parse_wl(pc.build_validated_projection(legacy)), legacy)

    def test_revision_and_probe_are_bound(self):
        source = pc.load_source()
        bad = dict(source)
        bad["Probe"] = {"Input": "PROJECT_CONTRACT_PROBE", "Reply": "PC_OK_V999"}
        with self.assertRaises(pc.ContractError):
            pc.validate_contract(bad)

    def test_v10_fixture_is_content_address_pinned(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "project-contract-v10.wl"
            fixture.write_bytes(pc.LEGACY.read_bytes() + b"\n")
            with self.assertRaises(pc.ContractError):
                pc.load_pinned_legacy(fixture)

    def test_render_rejects_oversize_before_overwriting_projection(self):
        source = pc.load_source()
        bad = dict(source)
        bad["Permission"] = "x" * 9000
        with tempfile.TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "contract.yaml"
            projection_path = Path(tmp) / "project-settings.txt"
            source_path.write_text(
                pc.yaml.dump(
                    bad,
                    Dumper=pc._IndentedSafeDumper,
                    sort_keys=False,
                    allow_unicode=True,
                    width=120,
                ),
                encoding="utf-8",
            )
            projection_path.write_text("sentinel", encoding="utf-8")
            with self.assertRaises(pc.ContractError):
                pc.render_file(source_path, projection_path)
            self.assertEqual(projection_path.read_text(encoding="utf-8"), "sentinel")

    def test_formal_model_passes_deterministic_invariants(self):
        data = json.loads(formal.MODEL.read_text(encoding="utf-8"))
        receipt = formal.verify_model(data)
        self.assertEqual(receipt["status"], "PASS")
        self.assertEqual(receipt["revision"], "2026-12-github-routing-v13")

    def test_formal_rejects_noninteger_deltas(self):
        data = json.loads(formal.MODEL.read_text(encoding="utf-8"))
        for value in (False, 0.0):
            for target in ("transition", "declared"):
                with self.subTest(value=value, target=target):
                    bad = copy.deepcopy(data)
                    if target == "transition":
                        next(e for e in bad["transitions"] if e["progress_delta"] == 0)["progress_delta"] = value
                    else:
                        bad["fallback_progress"]["other_edge_delta"] = value
                    with self.assertRaises(formal.FormalError):
                        formal.verify_model(bad)

    def test_formal_rejects_non_decreasing_fallback_progress(self):
        data = json.loads(formal.MODEL.read_text(encoding="utf-8"))
        bad = copy.deepcopy(data)
        progress = bad["fallback_progress"]
        progress["return_delta"] = 0
        ret = progress["return_edge"]
        for edge in bad["transitions"]:
            if edge["from"] == ret["from"] and edge["to"] == ret["to"]:
                edge["progress_delta"] = 0
        with self.assertRaises(formal.FormalError):
            formal.verify_model(bad)

    def test_formal_rejects_missing_fallback_exhaustion_exit(self):
        data = json.loads(formal.MODEL.read_text(encoding="utf-8"))
        bad = copy.deepcopy(data)
        exhausted = bad["fallback_progress"]["exhausted_edge"]
        bad["transitions"] = [
            edge for edge in bad["transitions"]
            if not (
                edge["from"] == exhausted["from"]
                and edge["to"] == exhausted["to"]
            )
        ]
        with self.assertRaises(formal.FormalError):
            formal.verify_model(bad)

    def test_cli_validate(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "project_contract.py"), "validate"],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["revision"], "2026-12-github-routing-v13")
        self.assertEqual(receipt["probe"], "PC_OK_V13")
        self.assertLessEqual(receipt["projection_chars"], 8000)


if __name__ == "__main__":
    unittest.main()
