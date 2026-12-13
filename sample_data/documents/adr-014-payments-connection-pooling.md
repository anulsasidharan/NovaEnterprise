---
title: ADR-014 - Adopt PgBouncer connection pooling and query timeouts for the Payments API
doc_type: architecture_decision
owner_team: Payments Platform
source: architecture/decisions
---
# ADR-014: Adopt PgBouncer connection pooling and query timeouts for the Payments API

**Status:** Accepted · **Date:** 28 April 2026 · **Owner:** Payments Platform · **Addresses:** INC-2031

## Context
During INC-2031 the Payments API exhausted its database connection pool when a traffic spike coincided with
a slow reporting query. Each API instance kept its own pool, so autoscaling made the problem worse.

## Decision
1. All Payments API instances connect through **PgBouncer in transaction mode** with a global cap of 150
   server connections.
2. A hard **statement timeout of 2 seconds** is enforced for transactional queries.
3. Reporting and analytics queries move to a **read replica**; they are forbidden on the primary.
4. A **pool saturation alert** fires at 80% utilisation.

## Consequences
- Connection storms during autoscaling are prevented.
- Long-running queries fail fast instead of blocking payments.
- Reporting latency may increase slightly due to replica lag (acceptable, up to 30 seconds).

## Alternatives considered
- Larger direct pools: rejected, only delays saturation.
- Application-level circuit breaker only: rejected, does not address the root cause.
