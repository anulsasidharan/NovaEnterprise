---
title: ADR-015 - Canary deployments with automated rollback for the Payments API
doc_type: architecture_decision
owner_team: Payments Platform
source: architecture/decisions
---
# ADR-015: Canary deployments with automated rollback for the Payments API

**Status:** Accepted · **Date:** 3 June 2026 · **Owner:** Payments Platform · **Addresses:** INC-2044

## Context
INC-2044 shipped an idempotency-key regression to 100% of Payments API traffic in one step. Duplicate charges
were created for Granite Insurance and Delta Retail before the release was rolled back 75 minutes later.

## Decision
- Every Payments API release is deployed as a **canary to 5% of traffic** for at least 15 minutes.
- Two guards can trigger an **automatic rollback within 3 minutes**: the duplicate-charge detector and an
  error-rate increase of more than 1 percentage point versus the baseline.
- Promotion to 100% requires the canary to pass both guards and a payments contract test run.

## Consequences
- Slower releases (typically +20 minutes) in exchange for bounded blast radius.
- Requires the deployment pipeline to support weighted routing (implemented in PRJ-01).
