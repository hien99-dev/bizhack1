-- Procrastinate objects live in public. Keep them worker-only on any Postgres: RLS on with no
-- console policies, and EXECUTE on the procrastinate_* functions revoked from PUBLIC. Workers connect
-- as the owner (bypasses RLS).
-- On Supabase, anon/authenticated also lose table, sequence and function access (PostgREST would
-- expose them otherwise). Re-run this block after procrastinate upgrades.

do $$
declare
  r record;
  supabase boolean := (
    select count(*) = 3 from pg_roles where rolname in ('anon', 'authenticated', 'service_role'));
begin
  for r in
    select c.oid::regclass as rel, c.relkind
    from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname like 'procrastinate\_%' and c.relkind in ('r', 'p', 'S')
  loop
    if r.relkind in ('r', 'p') then
      execute format('alter table %s enable row level security', r.rel);
      if supabase then
        execute format('revoke all on table %s from anon, authenticated', r.rel);
        execute format('grant all on table %s to service_role', r.rel);
      end if;
    elsif supabase then
      execute format('revoke all on sequence %s from anon, authenticated', r.rel);
      execute format('grant all on sequence %s to service_role', r.rel);
    end if;
  end loop;

  for r in
    select p.oid::regprocedure as fn
    from pg_proc p
    join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'public' and p.proname like 'procrastinate\_%'
  loop
    execute format('revoke execute on function %s from public', r.fn);
    if supabase then
      execute format('revoke execute on function %s from anon, authenticated', r.fn);
      execute format('grant execute on function %s to service_role', r.fn);
    end if;
  end loop;
end;
$$;
