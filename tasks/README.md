# Tasks

Create one task packet per independently manageable work item using `docs/templates/TASK_TEMPLATE.md`.

Suggested IDs: `GEO-0001`, `DATA-0001`, `MAP-0001`, `ROUTE-0001`, `AGENT-0001`.

## Layout

| Directory | Meaning |
| --- | --- |
| `tasks/active/` | Work that is still open (`proposed`, `in_progress`, `blocked`, …). |
| `tasks/done/` | Packets whose milestone work is finished on `main` (`implemented`, `verified`, `merged`, `cancelled`, `deferred`). |

Move a packet from `active/` to `done/` when PROJECT_STATUS records it as implemented/closed. Keep the same folder name (`GEO-00NN/`).

## Status line (required)

Every `TASK.md` must include a normalised status near the top:

```markdown
**Status:** in_progress
```

Allowed values (enforced by `scripts/check_docs.py`):
`proposed`, `in_progress`, `implemented`, `verified`, `merged`, `blocked`, `deferred`, `cancelled`.

A short note may follow an em dash after the token (for example
`**Status:** in_progress — not M9 complete`). Do not invent completion:
align the token with `PROJECT_STATUS.md` and repository evidence.

## Branch / handoff rules

Use one branch per task and use the same ID in commits, pull requests, and handoffs. Keep task-specific handoff files with the task or a clearly linked location. Never use one shared handoff file for multiple concurrent agents.
