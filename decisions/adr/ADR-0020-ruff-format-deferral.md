# ADR-0020 — Ruff format enablement deferred pending style-churn burn-down

- **Status:** deferred
- **Date:** 2026-12-16
- **Decision owner:** Meridian project owner
- **Related tasks:** GitHub #138 (waves 1–3 cleared lint ignores; this wave cleared the remaining S104/S110/S310/S603/S607/S608 families); `pyproject.toml` `[tool.ruff]`; `.github/workflows/python-static-quality.yml`

## Context

Issue #22 introduced `ruff check` with `select = ["E", "F", "B", "S", "UP"]`.
Waves 1–3 of #138 (PRs #153, #174, #176) plus the wave-4 change that records
this ADR removed every lint ignore except `E501` and `S101`; `F` remains
fail-on and clean. The companion question — whether to also run
`ruff format --check` in CI — was explicitly deferred because the formatter
would rewrite a large fraction of the tree.

Measured on `main` at the wave-4 branch point (ruff 0.17.8, the pinned CI
version in `requirements-static.txt`):

- `ruff format --check meridian tests scripts benchmarks` reports
  **752 files would be reformatted, 155 files already formatted**
  (~83 % of Python files), with a `--diff` of ~78k lines.
- `ruff format` is a whole-file rewriter: it cannot be applied partially,
  so "fix only the files you touch" is not available as a strategy.

The repository currently has multiple concurrent agent lanes editing
`meridian/**` (mypy/bandit burn-down, feature work). A one-shot
reformat of 752 files would conflict with essentially every open lane and
make blame/history review impossible.

## Requirements and constraints

- Do not weaken existing checks; `ruff check` must stay green throughout.
- `ruff format --check` must eventually gate CI, or the deferral must be
  explicit and revisitable — silent permanent deferral is not acceptable.
- The reformat must land as its own reviewable change, not mixed into
  feature PRs.
- Formatting must not change behaviour; verification is `ruff check` +
  the existing pytest suite.

## Options considered

### Option A — Enable `ruff format --check` now and reformat the repo

Run `ruff format meridian tests scripts benchmarks`, commit the ~78k-line
diff, and add a `ruff format --check` step to
`python-static-quality.yml`.

- Advantages: closes the issue completely in one wave; no lingering debt.
- Disadvantages: ~752-file diff cannot be meaningfully reviewed; guaranteed
  merge conflicts with every concurrent lane touching Python; pollutes
  `git blame` for the entire history.
- Cost/risk: high churn, high conflict risk, low reviewability.

### Option B — Defer with explicit enablement criteria (chosen)

Record this ADR, keep `ruff format` unenabled, and define measurable
criteria for a dedicated format-only PR.

- Advantages: honest about CURRENT behaviour; bounds the blast radius;
  the eventual reformat lands as one atomic, reviewable commit.
- Disadvantages: the tree remains unformatted until the burn-down PR;
  new code written before then will add to the eventual diff.
- Cost/risk: low; the debt is bounded and now has an owner-visible trigger.

### Option C — Per-file format opt-in (`ruff format` on changed files only)

Format only files touched by each PR.

- Advantages: gradual convergence.
- Disadvantages: `ruff format --check` cannot be enabled repo-wide until
  convergence completes anyway; per-file formatting creates inconsistent
  style and still conflicts on shared files. Rejected as strictly worse
  than B for the same end state.

## Decision

1. **`ruff format --check` is NOT enabled** in
   `.github/workflows/python-static-quality.yml` at this time. The workflow
   comment and `pyproject.toml` comment point to this ADR.
2. `E501` remains in `[tool.ruff.lint].ignore`, explicitly coupled to this
   deferral: line-length violations are most cheaply resolved by the same
   `ruff format` pass (the formatter wraps code to `line-length = 100`;
   residual long strings/comments can be hand-fixed in the same PR).
3. Enablement criteria — ALL must hold before the format PR is opened:
   - No open PRs or active agent lanes touching `meridian/**`, `tests/**`,
     `scripts/**`, or `benchmarks/**` (check `gh pr list` and agent
     handoffs; the mypy/bandit lane must be merged or explicitly paused).
   - A dedicated branch `chore/ruff-format` containing ONLY the
     `ruff format` output plus this ADR's status flip — no other edits.
   - `ruff check meridian tests scripts benchmarks` remains clean after
     formatting (formatter must not introduce lint findings; fix any
     residual `E501` long strings/comments in the same commit).
   - Offline pytest suite passes at the same rate as the pre-format
     baseline (formatting is behaviour-preserving; any test delta is a
     formatting bug to fix, not a baseline to update).
4. After the format PR merges, add a `ruff format --check meridian tests
   scripts benchmarks` step to the `ruff` job in
   `python-static-quality.yml` and remove `E501` from the ignore list if
   fully clean (or keep it with a narrowed per-file scope if residual
   unavoidable long lines remain — record which in the PR).
5. Revisit trigger: if the measured reformat count drops below ~100 files
   (e.g., via organic convergence or a prior partial effort), the format
   PR may be opened earlier under the same criteria.

## Rationale

The lint burn-down is complete and verified; the only remaining gap is a
mechanical, whole-tree style migration whose cost is dominated by merge
conflicts and reviewability, not by the formatting itself. Deferring with
written criteria preserves the option value at near-zero carrying cost,
whereas forcing it now would damage every concurrent lane for no functional
gain.

## Consequences

- Positive: lint surface is now fully enforced except documented
  `E501`/`S101`; no mega-diff blocks feature work; enablement is a
  checklist, not a judgement call.
- Trade-offs: style inconsistency persists until the format PR; `E501`
  stays ignored longer than ideal.
- Migration/compatibility: none — `ruff format` is behaviour-preserving;
  the eventual PR must still pass the full test suite.
- Security/licensing/operations: none; no runtime or data changes.

## Validation plan

- `ruff check meridian tests scripts benchmarks` — clean (verified this wave).
- `ruff format --check` count re-measured at enablement time; criteria in
  §Decision.3 re-verified against live `gh pr list`.
- Post-format: full offline pytest + CI `canonical-quality` (PostGIS) green.

## Revisit conditions

- All Decision.3 criteria met → open the format PR.
- A new lint/format rule version bump (e.g., ruff pin change in
  `requirements-static.txt`) → re-measure the diff; the criteria still
  apply to the new baseline.
- If `E501` is cleared independently of formatting → remove it from
  `ignore` in that PR and update this ADR's Decision.4 note.
