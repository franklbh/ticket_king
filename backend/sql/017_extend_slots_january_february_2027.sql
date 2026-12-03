-- Extend the six existing experiences using the current weekly slot settings.
-- Copy the complete final December week by weekday, preserving prices, times,
-- durations, capacities and timezone. Existing slots are never overwritten.
-- Safe to re-run; any conflicting existing configuration aborts the transaction.
do $$
declare
  inserted_count integer;
begin
  perform pg_advisory_xact_lock(hashtext('ticket_king_extend_slots_2027_01_02'));

  create temporary table extension_template on commit drop as
  select e.slug, s.*
  from public.slots s
  join public.events e on e.id = s.event_id
  where e.slug in ('dino-vr', 'panda-vr', 'terracotta-warriors', 'game-a', 'game-b', 'game-c')
    and e.status = 'active'
    and s.status = 'active'
    and s.business_date between date '2026-12-21' and date '2026-12-27';

  if (select count(distinct (event_id, business_date)) from extension_template) <> 42 then
    raise exception 'Expected a complete seven-day template for all six experiences';
  end if;
  if exists (
    select 1 from extension_template
    group by event_id, business_date, start_time having count(*) > 1
  ) then
    raise exception 'Duplicate template slot starts';
  end if;

  create temporary table extension_desired on commit drop as
  select t.event_id,
    concat(t.slug, '-', to_char(d.day, 'YYYY-MM-DD'), '-', to_char(t.start_time, 'HH24MI')) as slot_code,
    d.day::date as business_date,
    t.start_time, t.end_time, t.slot_time_label, t.timezone, t.capacity,
    t.status, t.base_price
  from extension_template t
  cross join generate_series(date '2027-01-01', date '2027-02-28', interval '1 day') d(day)
  where extract(isodow from d.day) = extract(isodow from t.business_date);

  insert into public.slots (
    id, event_id, slot_code, business_date, start_time, end_time,
    slot_time_label, timezone, capacity, status, base_price, created_at, updated_at
  )
  select gen_random_uuid(), d.event_id, d.slot_code, d.business_date,
    d.start_time, d.end_time, d.slot_time_label, d.timezone, d.capacity,
    d.status, d.base_price, now(), now()
  from extension_desired d
  where not exists (
    select 1 from public.slots s
    where s.event_id = d.event_id and s.business_date = d.business_date
      and s.start_time = d.start_time
  );
  get diagnostics inserted_count = row_count;

  if exists (
    select 1 from extension_desired d
    left join public.slots s on s.event_id = d.event_id
      and s.business_date = d.business_date and s.start_time = d.start_time
    where s.id is null or
      row(s.end_time, s.slot_time_label, s.timezone, s.capacity, s.status, s.base_price)
      is distinct from
      row(d.end_time, d.slot_time_label, d.timezone, d.capacity, d.status, d.base_price)
  ) then
    raise exception 'Target slots do not match the existing weekly settings';
  end if;

  if (select count(distinct (event_id, business_date)) from extension_desired) <> 354 then
    raise exception 'Expected all six experiences on all 59 dates';
  end if;
  raise notice 'Inserted % slots for January-February 2027.', inserted_count;
end $$;
