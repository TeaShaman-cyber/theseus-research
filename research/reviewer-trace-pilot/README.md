# Reviewer trace pilot — evidence spine (2026-11-30)

Coordination: [#144](https://github.com/TeaShaman-cyber/theseus-research/issues/144).
Consumer: [Model Usage Lab #30](https://github.com/TeaShaman-cyber/theseus-model-usage-lab/issues/30).
Related: #30, #53, #22 and the frozen retrospective in
`research/papers/llm-review-vs-heavy-ci`. This pilot does not modify that corpus.

## What this does

Correlate public Dreaming Worker PR metadata, exact-head CI checks and the
existing Codex status receipt with Sonar analysis revisions and, when available,
safe instrumented reviewer trace references. This is a read-only evidence index,
not an approved training corpus, evaluator, or merge gate. It does not collect
chat history, reasoning text, source files, raw model inputs/outputs, or secrets.

Identity is repository + PR number + full reviewed head SHA. Base and squash
merge SHA are separate; an analysis on the merge SHA is post-promotion evidence,
not an analysis of the review input. The PR API's base SHA is an observed
snapshot, not a reconstruction of what every earlier reviewer saw.

`tools/reviewer_trace.py` accepts one JSON object on stdin. The fields are
`pull` (selected GitHub PR fields), `checks` (check runs),
`codex` (repository-owned exact-head status receipt or null),
`sonar` (project + analyses with key/revision/date), and `traces` (zero or more
explicitly approved metadata receipts). A trace receipt has repository, pr,
head_sha, trace_id, provider, model, status, scope. Trace input/output is never
copied. Only SYNTHETIC_FIXTURE or PUBLICATION_SAFE scope is eligible. Supply
only trace references whose safe scope and exact identity were verified by the
instrumented runner, not values guessed by the joiner. An absent trace is
UNKNOWN, an incomplete generation is not CLEAN, and CI success or merge never
creates a training label. This function is not a sanitizer for arbitrary strings:
the source adapters must supply only validated, public metadata.

## Reproduce the bounded snapshot

Use the governed exe.dev Sonar wrapper, authenticated GitHub CLI, jq and the
existing Dreaming Worker review-status helper. No new dependency or secret
transfer. From the root of this repository, with DW set to a checkout of the
reviewed Dreaming Worker helper (69b9e977ed35ea4f17a2fccd9ae2359c0515993a
or a verified equivalent), run:

```bash
set -euo pipefail
R=TeaShaman-cyber/theseus-dreaming-worker
P=TeaShaman-cyber_theseus-dreaming-worker
T=$(mktemp -d)
trap 'rm -rf -- "$T"' EXIT
sonar api get "/api/project_analyses/search?project=$P&ps=20" |
  jq --arg p "$P" '{project:$p,analyses:[.analyses[]|{key,revision,date}]}' > "$T/sonar.json"
for n in 148 151; do
  gh api "repos/$R/pulls/$n" --jq '{number,merged,merge_commit_sha,head:{sha:.head.sha},base:{sha:.base.sha,repo:{full_name:.base.repo.full_name,private:.base.repo.private}}}' > "$T/pull.json"
  H=$(jq -r .head.sha "$T/pull.json")
  gh api "repos/$R/commits/$H/check-runs?per_page=100" --paginate --slurp |
    jq '[.[].check_runs[]|{id,name,head_sha,status,conclusion}]' > "$T/checks.json"
  (cd "$DW"; ./tools/pr/codex-review-status.sh "$n" "$H") > "$T/codex.json"
  jq -n --slurpfile p "$T/pull.json" --slurpfile c "$T/checks.json" \
    --slurpfile r "$T/codex.json" --slurpfile s "$T/sonar.json" \
    '{pull:$p[0],checks:$c[0],codex:$r[0],sonar:$s[0],traces:[]}' |
    python3 -B tools/reviewer_trace.py
done
```

Source history can expire, change or be paginated out. This bounded command does
not claim complete historical coverage. The observed normalized receipts are
stored here as snapshots (not regenerated at runtime).
GitHub formal review rows can be empty even when Codex has a terminal
comment-based receipt (PR #151); do not infer "no review" from that table.

## Integration plan, not an installed pipeline

- Existing PostHog project has eight GitHub warehouse sources, including Session
  Search and Repo Search. No SonarCloud source or Dreaming Worker GitHub source
  was listed on 2026-11-30. Session Search hit a GitHub API request limit.
  Preserve existing sources; initially use one public repo and small daily
  table selections rather than unbounded history pulls.
- PostHog connector wizard advertises `SonarCloud` (EU, organization
  `teashaman-cyber`, user token) and `Github`. Connect via secure browser
  credential entry. Select only required tables after schema discovery; verify
  first sync and sample exact SHA join. The organization-scoped SonarCloud
  connector does not expose a repo selector in the observed credential wizard:
  do not assume project-level filtering before table/schema readback.
- For reviewer telemetry use an explicit correlation key and one trace per
  attempt. Capture provider/model, tool versions, prompt/template hash, input
  and output token counts, latency, termination status and artifact references.
  Set a trace ID at the runner and retain it with the GitHub receipt. Separate
  actual trace events from historical reconstructed metadata. Start metadata-only;
  only separately approved safe content may be retained.
- Dreaming Worker already uses Langfuse for semantic traces, Grafana for
  operational traces and optional PostHog for analytics. Do not duplicate raw
  content by default; PostHog Langfuse connector can be considered after
  verifying project and scope. No recent AI generation events observed in
  the PostHog project schema; no claim that historical trace payloads exist.
- For labels, record finding identity, source revision/line, reviewer, exact
  pre-fix reproducer and post-fix test result, adjudicator and disposition.
  CONFIRMED, REFUTED, UNRESOLVED and INCOMPLETE must remain distinct. A Sonar
  warning or reviewer agreement is not a gold label. Select matched clean
  controls by independent tests; never use CLEAN alone as a negative example.
- Preserve time and PR-group separation for train/validation/test, including
  re-review and fix commits in the same split. Freeze pre-review input and keep
  future fixes, reviewer answers and post-merge QA out of that input. Check
  license/terms and redact data before any training export. Raw inputs and
  outputs need separately authorized retention and training eligibility.
- No new inference, fine-tuning, credentials, sync or auto-approval is enabled
  by this prototype. Prefer an evaluation dataset before an SFT/DPO trial.

Public docs:
https://posthog.com/docs/data-pipelines/sources/sonar-cloud
https://posthog.com/docs/data-pipelines/sources/github
https://posthog.com/docs/data-pipelines/sources/langfuse
https://posthog.com/docs/ai-observability/installation/manual-capture
