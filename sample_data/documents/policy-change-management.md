---
title: Change Management Policy
doc_type: policy
owner_team: SRE
source: policies/change-management
---
# Change Management Policy

**Owner:** SRE · **Version:** 2.0 · **Effective:** 15 June 2026

## Scope
Applies to every production deployment of a critical or important service.

## Rules
1. Critical services (Payments API, Identity Service, Billing Engine) must use **progressive delivery**:
   canary or blue/green with automated rollback (see ADR-015).
2. No production changes to critical services on Fridays after 14:00 UTC or during a declared incident.
3. Every change references a ticket or ADR and has a documented rollback step.
4. Schema changes are backwards compatible for at least one release (expand/contract pattern).
5. Emergency changes require approval from the owning team lead and SRE on-call, recorded in the audit log.

## Review
Change failure rate and rollback time are reviewed in the quarterly reliability report.
