---
title: Data Retention and Access Policy
doc_type: policy
owner_team: Data Platform
source: policies/data-retention
---
# Data Retention and Access Policy

**Owner:** Data Platform (Priya Nair) · **Version:** 1.4 · **Effective:** 1 March 2026

## Retention periods
- Payment transaction records: 7 years (regulatory).
- Authentication logs: 13 months.
- Product analytics events: 25 months, then aggregated.
- Incident records, postmortems and ADRs: retained indefinitely as organisational memory.

## Access
- Customer-identifying data is available only to the owning team and Customer Success.
- Research and reporting tools may query the warehouse **read-only**; write access requires a change ticket.
- Every automated query is logged with the requesting user and purpose.

## Deletion requests
Customer deletion requests are executed by the Data Platform team within 30 days and confirmed in writing.
