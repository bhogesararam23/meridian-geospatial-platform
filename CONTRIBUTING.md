# Contributing

Read `AGENTS.md`, the project charter, and relevant architecture decisions before working.

1. Identify/create a task with a stable ID.
2. Use `main` for normal development (small commits, pushed immediately); use a task branch only when the owner requests isolation, for milestone PRs, or for concurrent agents.
3. Inspect implementation and tests before changes.
4. Record a design note for non-trivial work.
5. Make focused changes and add tests.
6. Run documented checks and record exact results.
7. Submit a PR with rationale, tests, risks, and task/ADR links (required for milestone merges and task branches).

## Commit discipline (mandatory)

- One logically coherent change per commit; `type(TASK-ID): description` format (`docs`, `adr`, `fix`, `test`, `feat`, `refactor`, `chore`, `security`, `research`).
- Inspect `git diff --cached` before every commit; never mass-stage without review.
- Push each completed logical commit immediately and verify the remote SHA (`git ls-remote`).
- Record every commit's SHA, scope, validation, and push result in the task `WORKLOG.md`.
- No force-push, no amending pushed commits, no history rewriting.
- An agent that cannot push must still commit locally and report the limitation.

Do not submit geographic datasets without source, creator, licence, acquisition, and provenance metadata. Do not upload bulk/restricted datasets to Git.

Agents follow the same requirements as humans. Generated code is not complete until inspected, tested, and documented.
