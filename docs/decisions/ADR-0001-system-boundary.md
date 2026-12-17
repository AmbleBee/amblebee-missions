# ADR-0001 — Static site and separate Intake service

Status: Documented existing design (not a new architectural approval).

## Context and observed decision

The repository builds a static public site and catalog; optional dynamic operations are provided by Intake. This lets browsing and static content be served separately from private administrative work. Do not treat a new API as permission to merge those boundaries.

## Consequences

Changes crossing this boundary require compatible contracts, appropriate data visibility and tests on both sides. A new architecture requires a separate proposed and approved decision.

## Evidence

[Architecture](../architecture.md), [repository README](../../README.md).
