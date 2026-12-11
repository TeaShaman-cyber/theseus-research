import copy
import json
from http.client import IncompleteRead
import unittest
from unittest import mock
from pathlib import Path
from urllib.parse import quote_plus

from tools.registry_contract import MANAGED_LABELS, load_registry, public_lines
from tools.registry_doctor import (
    GitHubNotFound,
    GitHubUnavailable,
    UrllibGitHubTransport,
    discover_candidates,
    run_doctor,
)

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "registry" / "research-lines.json"


class FakeTransport:
    def __init__(self, responses):
        self.responses = dict(responses)
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        key = (method, path)
        if key not in self.responses:
            raise AssertionError(f"unexpected request: {method} {path}")
        value = self.responses[key]
        if isinstance(value, BaseException):
            raise value
        return copy.deepcopy(value)


def search_path(owner="TeaShaman-cyber"):
    query = f"user:{owner} theseus in:name,description is:public"
    return f"/search/repositories?q={quote_plus(query)}&per_page=100"


def healthy_responses(document, candidates=None):
    responses = {}
    for line in public_lines(document):
        repository = line["repository"]
        owner, repo = repository.split("/", 1)
        base = f"/repos/{owner}/{repo}"
        responses[("GET", base)] = {
            "full_name": repository,
            "private": False,
            "description": f"Observed metadata for {repo}",
        }
        responses[("GET", f"{base}/topics")] = {"names": list(line["topics"])}
        responses[("GET", f"{base}/labels?per_page=100")] = [
            {"name": name} for name in MANAGED_LABELS
        ]
        responses[("GET", f"{base}/releases?per_page=100")] = []
    responses[("GET", search_path())] = {"items": candidates or []}
    return responses


class RegistryDoctorTests(unittest.TestCase):
    def setUp(self):
        self.document = load_registry(REGISTRY)

    def _run(self, responses=None):
        transport = FakeTransport(responses or healthy_responses(self.document))
        return run_doctor(self.document, "TeaShaman-cyber", transport), transport

    def test_missing_managed_topic_reports_declared_drift(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-needle-lab/topics"
        responses[("GET", path)]["names"].remove("needle")
        report, _ = self._run(responses)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        needle = next(x for x in report["declared"] if x["id"] == "theseus-needle-lab")
        self.assertIn("missing topic: needle", needle["drift"])

    def test_unrelated_local_topic_is_informational_not_drift(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-needle-lab/topics"
        responses[("GET", path)]["names"].append("python")
        report, _ = self._run(responses)
        self.assertEqual("PASS", report["status"])
        needle = next(x for x in report["declared"] if x["id"] == "theseus-needle-lab")
        self.assertIn("python", needle["observed"]["unmanaged_topics"])

    def test_role_topic_from_another_declared_line_is_managed_drift(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-needle-lab/topics"
        responses[("GET", path)]["names"].append("memory")
        report, _ = self._run(responses)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        needle = next(x for x in report["declared"] if x["id"] == "theseus-needle-lab")
        self.assertIn("unexpected managed topic: memory", needle["drift"])

    def test_missing_managed_label_reports_declared_drift(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-research/labels?per_page=100"
        responses[("GET", path)] = [{"name": name} for name in MANAGED_LABELS[:-1]]
        report, _ = self._run(responses)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        root = next(x for x in report["declared"] if x["id"] == "theseus-research")
        self.assertIn("missing managed label: evidence:required", root["drift"])

    def test_stale_label_in_managed_namespace_reports_declared_drift(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-research/labels?per_page=100"
        responses[("GET", path)].extend(
            [{"name": "kind:legacy"}, {"name": "scope:old"}, {"name": "evidence:optional"}]
        )
        report, _ = self._run(responses)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        root = next(x for x in report["declared"] if x["id"] == "theseus-research")
        self.assertIn("unexpected managed label: kind:legacy", root["drift"])
        self.assertIn("unexpected managed label: scope:old", root["drift"])
        self.assertIn("unexpected managed label: evidence:optional", root["drift"])

    def test_unrelated_local_label_remains_informational(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-research/labels?per_page=100"
        responses[("GET", path)].append({"name": "local-note"})
        report, _ = self._run(responses)
        self.assertEqual("PASS", report["status"])

    def test_managed_labels_are_collected_across_all_pages_before_drift(self):
        responses = healthy_responses(self.document)
        base = "/repos/TeaShaman-cyber/theseus-research"
        first = f"{base}/labels?per_page=100"
        second = f"{base}/labels?per_page=100&page=2"
        responses[("GET", first)] = [{"name": f"unmanaged-{n}"} for n in range(100)]
        responses[("GET", second)] = [{"name": name} for name in MANAGED_LABELS]
        report, transport = self._run(responses)
        self.assertEqual("PASS", report["status"])
        root = next(x for x in report["declared"] if x["id"] == "theseus-research")
        self.assertFalse(any(item.startswith("missing managed label:") for item in root["drift"]))
        self.assertIn(("GET", second, None), transport.calls)

    def test_private_declared_repository_stops_before_private_metadata_queries(self):
        responses = healthy_responses(self.document)
        base = "/repos/TeaShaman-cyber/theseus-needle-lab"
        responses[("GET", base)] = {
            "full_name": "TeaShaman-cyber/theseus-needle-lab",
            "private": True,
            "description": "private metadata must not enter the report",
        }
        report, transport = self._run(responses)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        needle = next(
            x for x in report["declared"] if x["id"] == "theseus-needle-lab"
        )
        self.assertEqual(["repository unexpectedly private"], needle["drift"])
        self.assertEqual({"private": True}, needle["observed"])
        queried_paths = {path for method, path, _ in transport.calls if method == "GET"}
        self.assertNotIn(f"{base}/topics", queried_paths)
        self.assertNotIn(f"{base}/labels?per_page=100", queried_paths)
        self.assertNotIn(f"{base}/releases?per_page=100", queried_paths)

    def test_missing_repository_is_drift_not_deletion(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-session-search-lab"
        responses[("GET", path)] = GitHubNotFound("not found")
        before = json.dumps(self.document, sort_keys=True)
        report, _ = self._run(responses)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        self.assertEqual(before, json.dumps(self.document, sort_keys=True))
        line = next(x for x in report["declared"] if x["id"] == "theseus-session-search-lab")
        self.assertIn("repository missing", line["drift"])


    def test_incomplete_http_response_is_unreachable(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                raise IncompleteRead(b"{", 10)

        transport = UrllibGitHubTransport(token="test", timeout=1)
        with mock.patch("tools.registry_doctor.urlopen", return_value=Response()):
            with self.assertRaisesRegex(GitHubUnavailable, "GitHub request failed"):
                transport.request("GET", "/repos/TeaShaman-cyber/theseus-research")

    def test_api_failure_is_unreachable_not_absence_or_pass(self):
        responses = healthy_responses(self.document)
        path = "/repos/TeaShaman-cyber/theseus-research/topics"
        responses[("GET", path)] = GitHubUnavailable("timeout")
        report, _ = self._run(responses)
        self.assertEqual("UNREACHABLE", report["status"])
        self.assertTrue(report["unreachable"])

    def test_undeclared_candidate_is_advisory_and_does_not_mutate_registry(self):
        candidate = {
            "full_name": "TeaShaman-cyber/theseus-new-lab",
            "name": "theseus-new-lab",
            "description": "Possible Theseus experiment",
            "private": False,
        }
        before = json.dumps(self.document, sort_keys=True)
        report, _ = self._run(healthy_responses(self.document, [candidate]))
        self.assertEqual("CANDIDATE_UNDECLARED", report["status"])
        self.assertEqual(["TeaShaman-cyber/theseus-new-lab"], [x["full_name"] for x in report["candidates"]])
        self.assertEqual(before, json.dumps(self.document, sort_keys=True))

    def test_reviewed_superseded_candidate_remains_visible_without_unresolved_drift(self):
        old = "TeaShaman-cyber/theseus-local-lab"
        disposition = {
            "repository": old,
            "successor": "TeaShaman-cyber/local-lab",
            "pushed_at": "2026-10-30T05:06:19Z",
            "evidence": "https://github.com/TeaShaman-cyber/local-lab/blob/818d7d58ae87bc1985b5d4a72cb4f01d95c6cde0/README.md",
        }
        candidate = {"full_name": old, "private": False, "pushed_at": disposition["pushed_at"]}
        responses = healthy_responses(self.document, [candidate])
        responses[("GET", f"/repos/{old}")] = candidate
        transport = FakeTransport(responses)
        report = run_doctor(self.document, "TeaShaman-cyber", transport, dispositions=[disposition])
        self.assertEqual("PASS", report["status"])
        self.assertEqual([], report["candidates"])
        self.assertEqual(old, report["reviewed_candidates"][0]["full_name"])
        self.assertEqual(disposition, report["reviewed_candidates"][0]["disposition"])

    def test_superseded_candidate_reopens_when_push_changes_or_is_unknown(self):
        old = "TeaShaman-cyber/theseus-local-lab"
        disposition = {
            "repository": old,
            "successor": "TeaShaman-cyber/local-lab",
            "pushed_at": "2026-10-30T05:06:19Z",
            "evidence": "https://github.com/TeaShaman-cyber/local-lab/blob/818d7d58ae87bc1985b5d4a72cb4f01d95c6cde0/README.md",
        }
        for pushed_at in ("2026-12-11T00:00:00Z", None):
            with self.subTest(pushed_at=pushed_at):
                candidate = {"full_name": old, "private": False, "pushed_at": pushed_at}
                report = run_doctor(self.document, "TeaShaman-cyber", FakeTransport(
                    healthy_responses(self.document, [candidate])), dispositions=[disposition])
                self.assertEqual("CANDIDATE_UNDECLARED", report["status"])
                self.assertEqual(old, report["candidates"][0]["full_name"])
                self.assertEqual([], report["reviewed_candidates"])

    def test_reviewed_candidate_never_masks_new_candidate_or_declared_drift(self):
        old = "TeaShaman-cyber/theseus-local-lab"
        disposition = {
            "repository": old, "successor": "TeaShaman-cyber/local-lab",
            "pushed_at": "2026-10-30T05:06:19Z",
            "evidence": "https://github.com/TeaShaman-cyber/local-lab/blob/818d7d58ae87bc1985b5d4a72cb4f01d95c6cde0/README.md",
        }
        candidates = [
            {"full_name": old, "pushed_at": disposition["pushed_at"]},
            {"full_name": "TeaShaman-cyber/new-research"},
        ]
        responses = healthy_responses(self.document, candidates)
        responses[("GET", f"/repos/{old}")] = {**candidates[0], "private": False}
        report = run_doctor(self.document, "TeaShaman-cyber", FakeTransport(responses), dispositions=[disposition])
        self.assertEqual("CANDIDATE_UNDECLARED", report["status"])
        self.assertEqual(["TeaShaman-cyber/new-research"], [x["full_name"] for x in report["candidates"]])
        responses[("GET", "/repos/TeaShaman-cyber/theseus-research/topics")]["names"] = []
        report = run_doctor(self.document, "TeaShaman-cyber", FakeTransport(responses), dispositions=[disposition])
        self.assertEqual("DECLARED_DRIFT", report["status"])

    def test_stale_search_result_cannot_hide_reactivated_legacy_repository(self):
        old = "TeaShaman-cyber/theseus-local-lab"
        disposition = {
            "repository": old, "successor": "TeaShaman-cyber/local-lab",
            "pushed_at": "2026-10-30T05:06:19Z",
            "evidence": "https://github.com/TeaShaman-cyber/local-lab/blob/818d7d58ae87bc1985b5d4a72cb4f01d95c6cde0/README.md",
        }
        candidate = {"full_name": old, "private": False, "pushed_at": disposition["pushed_at"]}
        responses = healthy_responses(self.document, [candidate])
        responses[("GET", f"/repos/{old}")] = {**candidate, "pushed_at": "2026-12-11T00:00:00Z"}
        report = run_doctor(self.document, "TeaShaman-cyber", FakeTransport(responses), dispositions=[disposition])
        self.assertEqual("CANDIDATE_UNDECLARED", report["status"])
        self.assertEqual([], report["reviewed_candidates"])
        responses[("GET", f"/repos/{old}")] = GitHubUnavailable("timeout")
        report = run_doctor(self.document, "TeaShaman-cyber", FakeTransport(responses), dispositions=[disposition])
        self.assertEqual("UNREACHABLE", report["status"])

    def test_declared_candidate_is_filtered_out(self):
        declared = {line["repository"] for line in public_lines(self.document)}
        responses = {("GET", search_path()): {"items": [{"full_name": "TeaShaman-cyber/theseus-needle-lab"}]}}
        transport = FakeTransport(responses)
        self.assertEqual([], discover_candidates("TeaShaman-cyber", declared, transport))


    def test_private_candidate_is_filtered_even_if_search_returns_it(self):
        declared = {line["repository"] for line in public_lines(self.document)}
        candidate = {
            "full_name": "TeaShaman-cyber/theseus-private-lab",
            "name": "theseus-private-lab",
            "description": "Private experiment",
            "private": True,
        }
        responses = {("GET", search_path()): {"items": [candidate], "incomplete_results": False}}
        transport = FakeTransport(responses)
        self.assertEqual([], discover_candidates("TeaShaman-cyber", declared, transport))

    def test_candidate_search_paginates_before_declaring_completion(self):
        declared = {line["repository"] for line in public_lines(self.document)}
        first_page = [
            {
                "full_name": repository,
                "name": repository.split("/", 1)[1],
                "description": "declared",
                "private": False,
            }
            for repository in sorted(declared)
        ]
        first_page.extend(
            {
                "full_name": f"TeaShaman-cyber/unrelated-{index}",
                "name": f"unrelated-{index}",
                "description": "not declared",
                "private": False,
            }
            for index in range(100 - len(first_page))
        )
        candidate = {
            "full_name": "TeaShaman-cyber/theseus-page-two-lab",
            "name": "theseus-page-two-lab",
            "description": "second page candidate",
            "private": False,
        }
        responses = {
            ("GET", search_path()): {
                "items": first_page,
                "incomplete_results": False,
                "total_count": 101,
            },
            ("GET", f"{search_path()}&page=2"): {
                "items": [candidate],
                "incomplete_results": False,
                "total_count": 101,
            },
        }
        transport = FakeTransport(responses)
        candidates = discover_candidates("TeaShaman-cyber", declared, transport)
        self.assertIn(
            "TeaShaman-cyber/theseus-page-two-lab",
            [item["full_name"] for item in candidates],
        )
        self.assertIn(("GET", f"{search_path()}&page=2", None), transport.calls)

    def test_candidate_search_over_github_cap_is_unreachable(self):
        declared = {line["repository"] for line in public_lines(self.document)}
        responses = {}
        for page in range(1, 11):
            path = search_path() if page == 1 else f"{search_path()}&page={page}"
            responses[("GET", path)] = {
                "items": [
                    {
                        "full_name": f"TeaShaman-cyber/theseus-candidate-{page}-{index}",
                        "name": f"theseus-candidate-{page}-{index}",
                        "description": "candidate",
                        "private": False,
                    }
                    for index in range(100)
                ],
                "incomplete_results": False,
                "total_count": 1001,
            }
        transport = FakeTransport(responses)
        with self.assertRaisesRegex(
            GitHubUnavailable,
            "repository search exceeds GitHub 1000-result cap",
        ):
            discover_candidates("TeaShaman-cyber", declared, transport)

    def test_incomplete_candidate_search_is_unreachable(self):
        responses = healthy_responses(self.document)
        responses[("GET", search_path())] = {"items": [], "incomplete_results": True}
        report, _ = self._run(responses)
        self.assertEqual("UNREACHABLE", report["status"])
        self.assertTrue(any(x["id"] == "candidate-search" for x in report["unreachable"]))

    def test_checkpoint_policy_allows_zero_releases(self):
        report, _ = self._run()
        self.assertEqual("PASS", report["status"])

    def test_none_policy_with_release_reports_drift_but_never_creates_release(self):
        document = copy.deepcopy(self.document)
        line = next(x for x in document["lines"] if x["id"] == "theseus-needle-lab")
        line["release_policy"] = "none"
        responses = healthy_responses(document)
        path = "/repos/TeaShaman-cyber/theseus-needle-lab/releases?per_page=100"
        responses[("GET", path)] = [{"id": 1, "tag_name": "v0.1"}]
        transport = FakeTransport(responses)
        report = run_doctor(document, "TeaShaman-cyber", transport)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        self.assertTrue(all(method == "GET" for method, _, _ in transport.calls))
        needle = next(x for x in report["declared"] if x["id"] == "theseus-needle-lab")
        self.assertIn("release policy none but 1 release(s) observed", needle["drift"])

    def test_release_count_is_collected_across_all_pages(self):
        document = copy.deepcopy(self.document)
        line = next(x for x in document["lines"] if x["id"] == "theseus-needle-lab")
        line["release_policy"] = "none"
        responses = healthy_responses(document)
        base = "/repos/TeaShaman-cyber/theseus-needle-lab"
        first = f"{base}/releases?per_page=100"
        second = f"{base}/releases?per_page=100&page=2"
        responses[("GET", first)] = [
            {"id": index, "tag_name": f"v{index}"} for index in range(100)
        ]
        responses[("GET", second)] = [{"id": 100, "tag_name": "v100"}]
        transport = FakeTransport(responses)
        report = run_doctor(document, "TeaShaman-cyber", transport)
        self.assertEqual("DECLARED_DRIFT", report["status"])
        needle = next(x for x in report["declared"] if x["id"] == "theseus-needle-lab")
        self.assertEqual(101, needle["observed"]["release_count"])
        self.assertIn("release policy none but 101 release(s) observed", needle["drift"])
        self.assertIn(("GET", second, None), transport.calls)

    def test_read_only_doctor_uses_only_get_requests(self):
        report, transport = self._run()
        self.assertEqual("PASS", report["status"])
        self.assertTrue(transport.calls)
        self.assertTrue(all(method == "GET" for method, _, _ in transport.calls))


if __name__ == "__main__":
    unittest.main()

class RegistryDoctorWorkflowTests(unittest.TestCase):
    def test_workflow_is_weekly_manual_and_read_only(self):
        workflow = ROOT / ".github" / "workflows" / "registry-doctor.yml"
        text = workflow.read_text(encoding="utf-8")
        self.assertIn("schedule:", text)
        self.assertIn('cron: "17 6 * * 1"', text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("permissions:\n  contents: read", text)
        self.assertNotIn("issues: write", text)
        self.assertNotIn("--drift-issue write", text)
        self.assertRegex(text, r"actions/checkout@[0-9a-f]{40}")
        self.assertIn("python3 tools/check_registry.py doctor", text)
