-- 1. Filtering and String functions: broadway stations with capacity >= 40
select station_id, name, capacity
from raw.stations
where upper(name) like '%BROADWAY%'
    and capacity >=0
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
group by coalesce(r.name, 'Unassigned')
having count(distinct s.station_id) >=5
order by total_bikes desc;

-- 4. Subquery + date functions: stations beating citywide average in latest snapshot
select 
    s.name,
    ss.num_bikes_available,
    date_trunc('hour', ss.snapshot_at_utc) as snapshot_hour
from raw.station_status as ss
join raw.stations as s on ss.station_id = s.station_id
where ss.snapshot_at_utc = (SELECT max(snapshot_at_utc) from raw.station_status)
    and ss.num_bikes_available > (select avg(num_bikes_available) from raw.station_status
        where snapshot_at_utc = (select max(snapshot_at_utc) from raw.station_status))
order by ss.num_bikes_available desc
limit 10;