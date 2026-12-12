# Postmortem: Payments API Latency Spike — Q4 2023

**Incident:** inc-001  
**Service:** Payments API  
**Severity:** P1  
**Date:** 2023-10-15  
**Duration:** 3h 30m (09:00–12:30 UTC)

## Summary

The Payments API experienced a severe latency spike during peak Black Friday pre-sale traffic.
P95 latency rose from 120 ms to over 4,500 ms. Three enterprise customers — Acme Corp,
GlobalRetail Group, and QuickTrade — were directly impacted with failed or delayed payment
processing.

## Root Cause

Connection pool exhaustion in the Payments API's upstream database connection pool.
Traffic was 4× higher than the previous peak. The connection pool was configured with a maximum
of 20 connections, which saturated within 8 minutes of the traffic spike.

Once the pool was exhausted, new requests queued indefinitely. The existing timeout of 30 seconds
meant cascading failures across dependent services, including the Billing Engine.

## Timeline

| Time (UTC) | Event |
|------------|-------|
| 09:00 | Traffic spike begins — Black Friday pre-sale launch |
| 09:08 | Connection pool reaches 100% utilisation |
| 09:12 | P95 latency exceeds 2,000 ms — PagerDuty alert fires |
| 09:25 | Payments Team on-call engineer acknowledges |
| 09:40 | Root cause identified: pool exhaustion |
| 10:00 | Emergency pool size increase deployed |
| 12:30 | Latency returns to baseline — incident resolved |

## Impact

- **Customers affected:** Acme Corp (cust-001), GlobalRetail Group (cust-003), QuickTrade (cust-007)
- **Failed transactions:** approximately 1,200 over 3.5 hours
- **Revenue impact:** estimated $45,000 in delayed transactions

## Contributing Factors

1. No load test was run before the Black Friday pre-sale
2. The connection pool size had not been reviewed since the service was first deployed
3. No circuit breaker existed to shed load from the Billing Engine during degradation

## Corrective Actions

1. **Immediate (done):** Connection pool increased from 20 to 100 connections
2. **Short-term (ADR-007):** Circuit breaker pattern mandated for all external API calls
3. **Medium-term:** Load testing before all major commercial events
4. **Long-term:** Autoscaling for the Payments API connection layer

## Decision Record

This incident led to ADR-007: *Circuit breakers on all external API calls*.
The Payments Team adopted the Hystrix-compatible circuit breaker library to prevent cascading failures.

## Lessons Learned

- Capacity limits must be reviewed before known traffic events
- Circuit breakers are non-optional for revenue-critical services
- 30-second HTTP timeouts are too long for user-facing flows — reduce to 5 seconds
