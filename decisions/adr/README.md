# Architecture Decision Records

Use `docs/templates/ADR_TEMPLATE.md` for decisions affecting subsystem boundaries, data contracts, storage, identity, licensing, security, public interfaces, or long-term technology choices.

Do not create an ADR for every minor implementation detail. Record important decisions and the evidence that would cause them to be revisited.

## Status vocabulary

- **proposed** — recommended direction; not yet binding; requires validation or approval before implementation depends on it.
- **accepted** — binding for the scopes it declares; the Decision section states what is accepted and what remains proposed. Acceptance must name its authority (e.g., agreed project direction, owner decision).
- **deferred** — explicitly postponed pending defined evaluation criteria or a milestone; the ADR records the options and the criteria that will decide.
- **rejected** — considered and declined; rationale recorded so it is not re-proposed without new evidence.
- **superseded** — replaced by a later ADR (link it).
- **deprecated** — no longer recommended but not formally replaced.

An ADR may accept a *decision* (e.g., "separate evidence from canonical claims") while the detailed design it points to remains proposed — state the boundary explicitly in the Decision section.
