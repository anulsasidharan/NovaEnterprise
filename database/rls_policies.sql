-- Row Level Security for Supabase.
--
-- TEACHING POINT: the backend talks to Postgres with the *service role* key and
-- bypasses RLS (it enforces RBAC itself). RLS protects data when the browser
-- talks to Supabase directly with the anon key + a user JWT. The user's app
-- role lives in the JWT claim  app_metadata.role  ('admin' | 'analyst' | 'viewer').

create or replace function app_role() returns text
language sql stable as $$
  select coalesce(
    nullif(current_setting('request.jwt.claims', true), '')::jsonb -> 'app_metadata' ->> 'role',
    'viewer'
  );
$$;

do $$
declare t text;
begin
  for t in select unnest(array['profiles','teams','employees','customers','services','customer_services','projects',
                               'incidents','incident_customers','tickets','decisions','decision_incidents','documents',
                               'document_chunks','research_sessions','research_queries','workflow_events',
                               'approval_requests','user_memory','organizational_memory','audit_logs'])
  loop
    execute format('alter table %s enable row level security', t);
  end loop;
end $$;

-- profiles: users see themselves; admins see everyone
drop policy if exists profiles_self_read on profiles;
create policy profiles_self_read on profiles for select using (id = auth.uid() or app_role() = 'admin');
drop policy if exists profiles_self_update on profiles;
create policy profiles_self_update on profiles for update using (id = auth.uid()) with check (id = auth.uid());

-- enterprise records + documents: readable by every authenticated user
do $$
declare t text;
begin
  for t in select unnest(array['teams','employees','customers','services','customer_services','projects','incidents',
                               'incident_customers','tickets','decisions','decision_incidents','documents',
                               'document_chunks','organizational_memory'])
  loop
    execute format('drop policy if exists %s_read on %s', t, t);
    execute format('create policy %s_read on %s for select using (auth.role() = ''authenticated'')', t, t);
  end loop;
end $$;

-- documents: analysts and admins may upload; only admins may delete
drop policy if exists documents_insert on documents;
create policy documents_insert on documents for insert with check (app_role() in ('analyst','admin'));
drop policy if exists documents_delete on documents;
create policy documents_delete on documents for delete using (app_role() = 'admin');

-- research sessions / queries / events: owner or admin
drop policy if exists research_sessions_owner on research_sessions;
create policy research_sessions_owner on research_sessions for all
  using (user_id = auth.uid() or app_role() = 'admin') with check (user_id = auth.uid());
drop policy if exists research_queries_owner on research_queries;
create policy research_queries_owner on research_queries for select
  using (exists (select 1 from research_sessions s where s.id = research_queries.session_id and (s.user_id = auth.uid() or app_role() = 'admin')));
drop policy if exists workflow_events_owner on workflow_events;
create policy workflow_events_owner on workflow_events for select
  using (exists (select 1 from research_sessions s where s.id = workflow_events.session_id and (s.user_id = auth.uid() or app_role() = 'admin')));

-- user memory is private to the user
drop policy if exists user_memory_owner on user_memory;
create policy user_memory_owner on user_memory for all using (user_id = auth.uid()) with check (user_id = auth.uid());

-- approvals: readable by analysts/admins, decided by admins (writes happen through the backend)
drop policy if exists approval_requests_read on approval_requests;
create policy approval_requests_read on approval_requests for select using (app_role() in ('analyst','admin'));
drop policy if exists approval_requests_admin on approval_requests;
create policy approval_requests_admin on approval_requests for update using (app_role() = 'admin');

-- audit logs: analysts and admins read; nobody updates or deletes through the API
drop policy if exists audit_logs_read on audit_logs;
create policy audit_logs_read on audit_logs for select using (app_role() in ('analyst','admin'));
