# Contributing

External contributors can run the checks in `docs/public/GETTING_STARTED.md` without the pilot database password. Decisions follow `docs/public/GOVERNANCE.md`. Dataset rights follow `docs/licensing/DATASETS.md`. There is no root software `LICENSE` yet (`docs/licensing/SOFTWARE.md`). Do not add one in a drive-by patch.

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

Task IDs, campaign packets, warn-only commit-message CI, and PR batch guidance: `docs/process/COMMIT_AND_TASK_HYGIENE.md` (issue #64). Prefer `type(TASK-ID):` over bare scopes such as `feat(routing):`. Do not rewrite published history to backfill IDs.

Do not submit geographic datasets without source, creator, licence, acquisition, and provenance metadata. Do not upload bulk/restricted datasets to Git.

## Running tests

- **Offline (no PostGIS):** `MERIDIAN_PG_OPTIONAL=1 python -m pytest -q -p no:cacheprovider` (or `./scripts/test_offline.sh` / `.\scripts\test_offline.ps1`). PostGIS-dependent tests skip instead of raising `RuntimeError`.
- **Database-backed tests:** use a disposable scratch database whose name contains `test` (e.g. `MERIDIAN_PG_DB=meridian_test`). Tests truncate canonical tables; never target the pilot database `meridian` on port `55432`.
- **CI (`MERIDIAN_REQUIRE_DB=1`):** GitHub Actions runs with `MERIDIAN_REQUIRE_DB=1` and `scripts/ci_assert_db_tests_ran.py`, failing the job if PostGIS is unavailable or DB-backed tests skip.

Agents follow the same requirements as humans. Generated code is not complete until inspected, tested, and documented.
