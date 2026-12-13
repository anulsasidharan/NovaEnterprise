---
title: Meeting notes - SRE weekly, 25 June 2026
doc_type: meeting_notes
owner_team: SRE
source: meetings/sre
---
# SRE weekly - 25 June 2026

**Attendees:** Noah Kim, Fatima Al-Sayed, Jonas Weber, Priya Nair (guest)

## Review of the week
- INC-2058 postmortem published. Payments Platform proposes automatic processor failover (ADR-016).
- Data Pipeline: schema contract checks from ADR-012 caught two upstream changes before they broke loads.
- Notification Service: dead-letter queue (ADR-013) has processed 1,200 undeliverable webhooks without
  delaying other customers.

## Alerts
- New alert: Payments API connection pool saturation > 80% (from ADR-014).
- Proposed alert: card processor error rate > 5% for 60s, to be wired to the failover decision.

## Risks
- Search Service index rebuilds still serve partial results during rebuild; Data Platform to draft an ADR
  (became ADR-017 after INC-2066).
