# Research-line registry maintenance

Coordination: [Theseus Research #7](https://github.com/TeaShaman-cyber/theseus-research/issues/7).

- `research-lines.json` is the membership authority. The English and Russian
  README tables are deterministic projections. Naming, ownership, activity,
  search results and candidate dispositions never establish membership.
- `candidate-dispositions.json` records only reviewed supersessions. An entry
  identifies the old repository, a declared public successor, the old
  repository's observed UTC `pushed_at`, and the successor README at a pinned
  Git commit documenting supersession. This is not a second membership registry.
- Registry Doctor retains reviewed candidates in `reviewed_candidates`, separate
  from unresolved `candidates`. A changed or missing push timestamp reopens a
  candidate. When the discovery timestamp matches, direct repository metadata
  must confirm identity, public visibility and timestamp; an unavailable direct
  read produces `UNREACHABLE`. Declared drift and unknowns still take precedence.
- Do not use this record to delete, archive, change visibility or assign
  authority to repositories. A disposition is a reviewable proposal until
  accepted with the corresponding registry change.
- Discovery is an advisory GitHub search for public repositories mentioning
  Theseus; it is not an exhaustive owner inventory. Reconcile against a
  paginated inventory periodically, excluding forks/private repositories from
  automatic public membership. Keep personal experiments (including the
  separately scoped CI-voodoo experiment) and other uncertain candidates
  explicit in issue #7 rather than treating a name match as consent.

## Workflow

1. Inspect candidate identity, README, coordination issues and lifecycle.
2. Record proposed inclusion or evidence-backed disposition in the covering issue.
3. Edit the registry and generate both projections with
   `python3 tools/check_registry.py render --write`.
4. Run `tools/dev/check` and the read-only Doctor; distinguish metadata drift
   from candidate disposition and API uncertainty.
5. Obtain explicit maintainer acceptance of membership. Only then project
   approved topics and managed labels additively and read back.
6. Re-run Doctor and record the actual status in issue #7. The existing
   read-only scheduled workflow remains unchanged; automatic issue writes
   require separate permission. Optional native drift-issue writing remains
   available under its existing contract.

## Текущая граница

Старый `theseus-local-lab` заменён `local-lab` согласно README преемника.
Это зафиксированная классификация, а не физическая архивация репозитория.
Новый push либо неизвестное состояние требуют повторной проверки.
Отсутствие кандидатов означает отсутствие необработанных результатов
конкретного поискового запроса, а не отсутствие всех незарегистрированных
проектов. Приватные проекты и персональные эксперименты не объявляются
исследовательскими линиями автоматически.
