# Postmortem: Payments API Rate-Limiter Misconfiguration — Q2 2024

**Incident:** inc-008  
**Service:** Payments API  
**Severity:** P2  
**Date:** 2024-05-30  
**Duration:** 1h 30m (13:00–14:30 UTC)

## Summary

The Payments API rate limiter was accidentally reconfigured to 10 requests per minute per customer
(down from 1,000 per minute) during a routine configuration audit. Two enterprise customers —
Acme Corp and TechNova Solutions — experienced transaction throttling during the lunch-hour peak.

## Root Cause

A configuration management script used a default value instead of the production value when
comparing and committing the rate-limit settings. The script had insufficient validation to flag
when a value being written was 100× lower than the existing value.

## Timeline

| Time (UTC) | Event |
|------------|-------|
| 13:00 | Configuration script runs as part of scheduled audit |
| 13:02 | Rate limit changed from 1000 rpm to 10 rpm |
| 13:15 | Customer support tickets arrive from Acme Corp |
| 13:20 | On-call engineer investigates — identifies config change via audit log |
| 13:30 | Rate limit restored to 1000 rpm |
| 14:30 | Monitoring shows all metrics back to baseline |

## Impact

- **Customers affected:** Acme Corp (cust-001), TechNova Solutions (cust-002)
- **Throttled transactions:** approximately 400
- **Revenue impact:** estimated $8,000

## Contributing Factors

1. Configuration script lacked bounds-checking on rate limit values
2. No human review required for configuration changes below a change-risk threshold
3. Audit log alert threshold did not cover rate-limit changes

## Corrective Actions

1. **Immediate:** Manual review required for any rate-limit reduction above 20%
2. **Short-term:** Configuration scripts enforce a minimum floor of 100 rpm
3. **Medium-term:** Audit log alerts on any configuration change to production rate limits

## Decision Records

This incident was incorporated into the quarterly reliability review (Q2 2024).
The Payments Team updated their change management runbook to require two-person review for any
configuration change that affects request throughput.

## Lessons Learned

- Automation scripts must validate that new values are within expected ranges, not just valid types
- Rate limit configuration must be treated as a production database value, not an infra parameter
