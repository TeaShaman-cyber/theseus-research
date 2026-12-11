from __future__ import annotations

import json
import os
from http.client import HTTPException
from typing import Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from tools.registry_contract import MANAGED_LABELS, public_lines, validate_candidate_dispositions


class GitHubUnavailable(RuntimeError):
    pass


class GitHubNotFound(GitHubUnavailable):
    pass


class GitHubTransport:
    def request(self, method: str, path: str, body: object | None = None) -> object:
        raise NotImplementedError


class UrllibGitHubTransport(GitHubTransport):
    def __init__(self, token: str | None = None, timeout: int = 15):
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        self.timeout = timeout

    def request(self, method: str, path: str, body: object | None = None) -> object:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "theseus-registry-doctor/1",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(
            f"https://api.github.com{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except HTTPError as exc:
            if exc.code == 404:
                raise GitHubNotFound(f"GitHub object not found: {path}") from exc
            raise GitHubUnavailable(f"GitHub HTTP {exc.code}: {method} {path}") from exc
        except (HTTPException, URLError, TimeoutError, OSError) as exc:
            raise GitHubUnavailable(f"GitHub request failed: {method} {path}: {exc}") from exc

        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GitHubUnavailable(f"GitHub returned non-JSON response: {method} {path}") from exc


def _repo_paths(repository: str) -> tuple[str, str]:
    owner, repo = repository.split("/", 1)
    return owner, f"/repos/{owner}/{repo}"


def _paginated_list(transport: GitHubTransport, path: str) -> list[object]:
    items: list[object] = []
    page = 1
    while True:
        page_path = path if page == 1 else f"{path}&page={page}"
        payload = transport.request("GET", page_path)
        if not isinstance(payload, list):
            raise GitHubUnavailable(f"unexpected paginated list payload: {page_path}")
        items.extend(payload)
        if len(payload) < 100:
            return items
        page += 1


def observe_declared_line(
    line: Mapping[str, object],
    transport: GitHubTransport,
    managed_topics: set[str] | None = None,
) -> dict[str, object]:
    line_id = str(line["id"])
    repository = line.get("repository")
    if not isinstance(repository, str):
        return {
            "id": line_id,
            "status": "PASS",
            "drift": [],
            "observed": {"visibility": line.get("visibility"), "repository": None},
        }

    _, base = _repo_paths(repository)
    try:
        metadata = transport.request("GET", base)
    except GitHubNotFound:
        return {
            "id": line_id,
            "repository": repository,
            "status": "DECLARED_DRIFT",
            "drift": ["repository missing"],
            "observed": {"repository": None},
        }

    if not isinstance(metadata, Mapping):
        raise GitHubUnavailable(f"unexpected repository metadata shape: {repository}")
    if bool(metadata.get("private")):
        return {
            "id": line_id,
            "repository": repository,
            "status": "DECLARED_DRIFT",
            "drift": ["repository unexpectedly private"],
            "observed": {"private": True},
        }

    topics_payload = transport.request("GET", f"{base}/topics")
    labels_payload = _paginated_list(transport, f"{base}/labels?per_page=100")
    releases_payload = _paginated_list(transport, f"{base}/releases?per_page=100")

    if not isinstance(topics_payload, Mapping) or not isinstance(topics_payload.get("names"), list):
        raise GitHubUnavailable(f"unexpected topics payload: {repository}")
    if not isinstance(labels_payload, list):
        raise GitHubUnavailable(f"unexpected labels payload: {repository}")
    if not isinstance(releases_payload, list):
        raise GitHubUnavailable(f"unexpected releases payload: {repository}")

    expected_topics = set(str(topic) for topic in line.get("topics", []))
    observed_topics = set(str(topic) for topic in topics_payload["names"])
    missing_topics = sorted(expected_topics - observed_topics)
    managed_topic_vocabulary = managed_topics or set()
    unexpected_managed_topics = sorted(
        topic
        for topic in observed_topics - expected_topics
        if topic in managed_topic_vocabulary
        or topic == "theseus"
        or topic.startswith("theseus-")
    )
    unmanaged_topics = sorted(
        topic
        for topic in observed_topics - expected_topics
        if topic not in unexpected_managed_topics
    )

    observed_labels = {
        str(item.get("name"))
        for item in labels_payload
        if isinstance(item, Mapping) and isinstance(item.get("name"), str)
    }
    missing_labels = [name for name in MANAGED_LABELS if name not in observed_labels]
    managed_label_prefixes = {name.split(":", 1)[0] + ":" for name in MANAGED_LABELS if ":" in name}
    unexpected_managed_labels = sorted(
        label
        for label in observed_labels - set(MANAGED_LABELS)
        if any(label.startswith(prefix) for prefix in managed_label_prefixes)
    )

    drift: list[str] = []
    if metadata.get("full_name") != repository:
        drift.append(f"repository identity mismatch: {metadata.get('full_name')}")
    drift.extend(f"missing topic: {topic}" for topic in missing_topics)
    drift.extend(f"unexpected managed topic: {topic}" for topic in unexpected_managed_topics)
    drift.extend(f"missing managed label: {label}" for label in missing_labels)
    drift.extend(
        f"unexpected managed label: {label}" for label in unexpected_managed_labels
    )

    release_policy = line.get("release_policy")
    release_count = len(releases_payload)
    if release_policy == "none" and release_count:
        drift.append(f"release policy none but {release_count} release(s) observed")

    return {
        "id": line_id,
        "repository": repository,
        "status": "DECLARED_DRIFT" if drift else "PASS",
        "drift": drift,
        "observed": {
            "full_name": metadata.get("full_name"),
            "private": bool(metadata.get("private")),
            "description": metadata.get("description"),
            "topics": sorted(observed_topics),
            "unmanaged_topics": unmanaged_topics,
            "labels": sorted(observed_labels),
            "release_count": release_count,
        },
    }


def discover_candidates(
    owner: str, declared: set[str], transport: GitHubTransport
) -> list[dict[str, object]]:
    query = quote_plus(f"user:{owner} theseus in:name,description is:public")
    candidates: list[dict[str, object]] = []
    page = 1

    while True:
        base_path = f"/search/repositories?q={query}&per_page=100"
        path = base_path if page == 1 else f"{base_path}&page={page}"
        payload = transport.request("GET", path)
        if not isinstance(payload, Mapping) or not isinstance(payload.get("items"), list):
            raise GitHubUnavailable("unexpected repository search payload")
        if payload.get("incomplete_results") is True:
            raise GitHubUnavailable("incomplete repository search results")

        items = payload["items"]
        for item in items:
            if not isinstance(item, Mapping):
                continue
            full_name = item.get("full_name")
            if item.get("private") is True:
                continue
            if not isinstance(full_name, str) or full_name in declared:
                continue
            candidates.append(
                {
                    "full_name": full_name,
                    "name": item.get("name"),
                    "description": item.get("description"),
                    "private": bool(item.get("private")),
                    "pushed_at": item.get("pushed_at"),
                }
            )

        total_count = payload.get("total_count")
        if isinstance(total_count, int) and page * 100 >= total_count:
            break
        if len(items) < 100:
            break
        if page >= 10:
            raise GitHubUnavailable("repository search exceeds GitHub 1000-result cap")
        page += 1

    return sorted(candidates, key=lambda item: str(item["full_name"]))


def run_doctor(
    document: Mapping[str, object], owner: str, transport: GitHubTransport,
    *, dispositions: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    dispositions = [] if dispositions is None else dispositions
    errors = validate_candidate_dispositions(document, dispositions)
    if errors:
        raise ValueError("; ".join(errors))
    declared_results: list[dict[str, object]] = []
    unreachable: list[dict[str, str]] = []

    public = public_lines(document)
    managed_topics = {
        str(topic)
        for line in public
        for topic in line.get("topics", [])
        if isinstance(topic, str)
    }
    for line in public:
        try:
            declared_results.append(observe_declared_line(line, transport, managed_topics))
        except GitHubUnavailable as exc:
            line_id = str(line.get("id"))
            repository = str(line.get("repository"))
            unreachable.append({"id": line_id, "repository": repository, "error": str(exc)})
            declared_results.append(
                {
                    "id": line_id,
                    "repository": repository,
                    "status": "UNREACHABLE",
                    "drift": [],
                    "observed": {},
                }
            )

    declared_repositories = {
        str(line["repository"])
        for line in public
        if isinstance(line.get("repository"), str)
    }
    candidates: list[dict[str, object]] = []
    try:
        candidates = discover_candidates(owner, declared_repositories, transport)
    except GitHubUnavailable as exc:
        unreachable.append({"id": "candidate-search", "repository": owner, "error": str(exc)})

    reviewed_candidates: list[dict[str, object]] = []
    unresolved: list[dict[str, object]] = []
    by_repository = {item["repository"]: item for item in dispositions}
    for candidate in candidates:
        disposition = by_repository.get(candidate["full_name"])
        if disposition is not None and candidate.get("pushed_at") == disposition["pushed_at"]:
            # Search results may be stale. Confirm the exact repository state before
            # resolving a candidate; uncertainty must never become a green result.
            repository = str(candidate["full_name"])
            try:
                observed = transport.request("GET", f"/repos/{repository}")
                if not isinstance(observed, Mapping):
                    raise GitHubUnavailable(f"unexpected repository metadata shape: {repository}")
            except GitHubUnavailable as exc:
                unreachable.append({"id": "candidate-readback", "repository": repository, "error": str(exc)})
            else:
                if (
                    observed.get("full_name") == repository
                    and observed.get("private") is False
                    and observed.get("pushed_at") == disposition["pushed_at"]
                ):
                    reviewed_candidates.append({**candidate, "disposition": disposition})
                    continue
        unresolved.append(candidate)
    candidates = unresolved

    if unreachable:
        status = "UNREACHABLE"
    elif any(item["status"] == "DECLARED_DRIFT" for item in declared_results):
        status = "DECLARED_DRIFT"
    elif candidates:
        status = "CANDIDATE_UNDECLARED"
    else:
        status = "PASS"

    return {
        "status": status,
        "owner": owner,
        "declared": declared_results,
        "candidates": candidates,
        "reviewed_candidates": reviewed_candidates,
        "unreachable": unreachable,
    }

DRIFT_REPOSITORY = "TeaShaman-cyber/theseus-research"
DRIFT_ISSUE_NUMBER = 7
DRIFT_ISSUE_TITLE = "Implement GitHub metadata and research-line registry synchronization"
_DRIFT_DISCLAIMER = (
    "This issue is a drift report. It does not declare any repository part of Theseus."
)


def render_drift_issue_body(report: Mapping[str, object]) -> str:
    lines = [
        _DRIFT_DISCLAIMER,
        "",
        f"Doctor status: `{report.get('status')}`",
        "",
        "## Declared drift",
    ]
    declared = report.get("declared", [])
    drift_rows = []
    if isinstance(declared, list):
        for item in declared:
            if not isinstance(item, Mapping):
                continue
            drift = item.get("drift", [])
            if not isinstance(drift, list) or not drift:
                continue
            line_id = item.get("id", "unknown")
            repository = item.get("repository", "no repository")
            drift_rows.append(f"- `{line_id}` (`{repository}`): " + "; ".join(str(x) for x in drift))
    lines.extend(drift_rows or ["- none"])

    lines.extend(["", "## Advisory undeclared candidates"])
    candidates = report.get("candidates", [])
    candidate_rows = []
    if isinstance(candidates, list):
        for candidate in candidates:
            if isinstance(candidate, Mapping) and candidate.get("full_name"):
                candidate_rows.append(f"- `{candidate['full_name']}`")
    lines.extend(candidate_rows or ["- none"])

    lines.extend(
        [
            "",
            "Candidates are advisory only. Membership changes require an explicit registry edit and review.",
            "",
        ]
    )
    return "\n".join(lines)


def ensure_drift_issue(
    repository: str,
    report: Mapping[str, object],
    transport: GitHubTransport,
) -> dict[str, object]:
    status = report.get("status")
    if status in {"PASS", "UNREACHABLE"}:
        raise ValueError(f"drift issue write not allowed for {status}")
    if status not in {"DECLARED_DRIFT", "CANDIDATE_UNDECLARED"}:
        raise ValueError(f"drift issue write not allowed for {status}")

    # Use one pre-existing issue, not list-then-create. GitHub does not
    # provide unique issue titles or an atomic find-or-create operation.
    if repository != DRIFT_REPOSITORY:
        raise ValueError("drift issue repository must be the canonical repository")
    base = f"/repos/{repository}"
    number = DRIFT_ISSUE_NUMBER
    issue_path = f"{base}/issues/{number}"
    issue_url = f"https://github.com/{repository}/issues/{number}"
    existing = transport.request("GET", issue_path)
    if (
        not isinstance(existing, Mapping)
        or type(existing.get("number")) is not int
        or existing["number"] != number
        or existing.get("title") != DRIFT_ISSUE_TITLE
        or existing.get("state") != "open"
        or existing.get("html_url") != issue_url
        or "pull_request" in existing
    ):
        raise GitHubUnavailable(f"canonical drift issue is not available: {repository}#{number}")

    body = render_drift_issue_body(report)
    response = transport.request("POST", f"{issue_path}/comments", {"body": body})
    if (
        not isinstance(response, Mapping)
        or type(response.get("id")) is not int
        or response["id"] <= 0
    ):
        raise GitHubUnavailable(f"unexpected issue-comment response: {repository}")
    comment_id = response["id"]
    readback = transport.request("GET", f"{base}/issues/comments/{comment_id}")
    if (
        not isinstance(readback, Mapping)
        or type(readback.get("id")) is not int
        or readback["id"] != comment_id
        or readback.get("body") != body
    ):
        raise GitHubUnavailable(f"drift issue comment readback mismatch: {repository}")
    return {
        "action": "commented",
        "issue_number": number,
        "issue_url": issue_url,
        "comment_url": readback.get("html_url"),
    }
