--1. Natural string PK on fact/dim breaks as soon as SCD2 or multiple snapshots arrive
create temp table junior_dim_natural (
    station_id text primary key,
    capacity int
);

insert into junior_dim_natural values ('st-42', 55);
-- fails with duplicate key violation as soon as 2nd history row is needed:
insert into junior_dim_natural values ('st-42', 75);

--2. missing partial unique index permits duplicate is_current = TRUE rows (2x fan-out)
create temp table junior_dim_no_partial_idx (
    station_sk int generated always as identity primary key,
    station_id text not null,
    capacity int not null,
    is_current boolean not null
);
insert into junior_dim_no_partial_idx (station_id, capacity, is_current)
values ('st-42', 55, true), ('st-42', 75, true);

select station_id, count(*) as duplicate_active_rows
from junior_dim_no_partial_idx
where is_current = true
group by station_id;

--3. inner join silently drops real stations whose region_id is null (or missing)
select
    (select count(*) from raw.stations) as total_raw_stations,
    (select count(*) from raw.stations as s join raw.regions as r on s.region_id = r.region_Id) as inner_join_survivors;

--4. hardcoded dim_date ending 2025-12-31 crashes 2026+ fact loads on fk violation
create temp table junior_dim_date (date_sk int primary key);
insert into junior_dim_date values (20251231);
create temp table junior_fct (date_sk int references junior_dim_date(date_sk), bikes int);
insert into junior_fct values (20261001, 12);


-- Junior Flaw → Senior Fix Checklist:

-- Natural string PK collision → Use GENERATED ALWAYS AS IDENTITY integer surrogate keys (station_sk, region_sk, snapshot_sk).
-- Duplicate is_current = TRUE Fan-Out → Enforce CREATE UNIQUE INDEX uq_dim_station_active ON warehouse.dim_station (station_id) WHERE is_current = TRUE;.
-- INNER JOIN dropping NULL regions / late dimensions → Seed 'UNKNOWN' members in dim_region and dim_station, and join via LEFT JOIN + COALESCE(...).
-- Hardcoded dim_date FK crash & NULL-broken row_hash → Generate rolling dim_date via GENERATE_SERIES(...) and hash with MD5(CONCAT_WS('||', COALESCE(...))).