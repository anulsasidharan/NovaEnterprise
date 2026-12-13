-- Minimal Postgres/Supabase seed (subset of sample_data). For the full demo dataset run
--   python scripts/seed.py && python scripts/seed_graph.py && python scripts/ingest.py
-- against DATABASE_URL pointing at Supabase.

insert into teams (id, name, lead_employee_id, member_count, focus) values
  ('team-payments', 'Payments Platform', 'emp-001', 5, 'Payment processing, card networks, billing correctness'),
  ('team-identity', 'Identity', 'emp-005', 4, 'Authentication, SSO, sessions and access control'),
  ('team-sre', 'SRE', 'emp-016', 3, 'Reliability, incident management, notifications, observability')
on conflict (id) do nothing;

insert into employees (id, name, title, team_id, email) values
  ('emp-001', 'Maya Okafor', 'Engineering Manager, Payments', 'team-payments', 'maya.okafor@novaenterprise.example'),
  ('emp-005', 'Lena Fischer', 'Engineering Manager, Identity', 'team-identity', 'lena.fischer@novaenterprise.example'),
  ('emp-016', 'Noah Kim', 'SRE Lead', 'team-sre', 'noah.kim@novaenterprise.example')
on conflict (id) do nothing;

insert into services (id, name, slug, description, tier, owning_team_id, status) values
  ('svc-payments-api', 'Payments API', 'payments-api', 'Card and bank payment processing API.', 'critical', 'team-payments', 'operational'),
  ('svc-identity', 'Identity Service', 'identity-service', 'Authentication, SSO/SAML, sessions.', 'critical', 'team-identity', 'operational')
on conflict (id) do nothing;

insert into customers (id, name, industry, tier, region, arr, status, since) values
  ('cust-acme', 'Acme Logistics', 'Logistics', 'enterprise', 'EU', 1250000, 'active', '2021-03-15'),
  ('cust-borealis', 'Borealis Bank', 'Financial Services', 'enterprise', 'EU', 2100000, 'active', '2020-09-01'),
  ('cust-delta', 'Delta Retail', 'Retail', 'enterprise', 'US', 1680000, 'active', '2019-11-20')
on conflict (id) do nothing;

insert into customer_services (customer_id, service_id) values
  ('cust-acme', 'svc-payments-api'), ('cust-borealis', 'svc-payments-api'), ('cust-delta', 'svc-payments-api')
on conflict do nothing;

insert into incidents (id, incident_number, title, severity, service_id, started_at, resolved_at, root_cause, impact_summary, status) values
  ('inc-2031', 'INC-2031', 'Payments API outage - database connection pool exhaustion', 'sev1', 'svc-payments-api',
   '2026-04-14T10:12:00Z', '2026-04-14T12:48:00Z',
   'A traffic spike exhausted the Payments API database connection pool.',
   'Payment authorisations failed for 2h36m.', 'resolved')
on conflict (id) do nothing;

insert into incident_customers (incident_id, customer_id, impact_minutes) values
  ('inc-2031', 'cust-acme', 156), ('inc-2031', 'cust-borealis', 156), ('inc-2031', 'cust-delta', 156)
on conflict do nothing;

insert into decisions (id, decision_number, title, status, decided_at, summary, rationale, owner_team_id, document_slug, service_ids) values
  ('dec-014', 'ADR-014', 'Adopt PgBouncer connection pooling and query timeouts for the Payments API', 'accepted', '2026-04-28',
   'Payments API connects through PgBouncer with a 2s statement timeout; reporting moves to a read replica.',
   'INC-2031 exhausted the direct connection pool.', 'team-payments', 'adr-014-payments-connection-pooling', '["svc-payments-api"]')
on conflict (id) do nothing;

insert into decision_incidents (decision_id, incident_id) values ('dec-014', 'inc-2031') on conflict do nothing;

insert into organizational_memory (topic, content, tags) values
  ('fiscal_calendar', 'Fiscal quarters follow the calendar year: Q1 Jan-Mar, Q2 Apr-Jun, Q3 Jul-Sep, Q4 Oct-Dec.', '["time","reporting"]')
on conflict do nothing;
