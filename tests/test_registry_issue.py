import copy
import unittest

from tools.registry_doctor import (
    DRIFT_ISSUE_TITLE,
    GitHubNotFound,
    GitHubUnavailable,
    ensure_drift_issue,
    render_drift_issue_body,
)


class FakeTransport:
    def __init__(self, responses):
        self.responses = dict(responses)
        self.calls = []

    def request(self, method, path, body=None):
        self.calls.append((method, path, copy.deepcopy(body)))
        key = (method, path)
        if key not in self.responses:
            raise AssertionError(f"unexpected request: {method} {path}")
        value = self.responses[key]
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)


def drift_report():
    return {
        "status": "DECLARED_DRIFT",
        "owner": "TeaShaman-cyber",
        "declared": [
            {
                "id": "theseus-needle-lab",
                "repository": "TeaShaman-cyber/theseus-needle-lab",
                "status": "DECLARED_DRIFT",
                "drift": ["missing topic: needle"],
                "observed": {},
            },
            {
                "id": "theseus-tech-review-graph",
                "repository": "TeaShaman-cyber/theseus-tech-review-graph",
                "status": "DECLARED_DRIFT",
                "drift": ["missing managed label: kind:research"],
                "observed": {},
            },
        ],
        "candidates": [],
        "unreachable": [],
    }


class RegistryIssueTests(unittest.TestCase):
    repository = "TeaShaman-cyber/theseus-research"
    issue_path = "/repos/TeaShaman-cyber/theseus-research/issues/7"
    comment_path = issue_path + "/comments"
    readback_path = "/repos/TeaShaman-cyber/theseus-research/issues/comments/55"

    def responses(self):
        return {
            ("GET", self.issue_path): {
                "number": 7, "title": DRIFT_ISSUE_TITLE, "state": "open",
                "html_url": "https://github.com/TeaShaman-cyber/theseus-research/issues/7",
            },
            ("POST", self.comment_path): {"id": 55},
            ("GET", self.readback_path): {
                "id": 55, "body": render_drift_issue_body(drift_report()),
                "html_url": "https://github.com/TeaShaman-cyber/theseus-research/issues/7#issuecomment-55",
            },
        }

    def test_existing_canonical_issue_gets_one_verified_comment(self):
        transport = FakeTransport(self.responses())
        result = ensure_drift_issue(self.repository, drift_report(), transport)
        self.assertEqual("commented", result["action"])
        self.assertEqual(7, result["issue_number"])
        posts = [call for call in transport.calls if call[0] == "POST"]
        self.assertEqual(1, len(posts))
        self.assertEqual(self.comment_path, posts[0][1])
        self.assertIn("This issue is a drift report. It does not declare any repository part of Theseus.",
                      posts[0][2]["body"])
        self.assertIn(("GET", self.readback_path, None), transport.calls)

    def test_sequential_reports_reuse_same_target(self):
        transport = FakeTransport(self.responses())
        for _ in range(2):
            self.assertEqual(7, ensure_drift_issue(
                self.repository, drift_report(), transport)["issue_number"])
        posts = [call for call in transport.calls if call[0] == "POST"]
        self.assertEqual([self.comment_path, self.comment_path], [call[1] for call in posts])

    def test_multiple_drift_entries_are_in_one_report(self):
        transport = FakeTransport(self.responses())
        ensure_drift_issue(self.repository, drift_report(), transport)
        posts = [call for call in transport.calls if call[0] == "POST"]
        self.assertEqual(1, len(posts))
        self.assertIn("theseus-needle-lab", posts[0][2]["body"])
        self.assertIn("theseus-tech-review-graph", posts[0][2]["body"])

    def test_malformed_readback_id_is_not_success(self):
        responses = self.responses()
        responses[("GET", self.readback_path)]["id"] = True
        with self.assertRaisesRegex(GitHubUnavailable, "readback"):
            ensure_drift_issue(self.repository, drift_report(), FakeTransport(responses))

    def test_missing_issue_is_not_created(self):
        transport = FakeTransport({("GET", self.issue_path): GitHubNotFound("missing")})
        with self.assertRaises(GitHubNotFound):
            ensure_drift_issue(self.repository, drift_report(), transport)
        self.assertEqual([("GET", self.issue_path, None)], transport.calls)

    def test_invalid_or_closed_target_is_not_replaced(self):
        for changes in (
            {"state": "closed"}, {"title": "different"}, {"number": 8},
            {"number": True}, {"html_url": "https://example/7"},
            {"pull_request": {}},
        ):
            with self.subTest(changes=changes):
                responses = self.responses()
                responses[("GET", self.issue_path)].update(changes)
                transport = FakeTransport(responses)
                with self.assertRaises(GitHubUnavailable):
                    ensure_drift_issue(self.repository, drift_report(), transport)
                self.assertEqual([("GET", self.issue_path, None)], transport.calls)

    def test_comment_readback_mismatch_is_not_success(self):
        responses = self.responses()
        responses[("GET", self.readback_path)]["body"] = "wrong body"
        transport = FakeTransport(responses)
        with self.assertRaisesRegex(GitHubUnavailable, "readback"):
            ensure_drift_issue(self.repository, drift_report(), transport)

    def test_invalid_comment_response_is_not_success(self):
        for value in (True, 0, "55"):
            with self.subTest(value=value):
                responses = self.responses()
                responses[("POST", self.comment_path)] = {"id": value}
                with self.assertRaises(GitHubUnavailable):
                    ensure_drift_issue(self.repository, drift_report(), FakeTransport(responses))

    def test_wrong_repository_refuses_without_transport(self):
        transport = FakeTransport({})
        with self.assertRaises(ValueError):
            ensure_drift_issue("owner/other", drift_report(), transport)
        self.assertEqual([], transport.calls)

    def test_pass_refuses_write_before_transport_call(self):
        transport = FakeTransport({})
        with self.assertRaisesRegex(ValueError, "drift issue write not allowed for PASS"):
            ensure_drift_issue(self.repository, {"status": "PASS"}, transport)
        self.assertEqual([], transport.calls)

    def test_unreachable_refuses_write_before_transport_call(self):
        transport = FakeTransport({})
        with self.assertRaisesRegex(ValueError, "drift issue write not allowed for UNREACHABLE"):
            ensure_drift_issue(self.repository, {"status": "UNREACHABLE"}, transport)
        self.assertEqual([], transport.calls)

    def test_body_is_deterministic_and_contains_candidate_warning(self):
        report = drift_report()
        report["status"] = "CANDIDATE_UNDECLARED"
        report["candidates"] = [{"full_name": "TeaShaman-cyber/theseus-new-lab"}]
        first = render_drift_issue_body(report)
        self.assertEqual(first, render_drift_issue_body(report))
        self.assertIn("theseus-new-lab", first)
        self.assertIn("does not declare any repository part of Theseus", first)


if __name__ == "__main__":
    unittest.main()
