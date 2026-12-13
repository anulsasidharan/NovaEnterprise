---
title: Postmortem INC-2031 - Payments API outage (connection pool exhaustion)
doc_type: report
owner_team: Payments Platform
source: incident-management/postmortems
---
# Postmortem INC-2031 - Payments API outage

**Incident:** INC-2031 · **Severity:** SEV1 · **Service:** Payments API · **Date:** 14 April 2026 (Q2 2026)
**Duration:** 10:12 - 12:48 UTC (2h36m) · **Owning team:** Payments Platform (lead: Maya Okafor)

## Summary
On 14 April 2026 the Payments API stopped authorising payments for 2 hours and 36 minutes. A traffic spike
from a Delta Retail flash sale coincided with a long-running reporting query that held database connections
open. The direct connection pool (max 200) was exhausted and every new authorisation request timed out.

## Customer impact
Customers impacted: **Acme Logistics**, **Borealis Bank** and **Delta Retail**. All three enterprise customers
saw checkout errors (HTTP 503) and opened tickets TKT-5001, TKT-5002 and TKT-5003. Approximately 41,000
payment attempts failed; no duplicate charges occurred.

## Root cause
1. Reporting queries ran against the primary Payments database and held connections for up to 90 seconds.
2. The Payments API used a direct per-instance connection pool with no global limit and no statement timeout.
3. Autoscaling added API instances during the spike, which multiplied the number of open connections.

## Timeline
- 10:12 traffic spike begins; p99 latency rises
- 10:19 alert: Payments API error rate > 5%
- 10:31 incident declared SEV1, Payments Platform and SRE paged
- 11:40 slow reporting query identified and killed; pool still saturated by retries
- 12:20 API instances restarted with a lower pool size
- 12:48 error rate back to baseline; incident resolved

## Decisions to prevent recurrence
- **ADR-014** (accepted 28 April 2026): adopt PgBouncer connection pooling in transaction mode, add a hard
  2-second statement timeout, and move reporting queries to a read replica.
- Load test the Payments API at 3x peak before the next quarter (owner: Daniel Reyes).
- Add a connection-pool saturation alert (owner: SRE, Noah Kim).

## Follow-up
The Payments Resilience Program (PRJ-01) tracks these actions.
