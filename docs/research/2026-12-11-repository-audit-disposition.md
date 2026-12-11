# Repository-wide audit #164: disposition checkpoint

Date: 2026-12-11. Tracking: #144 and #150.
Audit source: accepted main `ecc6253334dce4cfc1dc114b3d1ca3310969d3e2`.
Audit PR [#164](https://github.com/TeaShaman-cyber/theseus-research/pull/164)
head `cd740ceeedf1a39a527989bc70a7f4cc2385253b` had the identical source
tree. Synthetic empty baseline is not a proposed code change. Never merge
the audit PR.

The CodeRabbit review contains three inline Major findings and 22 Minor
items in its review body. The following is a disposition of **review
items**, not a count of statistically independent bugs or complete
repository coverage.

Accepted main at this checkpoint:
`c5da18216f95b834dd4b82c5560932a33c88bfbc` (154 canonical tests PASS
on the exact candidate of #184).

| Item | Severity | Disposition | Evidence |
| --- | --- | --- | --- |
| Unit decrement under positive guard | Major | Accepted repair | #169, #168 Python/Wolfram |
| Exhaustion terminal destination | Major | Accepted repair | #169; proposed example rejected, alternative reproduced |
| Required rule types | Major | Accepted repair | #167, #166 |
| Terminal sinks | Minor | Accepted repair | #169 |
| Boolean transition deltas | Minor | Accepted repair | #165 |
| Nonvacuous success reachability | Minor | Accepted repair | #169 |
| Non-string YAML keys | Minor | Accepted repair | #171 |
| Preserve destination on write failure | Minor | Accepted repair | #171 |
| Actual versus declared fallback exits | Minor | Accepted bounded checker alignment | #169 |
| Markdown fence boundary | Minor | Accepted repair | #181; package bytes unchanged |
| Registry issue creation race | Minor | Accepted design replacement | #183; fixed existing target, no automatic creation |
| Git diagnostic versus successful check | Minor | Accepted repair | #173 |
| Enumeration failure propagation | Minor | Accepted repair | #173 |
| Graph snapshot digest | Minor | Accepted erratum | #179 |
| Semdup source identity in R8 | Minor | Erratum in this candidate | R8 note; original JSON retained, R3/profile agree |
| Include deleted paths | Minor | Accepted repair | #184 |
| Literal path selection | Minor | Accepted repair | #184; directory descendants excluded |
| Semdup stale raw findings | Minor | Deferred | #175 draft; owner maintenance freeze |
| Semdup relative output location | Minor | Deferred | #175 draft; owner maintenance freeze |
| Needle empty ranker selection | Minor | Deferred | #177 removes routine execution; no new model run |
| Migration table dispositions | Minor | Accepted erratum | #179 |
| API stream error distinction | Minor | Erratum in this candidate | EN/RU notes; official API guide |
| Source-link owner typo | Minor | Accepted erratum | #179; three commit-pinned paths verified |
| AutoMem re-embedding wording | Minor | Accepted erratum | #179 |
| Missing inline replies versus remediation | Minor | Accepted erratum | #179; PR #46 continuity evidence |

Summary: 20 items have accepted dispositions, two documentary items are
addressed in this candidate pending promotion, and three experimental-tool
items are deliberately deferred. This does not imply 22 distinct confirmed
bugs. Strict JSON runtime-loader gaps and other defects independently found
during follow-up are additional evidence, not attributed to CodeRabbit
without an original finding.

The nine corrective PRs #165, #167, #169, #171, #173, #179, #181, #183 and
#184 are merged. #177 separately implements the owner's experimental
cadence decision. Needle and Semdup are no longer in routine PR fanout;
Semble remains advisory. #175 is a deferred draft, not an accepted repair.
All accepted corrective PRs passed the applicable deterministic and exact-head
Codex gates. The owner temporarily permitted proceeding without CodeRabbit
when its included review quota was exhausted; #181/#183/#184 record that
exception. No permanent gate or billing change. Do not recast missing,
neutral or cancelled reviews as successful coverage.

Greptile accepted the original review dispatch, but its repository review
list returned zero visible reviews at this checkpoint. No duplicate
dispatch or paid escalation. A comparative reviewer-accuracy conclusion
is not supported. The audit's incomplete CodeRabbit coverage also limits
claims about repository-wide defect absence.

The frozen R8 receipt remains unmodified; the human-readable R8 erratum
identifies the malformed source field. Do not restart the expired experiment
to repair historical metadata. The stream documentation clarification is
based on the official OpenAI API guide, checked 2026-12-11; it is not a
claim about the ChatGPT host's internal error mapping.
