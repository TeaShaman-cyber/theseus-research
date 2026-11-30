"""Read-only, metadata-only correlation for the bounded reviewer corpus pilot."""
import json
import re
import sys

REPOSITORY = "TeaShaman-cyber/theseus-dreaming-worker"
SONAR_PROJECT = "TeaShaman-cyber_theseus-dreaming-worker"
SAFE_SCOPES = {"SYNTHETIC_FIXTURE", "PUBLICATION_SAFE"}
REVIEW_STATES = {"CLEAN", "FINDINGS", "PENDING", "STALE", "UNAVAILABLE_QUOTA", "TIMEOUT"}
TRACE_STATES = {"COMPLETED", "LENGTH_LIMIT", "FAILED", "UNKNOWN", "PENDING"}


def sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
        raise ValueError("full lowercase commit SHA required")
    return value


def pick(row, fields):
    return {field: row[field] for field in fields}


def review(row, head):
    if not row:
        return {"status": "UNKNOWN"}
    if row.get("head_sha") != head:
        return {"status": "STALE"}
    status = row.get("status")
    if status not in REVIEW_STATES:
        return {"status": "UNKNOWN"}
    if status in {"CLEAN", "FINDINGS"} and row.get("reviewed_commit") != head:
        return {"status": "STALE"}
    return {"status": status, "reviewed_commit": row.get("reviewed_commit")}


def sonar_matches(rows, revision):
    if revision is None:
        return []
    return [pick(row, ("key", "revision", "date"))
            for row in rows if row.get("revision") == revision]


def trace_matches(rows, pr, head):
    return [
        pick(row, ("trace_id", "provider", "model", "status", "scope"))
        for row in rows
        if row.get("repository") == REPOSITORY
        and row.get("pr") == pr and row.get("head_sha") == head
        and row.get("scope") in SAFE_SCOPES
        and row.get("status") in TRACE_STATES
        and all(isinstance(row.get(k), str) and row[k] for k in ("trace_id", "provider", "model"))
    ]


def assemble(data):
    pull = data["pull"]
    repo = pull["base"]["repo"]
    if repo["full_name"] != REPOSITORY or repo["private"] is not False:
        raise ValueError("outside public pilot repository")
    pr = pull["number"]
    if type(pr) is not int or pr <= 0:
        raise ValueError("invalid PR number")
    head = sha(pull["head"]["sha"])
    base = sha(pull["base"]["sha"])
    merge = sha(pull["merge_commit_sha"]) if pull["merged"] is True else None
    sonar = data["sonar"]
    if sonar["project"] != SONAR_PROJECT:
        raise ValueError("Sonar project does not match pilot repository")
    analyses = sonar["analyses"]
    traces = trace_matches(data.get("traces", []), pr, head)
    return {
        "schema": "theseus.reviewer-trace.v1",
        "identity": {"repository": REPOSITORY, "pr": pr, "base_sha": base,
                     "head_sha": head, "merge_sha": merge},
        "checks": [pick(row, ("id", "name", "head_sha", "status", "conclusion"))
                   for row in data["checks"] if row.get("head_sha") == head],
        "codex": review(data.get("codex"), head),
        "sonar": {"project": SONAR_PROJECT, "base": sonar_matches(analyses, base),
                  "head": sonar_matches(analyses, head),
                  "post_merge": sonar_matches(analyses, merge)},
        "traces": traces,
        "trace_coverage": "OBSERVED" if traces else "UNKNOWN",
        "training_label": "UNADJUDICATED",
    }


if __name__ == "__main__":
    print(json.dumps(assemble(json.load(sys.stdin)), sort_keys=True))
