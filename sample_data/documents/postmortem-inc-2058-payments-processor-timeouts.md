---
title: Postmortem INC-2058 - Payments API card processor timeouts
doc_type: report
owner_team: Payments Platform
source: incident-management/postmortems
---
# Postmortem INC-2058 - Payments API card processor timeouts

**Incident:** INC-2058 · **Severity:** SEV2 · **Service:** Payments API · **Date:** 18 June 2026 (Q2 2026)
**Duration:** 18:20 - 20:05 UTC · **Owning team:** Payments Platform

## Summary
The primary card processor degraded during the evening peak. The Payments API kept routing card
authorisations to the degraded processor because failover to the secondary processor was a manual runbook
step. Card declines and timeouts were elevated for 1h45m.

## Customer impact
Customers impacted: **Acme Logistics** (EU checkout traffic) and **Juniper Foods** (APAC). Tickets TKT-5007
and TKT-5008 were raised. Roughly 9% of card attempts in the window failed.

## Root cause
No automatic failover between card processors; the on-call engineer needed 70 minutes to complete the manual
switch because the runbook was out of date.

## Decisions to prevent recurrence
- **ADR-016** (accepted 1 July 2026): multi-processor failover - route to the secondary processor
  automatically when the primary error rate exceeds 5% for 60 seconds.
- Rewrite the Payments API runbook and rehearse failover quarterly (owner: Arjun Mehta).
