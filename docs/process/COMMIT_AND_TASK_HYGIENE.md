# Commit messages, task IDs, and reviewable change flow

**Status:** adopted process guidance (warn-first automation)  
**Related:** AGENTS.md §§8–9, CONTRIBUTING.md, issues #64, #25, #51  
**Campaign packets:** [GEO-C02](../../tasks/active/GEO-C02/TASK.md) (#135), [GEO-C03](../../tasks/active/GEO-C03/TASK.md) (#136), [GEO-0014](../../tasks/active/GEO-0014/TASK.md) (#85)

This document restores **reviewable, traceable** change flow without rewriting published git history and without the agent enabling branch protection on `main` (owner-controlled; see #25).

## 1. Commit message convention

Required subject form (AGENTS.md §9.2):

```text
type(TASK-ID): concise description
```

| Part | Allowed values |
| --- | --- |
| `type` | `docs`, `adr`, `fix`, `test`, `feat`, `refactor`, `chore`, `security`, `research` |
| `TASK-ID` | `GEO-####` (zero-padded), `GEO-C##` (campaign), or `#<issue>` when the issue *is* the task tracker |
| description | Imperative, ≤72 chars preferred; no trailing period required |

Examples:

```text
feat(GEO-0014): add integration compose fixture bootstrap
fix(#44): cut antimeridian-crossing geometries on ingest
docs(GEO-C02): retrospective Campaign 02 task packet
```

### What is not enough

- `feat(routing): …` or `docs(engineering): …` — useful scope tags, but **not** a task ID.
- Subjects without parentheses.
- Multi-theme commits that cannot name one task.

### Historical commits

Campaign 02/03 and the 2026-12-13 `main` burst mostly lack task IDs. **Do not rewrite them.** Cite ranges from the campaign packets instead. New commits must follow the convention.

## 2. Task packets and tracking issues

Every body of work needs either:

1. A packet under `tasks/active/<TASK-ID>/` with `TASK.md` (scope + acceptance criteria), or
2. A linked GitHub issue that carries the same durable information.

Campaigns are tasks. If a campaign name appears in ADRs or journals, it must have a packet and issue (GEO-C02 / GEO-C03 closed that gap for Campaign 02/03).

## 3. When to use a branch + PR

Default development may still use small commits on `main` per AGENTS.md §9.1 **when** each commit is inspectable and task-tagged.

Use a **task/fix branch + PR** when any of the following hold:

| Trigger | Guidance |
| --- | --- |
| Batch size | More than **~25** commits or **~2k** net lines intended as one delivery |
| Campaign / milestone | Always open a PR per workstream (routing, search, tile, acquire, ops, native, docs) |
| Concurrent agents | One branch per task; separate worktrees |
| Rights-sensitive or public API | PR required so a second person can review |

Squash or carefully structured merges are an **owner** choice at merge time. Agents must not force-push or rewrite `main`.

Branch protection, required checks, and required reviewers are **owner** actions tracked in #25. This repo documents the intent; it does not flip GitHub protection settings from an agent session.

## 4. Commit-message check (warn-only)

Script: `scripts/check_commit_messages.py`

- Validates subjects against the convention.
- Default mode for CI: **warn** (exit 0) so historical and in-flight branches are not blocked while hygiene improves.
- Optional `--strict` (exit 1) for local use or future owner enablement.
- Does **not** amend, rebase, or rewrite history.

CI workflow: `.github/workflows/commit-message-hint.yml` runs on pull requests and prints warnings for non-conforming subjects in the PR range.

```text
python scripts/check_commit_messages.py --range origin/main..HEAD
python scripts/check_commit_messages.py --range origin/main..HEAD --strict   # local only until owner flips CI
```

## 5. CI evidence per merged head

Narrative claims in journals are not enough (AGENTS.md §6).

| Practice | How |
| --- | --- |
| Prefer | GitHub Actions check runs on the **merged commit SHA** (PR merge or push to `main`) |
| Record | Link the Actions run URL or note `conclusion=success` + SHA in the task `WORKLOG.md` / `VERIFICATION_LEDGER.md` |
| Avoid | Claiming “Canonical green” for intermediate SHAs that never built when pushes were batched |
| Badge | Workflow badges in README or task HANDOFF may point at `main`; they reflect latest head, not every ancestor |

Automatic ledger generation from the Checks API is desirable follow-up; until then, WORKLOG rows must cite SHA + run identity when claiming CI success.

## 6. Independent review before “verified”

- Author self-review is not independent verification (AGENTS.md §6; #51).
- Do not set task **Status** to `verified` or write “verified” in ENGINEERING_STATE for campaign-scale work until a **non-author** review is recorded (task `REVIEWS.md` or PR review).
- Campaign 02/03 packets are **implemented**, not verified, until that review happens.

## 7. Explicit non-goals

- No `git rebase` / filter-branch / force-push of published `main` history.
- No agent-applied branch protection on `main` (owner; #25).
- No AGENTS.md or ADR status flips as part of hygiene chores.
- No weakening of quality gates to make warn-only lint “pass”.

## 8. Checklist for the next campaign

1. Open task packet + tracking issue **before** the first commit.
2. Every commit subject uses `type(TASK-ID): …`.
3. Land via PR when over the batch triggers in §3; wait for CI on the PR head.
4. Record SHA + CI run in WORKLOG.
5. Request non-author review before calling the campaign verified.
