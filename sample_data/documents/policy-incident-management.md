---
title: Incident Management Policy
doc_type: policy
owner_team: SRE
source: policies/incident-management
---
# Incident Management Policy

**Owner:** SRE (Noah Kim) · **Version:** 3.2 · **Effective:** 1 January 2026

## Severity definitions
- **SEV1** - a critical service (Payments API, Identity Service, Billing Engine) is unavailable for most
  customers. Page the owning team and SRE immediately; executive update every 30 minutes.
- **SEV2** - a critical service is degraded, or an important service is unavailable. Page the owning team.
- **SEV3** - an important or standard service is degraded. Handle during business hours.
- **SEV4** - cosmetic or single-customer issue.

## Ownership
Every service has exactly one owning team recorded in the service catalogue. The owning team runs the
incident, writes the postmortem within 5 business days and proposes architectural decisions (ADRs) to
prevent recurrence.

## Postmortems
Postmortems are blameless, list every impacted customer, and must link the ADRs that address the root cause.
Customer Success notifies impacted customers within 24 hours of resolution.

## Reporting
The quarterly reliability report summarises incidents by service, impacted customers and open actions.
Fiscal quarters follow the calendar year: Q1 = January-March, Q2 = April-June, Q3 = July-September,
Q4 = October-December.
