# Registry Doctor report publication (2026-12-11)

Follow-up to #182, #7 and audit #164. This note supersedes only the
historical list-by-title/create-if-absent publication design in the
2026-09-05 registry sync plan. Registry membership authority is unchanged.

The optional existing CLI mode `doctor --drift-issue write` attaches a
report as a comment to the existing registry coordination issue
[#7](https://github.com/TeaShaman-cyber/theseus-research/issues/7).
It checks the exact repository, issue identity, title and open state
before posting, and reads back the comment. The default CLI and
weekly/manual Actions workflow remain read-only.

GitHub issue titles are not unique. Two publishers previously could
both observe an empty list and independently create an issue. The
fixed destination removes issue creation from the publication path
instead of adding a distributed lock. Concurrent reports may create
separate comments, but neither creates another issue. This is not
exactly-once comment delivery or a guarantee against external writers
using old code. No new issue is automatically created if #7 closes,
is renamed or becomes unavailable. The local report is retained and
publication failure is reported separately. Changing the destination
requires an explicit reviewed configuration change.

Tests use an isolated stateful transport double; no duplicate issues
or live drift comments are created for verification.
