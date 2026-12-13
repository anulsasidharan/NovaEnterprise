---
title: Q2 2026 Reliability Summary
doc_type: report
owner_team: SRE
source: reports/reliability
---
# Q2 2026 Reliability Summary (April - June 2026)

**Prepared by:** SRE · **Published:** 10 July 2026

## Overview
Five incidents occurred in Q2 2026: three on the Payments API (INC-2031, INC-2044, INC-2058), one on the
Identity Service (INC-2039) and one on the Data Pipeline (INC-2050). Q2 availability for critical services
was 99.87%, below the 99.95% target, driven entirely by the Payments API.

## Incidents by service
| Service | Incidents | Severity | Impacted customers |
|---------|-----------|----------|--------------------|
| Payments API | INC-2031, INC-2044, INC-2058 | SEV1, SEV2, SEV2 | Acme Logistics, Borealis Bank, Delta Retail, Granite Insurance, Juniper Foods |
| Identity Service | INC-2039 | SEV2 | Granite Insurance, Cedar Health |
| Data Pipeline | INC-2050 | SEV3 | Borealis Bank, Evergreen Energy |

## Decisions taken to prevent recurrence
- Payments API: ADR-014 (connection pooling and query timeouts), ADR-015 (canary deployments with
  automated rollback), ADR-016 (multi-processor failover). All owned by the Payments Platform team.
- Identity Service: ADR-011 implementation accelerated (automated certificate rotation).
- Data Pipeline: ADR-012 schema contracts enforced.

## Outlook for Q3
The Payments Resilience Program (PRJ-01) must complete failover testing before the holiday peak.
