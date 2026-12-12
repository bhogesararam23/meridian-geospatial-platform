# How decisions are made

**Purpose:** Describe the process that is already written down. This is not a foundation, a steering committee, or a promise of review time.

**Last verified:** 2026-12-13.

## Who can accept a decision

`AGENTS.md` says accepted ADRs outrank chat, roadmaps, and agent assumptions. The GitHub repository `bhogesararam23/meridian-geospatial-platform` is the public remote. Git history attributes commits to `bhogesararam23` and `Ram Bhogesara`. This file does not appoint additional maintainers.

There is no published response-time commitment.

## How to change architecture

1. Read the ADR index at `decisions/adr/README.md` and the current record at `docs/current/ADR_AUDIT.md`.
2. If the change contradicts an accepted ADR, propose a new ADR. Do not edit the old decision into its opposite inside a feature commit.
3. Use `docs/templates/ADR_TEMPLATE.md`.
4. Implementation follows the ADR. An ADR header that still says `proposed` may already match the code. Read `docs/current/ADR_AUDIT.md` before writing a second implementation.

## How code lands

Normal development is small commits on `main`, as `AGENTS.md` states. A task branch is for isolation, a milestone pull request, or two people in different worktrees. Pull requests use `.github/pull_request_template.md`.

External contributors do not need access to the pilot database, the pilot password, or production volumes. Use a database whose name contains `test`. See `docs/public/GETTING_STARTED.md`.

## What this project will not do in a pull request

- Add a root `LICENSE` that the copyright holders have not chosen.
- Reclassify a quarantined or rejected dataset as accepted.
- Mix OSM-derived data into a non-OSM release.
- Commit bulk geographic files, database dumps, or credentials.
- Claim a benchmark number that was not produced by a command recorded in the commit.

## Security reports

Use the process in `SECURITY.md`. Do not file exploit details as a public issue.
