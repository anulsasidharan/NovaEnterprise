# ADR-007: Circuit Breakers on All External API Calls

**Status:** Accepted  
**Date:** 2023-11-05  
**Service:** All services with external dependencies  
**Owners:** Payments Team, Platform Team

## Context

The Payments API Q4 2023 latency spike (inc-001) demonstrated that a cascade failure can propagate
through dependent services when no load-shedding mechanism exists. The connection pool exhaustion
in the Payments API caused the Billing Engine to queue requests indefinitely, amplifying the outage.

The incident review concluded that circuit breakers are non-optional for revenue-critical services
with external dependencies.

## Decision

All services that call external APIs or cross-service HTTP endpoints MUST implement the circuit
breaker pattern. The circuit breaker must:

1. Trip to OPEN state after 5 consecutive failures or a 50% failure rate over 10 seconds
2. Probe with a single request every 30 seconds while OPEN (HALF-OPEN state)
3. Close after 3 consecutive successful probes
4. Return a 503 (Service Unavailable) with a `Retry-After` header when OPEN

The recommended implementation is the `circuitbreaker` Python library or the `resilience4j` Java
library. Any language-native alternative that implements the same state machine is acceptable.

## Consequences

**Positive:**
- Cascading failures are bounded — a downstream outage cannot take down an upstream service
- Recovery is automatic — no manual intervention to reset the circuit
- Observability: circuit breaker state is exposed as a Prometheus metric

**Negative:**
- Adds latency overhead (~0.1 ms per request) for state checks
- Requires tuning (failure threshold, probe interval) per service, adding operational complexity
- May cause false OPEN trips on bursty but healthy services without careful threshold tuning

## Related Incidents

- inc-001: Payments API Q4 2023 — the incident that motivated this ADR
- inc-004: Payments API Q1 2024 — circuit breaker would have limited the blast radius

## Implementation Status

| Service | Status | Notes |
|---------|--------|-------|
| Payments API | Done | Added 2023-11-10 |
| Billing Engine | Done | Added 2023-11-15 |
| Notification Service | Done | Added 2023-12-01 |
| Identity Service | In progress | Target 2024-Q1 |
| Data Pipeline | Planned | Target 2024-Q2 |
