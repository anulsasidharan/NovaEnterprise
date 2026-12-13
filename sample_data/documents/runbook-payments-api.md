---
title: Runbook - Payments API
doc_type: runbook
owner_team: Payments Platform
source: runbooks/payments-api
---
# Runbook - Payments API

**Owning team:** Payments Platform · **On-call rotation:** payments-oncall · **Escalation:** SRE on-call

## Health signals
- Error rate (5xx + processor declines) - alert at 5%.
- p99 latency - alert at 1.5 s.
- PgBouncer pool saturation - alert at 80% (ADR-014).
- Processor error rate per provider - failover trigger at 5% for 60 s (ADR-016).

## Common procedures
### Connection pool saturation
1. Check PgBouncer stats for waiting clients.
2. Identify long-running statements on the primary; they should be impossible after the 2 s timeout.
3. If a reporting job is running on the primary, kill it and file a ticket - reporting belongs on the replica.

### Card processor degradation
1. Confirm the processor status page.
2. Failover is automatic (ADR-016). If it has not triggered, run `payments-cli failover --to secondary`
   and record the action in the audit log.

### Bad release
1. Canary guards roll back automatically (ADR-015).
2. For a manual rollback, promote the previous task definition revision and verify the error rate.

## Postmortem
Every SEV1/SEV2 requires a postmortem within 5 business days per the Incident Management Policy.
