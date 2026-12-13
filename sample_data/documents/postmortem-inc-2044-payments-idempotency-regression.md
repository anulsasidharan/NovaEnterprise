---
title: Postmortem INC-2044 - Payments API idempotency-key regression
doc_type: report
owner_team: Payments Platform
source: incident-management/postmortems
---
# Postmortem INC-2044 - Payments API idempotency-key regression

**Incident:** INC-2044 · **Severity:** SEV2 · **Service:** Payments API · **Date:** 22 May 2026 (Q2 2026)
**Duration:** 15:05 - 16:20 UTC · **Owning team:** Payments Platform

## Summary
Release 4.18 of the Payments API changed how idempotency keys are hashed. Clients that retried a request
after a network timeout received a *new* charge instead of the cached original response. Duplicate charges
were created for a subset of transactions until the release was rolled back.

## Customer impact
Customers impacted: **Granite Insurance** and **Delta Retail**. 312 duplicate charges were refunded within
24 hours (tickets TKT-5005 and TKT-5006).

## Root cause
The release was deployed to 100% of traffic in a single step. The idempotency regression was not covered by
the integration test suite because retries were only tested with identical request bodies.

## Decisions to prevent recurrence
- **ADR-015** (accepted 3 June 2026): canary deployments for the Payments API - 5% of traffic first, with
  automated rollback when the duplicate-charge guard or the error-rate guard trips.
- Add a retry-with-timeout scenario to the payments contract tests (owner: Sofia Lindqvist).

## Lessons
Consequential financial APIs need progressive delivery; a rollback that takes 75 minutes is too slow.
