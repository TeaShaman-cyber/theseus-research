# JSON QA contract

Coordination: [#120](https://github.com/TeaShaman-cyber/theseus-research/issues/120)
and audit [#164](https://github.com/TeaShaman-cyber/theseus-research/pull/164).

Run `tools/dev/check` with Python dependencies from requirements-dev.lock (generated from requirements-dev.txt with hashes)
and Biome 2.6.6 available on PATH. The focused entrypoint is
`tools/dev/json-check`. Repository QA runs the canonical check for non-draft
PRs and manual dispatch, without write permissions or model-review changes.

- Biome configuration is identical to [the Repo Search donor](https://github.com/TeaShaman-cyber/theseus-repo-search-lab/blob/ab67acfdaefa94b00edac8112a2bcd9abe5012ad/biome.json).
  It checks tracked JSON syntax and lint rules, with formatting disabled.
  Biome's configured maximum file size is 4 MiB.
- The strict Python decoder rejects decoded duplicate member names and
  nonstandard constants, and the QA check reads all tracked JSON/JSONL
  with strict UTF-8 decoding. JSONL has one JSON value per nonempty line.
  Git enumeration failures fail the check. New files must be staged to
  enter this tracked-file coverage.
- This is not redundant: the pinned Biome 2.6.6 witness on 2026-12-11
  rejects literal duplicate names but accepts escape-equivalent names.
  See [upstream #13487](https://github.com/biomejs/biome/issues/13487)
  (closed; no upstream fix inferred from closure). The strict decoder
  rejects both. Reuse the donor parser pattern rather than a second linter.
- Runtime registry and Python formal-model file loaders use the same
  decoder. Exact integer delta types are checked separately; Boolean
  and floating-point values are not accepted as integer fields.
- Scope is not exhaustive runtime API/receipt parsing, numerical
  representability, full schema validation or proof correctness.
  Other runtime boundaries require their own tests. The Wolfram
  verifier and graph-level proof obligations remain separate audit work.
  No historical JSON artifact was reformatted or rewritten.
