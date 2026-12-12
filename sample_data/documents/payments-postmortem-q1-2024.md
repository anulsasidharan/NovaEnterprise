# Postmortem: Payments API Outage — Q1 2024

**Incident:** inc-004  
**Service:** Payments API  
**Severity:** P1  
**Date:** 2024-01-22  
**Duration:** 3h 00m (11:00–14:00 UTC)

## Summary

The Payments API was completely unavailable for three hours due to a misconfigured blue-green
deployment. All four enterprise customers using the Payments API — Acme Corp, TechNova Solutions,
GlobalRetail Group, and QuickTrade — experienced total payment processing outage.

## Root Cause

A blue-green deployment was performed to roll out a database schema migration. The cutover script
had a logic error that pointed 100% of traffic to the new (green) environment before the database
migration completed. The green environment rejected all requests because the new schema required
a column (`payment_reference_v2`) that did not yet exist.

## Timeline

| Time (UTC) | Event |
|------------|-------|
| 11:00 | Blue-green cutover begins |
| 11:03 | Green environment starts receiving all traffic |
| 11:04 | 100% of Payments API requests return 500 |
| 11:05 | PagerDuty fires P1 — entire Payments Team called in |
| 11:30 | Root cause identified: premature traffic cutover |
| 11:35 | Traffic rolled back to blue environment |
| 12:00 | Full service restored to blue environment |
| 12:00–14:00 | Database migration completed on green; green re-deployed correctly |
| 14:00 | Full green deployment live — incident fully resolved |

## Impact

- **Customers affected:** Acme Corp (cust-001), TechNova Solutions (cust-002), GlobalRetail Group
  (cust-003), QuickTrade (cust-007)
- **Complete outage duration:** 29 minutes (11:00–11:35 traffic rollback)
- **Degraded service duration:** 2.5 hours (incomplete migration in green)
- **Revenue impact:** estimated $120,000

## Contributing Factors

1. The cutover script lacked a health check gate before shifting traffic
2. No canary deployment phase — traffic moved immediately 100%/0%
3. Schema migrations and traffic cutover were coupled in a single script
4. Post-migration smoke tests were not automated

## Corrective Actions

1. **Immediate:** Automated rollback triggered when health check fails during cutover
2. **Short-term (adopted after this incident):** Canary deployments — 10%/50%/100% traffic shift
   with 5-minute observation windows at each stage
3. **Medium-term:** Decouple schema migrations from deployment scripts
4. **Long-term:** Deployment runbook reviewed and approved by two engineers before every migration

## Decision Records Referenced

- **ADR-004:** Hybrid retrieval strategy (prior) — referenced as an example of good ADR practice
- **New practice:** Canary releases mandated for all services with revenue impact

## Lessons Learned

- Blue-green is insufficient without automated health gates at the traffic cutover step
- Schema migrations must complete and be verified before traffic is switched
- Revenue-critical services require a canary phase, not direct blue-green
