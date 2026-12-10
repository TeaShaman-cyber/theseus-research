# CodeRabbit adoption recipe — Theseus QA

Tracking: [#150](https://github.com/TeaShaman-cyber/theseus-research/issues/150).
Status: operational in Session Search; reuse in other public, project-owned repositories after explicit repository access is granted.

## Adopt, do not redesign

Use the repository's existing AGENTS.md, QA guide and test contracts as authority. CodeRabbit is an advisory reviewer alongside Codex, Sonar, CRAP and deterministic QA. It neither approves nor promotes changes. Do not copy language-specific rules blindly.

Start with this root `.coderabbit.yaml` (V3):

```yaml
# yaml-language-server: $schema=https://docs.coderabbit.ai/schema/schema.v3.json
version: 3
reviews:
  behavior:
    profile: chill
    auto_approvals:
      enabled: false
  output:
    review_details: true
```

Reuse the [Session Search instruction documents](https://github.com/TeaShaman-cyber/theseus-session-search-lab/tree/82230978278c8eb887820545522ab6abba95d386/.coderabbit) as a donor. Adapt paths and invariants to the target repository. Keep measured CRAP and test execution separate from model judgment. For Custom Checks use warning mode, report coderabbit, repository-visible assertions, and Inconclusive when evidence is unavailable. Existing assertions may suffice. Add tested AST rules only for a demonstrated gap; Python hash identity rule is not a universal rule.

## Installation and operating procedure

1. Confirm public project ownership and the existing QA entrypoint. Record the adoption issue.
2. Owner selects only intended repositories in the CodeRabbit GitHub App. Do not grant all-repository access or install on private or upstream repositories by default.
3. Verify installed repository list and usageBillingActive=false via CodeRabbit MCP. Owner-selected continuation mode Off is the cost boundary; do not activate paid overages, paid scans, or a subscription. If mode drifts, stop initiating new review work until corrected.
4. Commit versioned configuration and repository-specific instructions through normal PR QA. Validate YAML/schema and preserve required gates. Do not install a second CI workflow just to call CodeRabbit.
5. Read back merged configuration and observe a real PR's review/assessment SHA. Resolve findings with independent evidence; never infer exact-head completion from a green check. Missing or rate-limited advisory review does not change mandatory QA.
6. Roll back configuration by reverting its PR. Disable repository access separately if needed.

Operator access: [Cloud Shell instructions](https://github.com/TeaShaman-cyber/theseus-cloud-shell/blob/main/providers/exe-dev/README.md#coderabbit-operator-access-2026-12-04). No additional API key or local OAuth is required for the established PR operator route.

## Exact-head review for consequential infrastructure changes

Owner-approved operating agreement (2026-12-10, #150): for consequential
infrastructure or search-runtime changes in project-owned repositories with
CodeRabbit already configured, routine promotion waits for a completed
CodeRabbit review of the exact candidate HEAD, alongside existing Codex,
Sonar and deterministic QA requirements. Inspect the review and custom-check
results themselves; a green check alone is not proof of clean review. Resolve
or independently substantiate the disposition of each relevant finding before
promotion. If a fix changes HEAD, obtain fresh review evidence for that HEAD.
Missing, cancelled, skipped, rate-limited or stale review is pending, not PASS.
An owner-approved explicit exception may be recorded with its reason and
remaining risk; never silently bypass it or initiate paid overages.

This is an operator acceptance rule, not auto-approval, model-based merge
authority, new App permission or a GitHub branch-protection change. It does not
require adding CodeRabbit to repositories where it is not configured. Existing
mandatory QA remains intact. Evidence: Repo Search #463 (timestamp overflow
reproduced and fixed) and #464 (missing negative boundary controls and 78.9%
new-code coverage below Sonar's 80% threshold).

## Evidence and rollout order

Session Search donor: PRs #488, #490, #496 merged. Custom Check calibration #493 returned the three expected outcomes. On real PR #485, the warning about build-time interval and extra-window assertions was independently validated: both targeted mutations survived the 19 original focused tests; the two added tests passed on original code and rejected their respective mutants. See research #150 for receipts. Hosted AST-match telemetry remains unavailable; the local rule is independently tested.

Next suggested public repositories: Dreaming Worker, Repo Search Lab, Model Usage Lab, Public Observatory. Start with one additional repository; then replicate the same recipe without repeating synthetic calibration. Keep project-specific path and test adaptation, exact-head observation, and free-mode readback. Do not generalize trial entitlements to permanent OSS access; obey OSS manual review/rate limits after the trial. No paid fallback.
