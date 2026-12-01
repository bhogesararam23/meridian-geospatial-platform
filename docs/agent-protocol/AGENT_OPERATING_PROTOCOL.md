# Agent Operating Protocol

## Purpose

Preserve engineering quality and continuity across different models, providers, tools, context windows, and free-usage limits.

## Core rule

Agents are replaceable; project state is durable. No decision, test result, or unfinished-work detail may exist only in chat or model memory.

## Required context

Read root `AGENTS.md`, `PROJECT_STATUS.md`, the task packet, relevant architecture docs/ADRs, relevant implementation/tests, and the task handoff. Do not load the whole repository blindly; load the smallest sufficient context and inspect more as needed.

## Task lifecycle

1. **Orient:** read instructions/task/status/handoff; inspect branch, Git status, HEAD, and recent history.
2. **Understand:** inspect implementation and reproduce relevant behaviour/failure.
3. **Design:** record evidence, constraints, alternatives, choice, failure modes, and tests.
4. **Plan:** break into small steps and identify affected interfaces/files.
5. **Implement:** focused changes with tests.
6. **Verify:** run narrow and broader checks; inspect diff; seek independent review for high-impact changes.
7. **Handoff:** record exact SHA, commands/results, failures, risks, next actions.
8. **Integrate:** PR and automated checks.

## Switching agents mid-task

Before stopping:
- Stop starting new work.
- Update task status and decisions.
- Commit a coherent checkpoint; mark incomplete work WIP.
- Record exact branch, HEAD SHA, and clean/dirty worktree status.
- Update the task-specific `HANDOFF.md` with files inspected/changed, decisions, exact commands and actual results, failures, risks, remaining work, and next action.
- Push the branch (or `main`, per current branch policy) to GitHub where possible and **verify the remote SHA**. If unavailable, preserve a patch plus checksum and report the limitation.
- Next agent independently checks the handoff against actual repository state.

Never rely on a chat transcript as the handoff.

## Commit and push discipline

Follow AGENTS.md §9: small coherent commits (`type(TASK-ID): description`), immediate push after each, remote SHA verification, work-log ledger entries, no force-push or history rewriting, no mass-staging without inspecting the staged diff. Default development is direct on `main` with small commits; task branches are for owner-requested isolation, milestone PRs, or concurrent agents.

## Parallel work

- One stable task ID per mergeable unit.
- One branch and preferably one Git worktree per concurrent agent.
- Never two agents in the same working directory.
- Assign path ownership.
- Shared schemas, public APIs, licensing, architecture, migrations, and CI require an integration owner.
- Parallelize isolated research or modules; integrate sequentially.

## Roles

- Architect/researcher: evidence, options, contracts, ADRs.
- Implementer: scoped changes and tests.
- Adversarial reviewer: bugs, unsupported assumptions, security, failure modes.
- Test/quality agent: additional test design and execution.
- Integrator: compatibility, CI, merge, release.

Roles are responsibilities, not model vendors. Multiple agents agreeing is not proof if they rely on the same evidence.

## Original thinking

Agents inspect before coding, challenge contradictions, compare alternatives for non-trivial choices, explain decisions, and identify edge cases. A tool that cannot inspect repository state or run tests can do research/review, but cannot claim implementation is verified.

## Provider-specific adapters

`AGENTS.md` is canonical. Keep provider-specific files short and pointing to it. If a tool does not auto-read it, instruct the tool to read it explicitly.
