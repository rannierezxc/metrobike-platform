create schema if not exists warehouse;

create table if not exists warehouse.dim_region (
    region_sk integer generated always as identity primary key,
    region_id text unique not null,
    region_name text not null,
    is_test_zone boolean not null default false
);

create table if not exists warehouse.dim_date(
    date_sk integer primary key,
    full_date date unique not null,
    day_name text not null,
    day_of_week integer not null,
    is_weekend boolean not null
);

create table if not exists warehouse.dim_station (
    station_sk integer generated always as identity primary key,
    station_id text not null,
    region_sk integer not null references warehouse.dim_region(region_sk),
    station_name text not null,
    lat double precision not null,
    lon double precision not null,
    capacity integer not null,
    row_hash text not null,
    valid_from timestamptz not null,
    valid_to timestamptz not null default '9999-12-31 23:59:59+00',
    is_current boolean not null default TRUE
);

--senior guardrail: enforce at the DB engine level that only 1 active row exists per station!
create unique index if not exists uq_dim_station_active
    on warehouse.dim_station(station_id) where is_current = TRUE;

create table if not exists warehouse.fct_station_status_snapshots (
    snapshot_sk bigint generated always as identity primary key,
    station_sk integer not null references warehouse.dim_station(station_sk),
    date_sk integer not null references warehouse.dim_date(date_sk),
    snapshot_at_utc timestamptz not null,
    num_bikes_available integer not null,
    num_ebikes_available integer not null,
    num_docks_available integer not null,
    capacity integer not null,
    pct_full numeric(7,2) not null,
    unique (station_sk, snapshot_at_utc)
);

--1. seed 'UNKNOWN' member + real regions (with IS DISTINCT FROM change guard)
insert into warehouse.dim_region (region_id, region_name, is_test_zone)
values ('UNKNOWN', 'Unassigned', FALSE)
on conflict (region_id) do nothing;

insert into warehouse.dim_region (region_id, region_name, is_test_zone)
select region_id, name, is_test_zone from raw.regions
on conflict (region_id) do update set 
    region_name = excluded.region_name,
    is_test_zone = excluded.is_test_zone
where (warehouse.dim_region.region_name, warehouse.dim_region.is_test_zone)
    is DISTINCT from (excluded.region_name, excluded.is_test_zone);

-- 2. Generate conformed date dimension dynamically (1 year back -> 2 years ahead)
insert into warehouse.dim_date (date_sk, full_date, day_name, day_of_week, is_weekend)
select 
    to_char(d, 'YYYYMMDD')::integer,
    d::date,
    trim(to_char(d, 'Day')),
    extract(isodow from d)::integer,
    extract(isodow from d) in (6,7)
from generate_series(
    (current_date - interval '1 year')::date,
    (current_date + interval '2 years')::date,
    '1 day'::interval
) as d
on conflict (date_sk) do nothing;

--3. Seed 'UNKNOWN' station member (hashes resolved region_sk uniformly with step 4 & task2.4)
with unknown_region as (
    select region_sk from warehouse.dim_region where region_id = 'UNKNOWN'

)
insert into warehouse.dim_station (
    station_id, region_sk, station_name, lat, lon, capacity, row_hash, valid_from, is_current
)
select
    'UNKNOWN',
    ur.region_sk,
    'Unknown Station',
    0.0,
    0.0,
    0,
    MD5(concat_ws('||', 'Unknown Station', ur.region_sk::text, '0')),
    '1970-01-01 00:00:00+00',
    TRUE
FROM unknown_region as ur
where not exists (select 1 from warehouse.dim_station ds where ds.station_id = 'UNKNOWN' and ds.is_current = TRUE);

--4. Load initial active scd2 station records (resolve region_sk FIRST so row_hash matches task2.4!)
with unknown_region as (
    select region_sk from warehouse.dim_region where region_id = 'UNKNOWN'
),
resolved_stations as (
    select
        s.station_id,
        coalesce(dr.region_sk, ur.region_sk) as resolved_region_sk,
        s.name,
        s.lat,
        s.lon,
        s.capacity
    from raw.stations s
    cross join unknown_region ur
    left join warehouse.dim_region dr on s.region_id = dr.region_id
)
insert into warehouse.dim_station(
    station_id, region_sk, station_name, lat, lon, capacity, row_hash, valid_from, is_current
)
select
    rs.station_id,
    rs.resolved_region_sk,
    rs.name,
    rs.lat,
    rs.lon,
    rs.capacity,
    md5(concat_ws('||', coalesce(rs.name, '<NULL>'),
    coalesce(rs.resolved_region_sk::text, '-1'), 
    coalesce(rs.capacity:: text, '<NULL>'))),
    '1970-01-01 00:00:00+00',
    TRUE
from resolved_stations rs
where not exists ( 
    select 1 from warehouse.dim_station ds where ds.station_id = rs.station_id
);

--5. Idempotent periodic snapshot fact load via AS OF range join (safe to re-run after scd2 splits)
insert into warehouse.fct_station_status_snapshots (
    station_sk, date_sk, snapshot_at_utc, num_bikes_available, num_ebikes_available,
    num_docks_available, capacity, pct_full
)
select 
    coalesce(ds.station_sk, (select station_sk from warehouse.dim_station where station_id = 'UNKNOWN' and is_current = TRUE)),
    to_char(ss.snapshot_at_utc at time zone 'UTC', 'YYYYMMDD')::integer,
    ss.snapshot_at_utc,
    ss.num_bikes_available,
    ss.num_ebikes_available,
    ss.num_docks_available,
    coalesce(ds.capacity, 0),
    case
        when coalesce(ds.capacity, 0) > 0 then round((ss.num_bikes_available::numeric / ds.capacity) * 100,2)
        else 0.00
    end as pct_full
from raw.station_status ss
left join warehouse.dim_station ds 
    on ss.station_id = ds.station_id
    and ss.snapshot_at_utc >= ds.valid_from
    and ss.snapshot_at_utc < ds.valid_from
on conflict (station_sk, snapshot_at_utc) do nothing;