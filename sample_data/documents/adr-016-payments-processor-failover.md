---
title: ADR-016 - Multi-processor failover for card payments
doc_type: architecture_decision
owner_team: Payments Platform
source: architecture/decisions
---
# ADR-016: Multi-processor failover for card payments

**Status:** Accepted · **Date:** 1 July 2026 · **Owner:** Payments Platform · **Addresses:** INC-2058

## Context
During INC-2058 the primary card processor degraded and the Payments API had no automatic failover. The
manual switch to the secondary processor took 70 minutes and affected Acme Logistics and Juniper Foods.

## Decision
- The Payments API monitors the primary processor error rate. When it exceeds **5% for 60 seconds**, new
  authorisations are **routed to the secondary processor automatically**.
- Failback happens after 10 minutes of healthy primary responses.
- Both processors are exercised weekly with synthetic transactions so the secondary path never goes stale.

## Consequences
- Slightly higher processing fees during failover windows.
- Reconciliation must handle transactions split across two processors (Billing Engine change tracked in PRJ-01).
