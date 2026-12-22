-- JUNIOR:
-- 1. Alias in WHERE crash: WHERE runs BEFORE SELECT creates 'cap'!
SELECT station_id, capacity AS cap
FROM raw.stations
WHERE cap >= 40;

-- 2. Silent LEFT JOIN -> INNER JOIN bug: drops stations where region_id IS NULL!
SELECT
    (SELECT COUNT(*) FROM raw.stations) AS actual_total_stations,
    COUNT(*) AS junior_left_join_count
FROM raw.stations s
LEFT JOIN raw.regions r ON s.region_id = r.region_id
WHERE r.is_test_zone = FALSE;

-- 3. Unprotected division by zero on capacity = 0 stations discovered in Task 1.3!
SELECT s.station_id, COALESCE(ss.num_bikes_available, 0)::NUMERIC / s.capacity AS pct_full
FROM raw.stations s
LEFT JOIN raw.station_status ss ON s.station_id = ss.station_id;


-- TIP

-- Junior Flaw → Senior Fix Checklist:

-- WHERE cap >= 40 crash → Filter raw columns in WHERE (or wrap in a CTE/subquery) and put bucket filters in HAVING
-- Silent LEFT JOIN row loss → Wrap nullable joined flags with COALESCE(r.is_test_zone, FALSE) = FALSE
-- capacity = 0 divide-by-zero → Always divide via NULLIF(s.capacity, 0) when computing occupancy ratios
-- (No cleanup needed—the Junior queries above were strictly read-only.)

-- SENIOR:
-- 1. Filtering and String functions: broadway stations with capacity >= 40
select station_id, name, capacity
from raw.stations
where upper(name) like '%BROADWAY%'
    and capacity >=40
order by capacity desc
limit 10;

--select * from raw.stations limit 10;

--select * from raw.regions limit 10;

-- 2. inner join vs left join check: catch stations missing a region_id
select 
    count(*) as total_stations,
    count(r.region_id) as matched_regions,
    count(*) - count(r.region_id) as missing_region_count
from raw.stations as s
left join raw.regions as r on s.region_id = r.region_id;

-- 3. group by + having + case when + coalesce (protects left join from dropping null regions)
select
    coalesce(r.name, 'Unassigned') as district,
    count(distinct s.station_id) as active_stations,
    sum(ss.num_bikes_available) as total_bikes,
    sum(ss.num_ebikes_available) as total_ebikes,
    sum(case when ss.num_bikes_available = 0 then 1 else 0 end) as empty_stations
from raw.station_status as ss
inner join raw.stations as s on ss.station_id = s.station_id
left join raw.regions as r on s.region_id = r.region_id
where coalesce(r.is_test_zone, FALSE) = FALSE
    and ss.is_renting = TRUE
    and ss.snapshot_at_utc = (
        select max(ss_q3.snapshot_at_utc)
        from raw.station_status as ss_q3
    )
group by coalesce(r.name, 'Unassigned')
having count(distinct s.station_id) >=5
order by total_bikes desc;

-- 4. Subquery + date functions: stations beating citywide average in latest snapshot
select 
    s.name,
    ss.num_bikes_available,
    date_trunc('hour', ss.snapshot_at_utc) as snapshot_hour
from raw.station_status as ss
inner join raw.stations as s on ss.station_id = s.station_id
where ss.snapshot_at_utc = (SELECT max(ss_cur.snapshot_at_utc) from raw.station_status as ss_cur)
    and ss.num_bikes_available > (select avg(ss_avg.num_bikes_available) from raw.station_status as ss_avg
        where ss_avg.snapshot_at_utc = (select max(ss_avg_cur.snapshot_at_utc) from raw.station_status as ss_avg_cur))
order by ss.num_bikes_available desc
limit 10;