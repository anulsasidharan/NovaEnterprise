# Data Retention Policy

**Version:** 2.1  
**Owner:** Security Team  
**Last Updated:** 2024-03-01  
**Review Cycle:** Annual

## Overview

This policy defines how NovaEnterprise retains, archives, and deletes data across all production
systems. All engineering teams are required to comply with this policy.

## Retention Schedules

| Data Category | Retention Period | Storage Tier | Notes |
|---------------|-----------------|--------------|-------|
| Application logs | 90 days | Hot | Searchable in Elasticsearch |
| Audit logs | 7 years | Cold archive | Compliance requirement |
| Customer transaction records | 7 years | Hot → Cold | Move to cold after 1 year |
| Incident records | Indefinite | Hot | Required for SLA reporting |
| Research session data | 180 days | Hot | Shorter if customer requests |
| Embedding vectors | 2 years | Hot | Recalculate from docs on expiry |
| Graph snapshots | 30 days | Hot | Daily snapshots, rolling |

## Classification Levels

**Public:** Marketing materials, public documentation — no retention limit  
**Internal:** Engineering docs, runbooks — retain for duration of relevance  
**Confidential:** Customer PII, financial records — 7 years, encrypted at rest  
**Restricted:** Security keys, credentials — rotate every 90 days, purge on rotation

## Deletion Procedures

Deletion of confidential data requires a deletion request submitted via the approval gate
(`/api/v1/documents/{id}/delete-request`). Requests must be approved by an admin-role user.
Soft deletes are recorded in the audit log. Physical deletion occurs within 72 hours of approval.

## Exceptions

Exceptions to this policy require written approval from the Security Team and Legal. All
exceptions are logged in the exception register.

## Compliance

This policy supports compliance with GDPR Article 5(e) (storage limitation), SOC 2 Type II
(CC6.5), and ISO 27001 Annex A.8.3.
