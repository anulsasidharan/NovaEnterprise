---
title: Postmortem INC-2039 - Identity Service SAML metadata rotation failure
doc_type: report
owner_team: Identity
source: incident-management/postmortems
---
# Postmortem INC-2039 - Identity Service SAML metadata rotation failure

**Incident:** INC-2039 · **Severity:** SEV2 · **Service:** Identity Service · **Date:** 6 May 2026 (Q2 2026)
**Owning team:** Identity (lead: Lena Fischer)

## Summary
The signing certificate published in the Identity Service SAML metadata expired. Identity providers of two
enterprise customers rejected assertions and SSO logins failed for 1h40m.

## Customer impact
Customers impacted: **Granite Insurance** and **Cedar Health**. Ticket TKT-5004 was raised by Granite.

## Root cause
Certificate rotation was a calendar reminder, not an automated job. The reminder was missed during a
holiday week.

## Decisions to prevent recurrence
- **ADR-011** already covers automated rotation 14 days before expiry; the implementation was accelerated
  and shipped on 20 May 2026 as part of the Identity Modernisation project (PRJ-02).
- Alert on any certificate expiring within 30 days (owner: Grace Chen).
