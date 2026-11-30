import unittest

from tools.reviewer_trace import assemble

REPO = "TeaShaman-cyber/theseus-dreaming-worker"
HEAD, BASE, MERGE, OTHER = (c * 40 for c in "abcd")


def fixture():
    return {
        "pull": {
            "number": 151, "merged": True, "merge_commit_sha": MERGE,
            "head": {"sha": HEAD},
            "base": {"sha": BASE, "repo": {"full_name": REPO, "private": False}},
        },
        "checks": [
            {"id": 1, "name": "verify", "head_sha": HEAD, "status": "completed", "conclusion": "success"},
            {"id": 2, "name": "verify", "head_sha": OTHER, "status": "completed", "conclusion": "success"},
        ],
        "codex": {"head_sha": HEAD, "reviewed_commit": HEAD, "status": "CLEAN"},
        "sonar": {"project": "TeaShaman-cyber_theseus-dreaming-worker", "analyses": [
            {"key": "base-analysis", "revision": BASE, "date": "2026-11-30T09:00:00Z"},
            {"key": "merge-analysis", "revision": MERGE, "date": "2026-11-30T10:00:00Z"},
            {"key": "other-analysis", "revision": OTHER, "date": "2026-11-30T11:00:00Z"},
        ]},
        "traces": [
            {"repository": REPO, "pr": 151, "head_sha": HEAD, "trace_id": "trace-1",
             "scope": "SYNTHETIC_FIXTURE", "provider": "synthetic", "model": "fixture",
             "status": "LENGTH_LIMIT", "input": "not copied"},
        ],
    }


class ReviewerTraceTests(unittest.TestCase):
    def test_exact_join_and_no_inferred_label(self):
        row = assemble(fixture())
        self.assertEqual(row["identity"]["head_sha"], HEAD)
        self.assertEqual([x["id"] for x in row["checks"]], [1])
        self.assertEqual(row["codex"]["status"], "CLEAN")
        self.assertEqual(row["sonar"]["head"], [])
        self.assertEqual(row["sonar"]["post_merge"][0]["revision"], MERGE)
        self.assertEqual(row["traces"][0]["status"], "LENGTH_LIMIT")
        self.assertNotIn("input", row["traces"][0])
        self.assertEqual(row["training_label"], "UNADJUDICATED")

    def test_missing_trace_and_stale_review_are_not_clean(self):
        data = fixture()
        data["traces"] = []
        data["codex"]["reviewed_commit"] = OTHER
        row = assemble(data)
        self.assertEqual(row["trace_coverage"], "UNKNOWN")
        self.assertEqual(row["codex"]["status"], "STALE")
        self.assertEqual(row["training_label"], "UNADJUDICATED")

    def test_wrong_project_rejected(self):
        data = fixture()
        data["sonar"]["project"] = "other"
        with self.assertRaises(ValueError):
            assemble(data)

    def test_wrong_repo_and_private_trace_not_joined(self):
        data = fixture()
        data["traces"].append(dict(data["traces"][0], repository="other/repo", trace_id="wrong"))
        data["traces"].append(dict(data["traces"][0], scope="PRIVATE", trace_id="private"))
        self.assertEqual([x["trace_id"] for x in assemble(data)["traces"]], ["trace-1"])

    def test_private_repository_refused(self):
        data = fixture()
        data["pull"]["base"]["repo"]["private"] = True
        with self.assertRaises(ValueError):
            assemble(data)

    def test_open_pr_merge_sha_is_not_a_promotion(self):
        data = fixture()
        data["pull"]["merged"] = False
        self.assertEqual(assemble(data)["sonar"]["post_merge"], [])

    def test_incomplete_review_not_promoted_to_clean(self):
        data = fixture()
        data["codex"] = {"head_sha": HEAD, "reviewed_commit": HEAD, "status": "PENDING"}
        self.assertEqual(assemble(data)["codex"]["status"], "PENDING")

    def test_reject_short_sha(self):
        data = fixture()
        data["pull"]["head"]["sha"] = HEAD[:7]
        with self.assertRaises(ValueError):
            assemble(data)
