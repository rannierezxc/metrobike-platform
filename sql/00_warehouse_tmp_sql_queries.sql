--1. Semi-additive trap: Summing bikes across simulated hourly snapshots inflates fleet 3x!
with three_hourly_snapshots as (
    select station_id, snapshot_at_utc + (h || ' hours')::INTERVAL as snap_ts, num_bikes_available
    from raw.station_status
    cross join generate_series(0,2) as h
    where snapshot_at_utc = (select max(snapshot_at_utc) from raw.station_status)

)
select 
    sum(num_bikes_available) as junior_Inflated_3x_fleet_bikes,
    round(sum(num_bikes_available)::numeric / count(distinct snap_ts), 0) as true_avg_fleet_bikes
from three_hourly_snapshots;

--2. non-additive simpson's paradox: avg(pct_full) vs weighted sum(bikes) / sum(capacity)
with station_ratios as (
    select
        s.station_id,
        ss.num_bikes_available,
        s.capacity,
        round((ss.num_bikes_available::numeric / nullif(s.capacity,0)) * 100,2) as pct_full
    from raw.station_status as ss
    join raw.stations as s on ss.station_id = s.station_id
    where ss.snapshot_at_utc = (select max(snapshot_at_utc) from raw.station_status)
        and s.capacity > 0
)

select
    round(avg(pct_full),2) as junior_unweighted_avg_pct,
    round((sum(num_bikes_available)::numeric / nullif(sum(capacity),0)) * 100,2) as senior_true_weighted_pct
from station_ratios;

--3. fact-to-fact cartesian fan-out: joining 2 unaggregated fact sets on station_id multiples 3x3 = 9x!
with fact_am as (
    select ss.station_id, ss.num_bikes_available
    from raw.station_status as ss
    cross join generate_series(1,3) as wave
    where ss.snapshot_at_utc = (select max(snapshot_at_utc) from raw.station_status)
),

fact_pm as (
    select ss.station_id, ss.num_ebikes_available
    from raw.station_status as ss
    cross join generate_series(1,3) as wave
    where ss.snapshot_at_utc = (select max(snapshot_at_utc) from raw.station_status)

)

select 
    (select sum(num_bikes_available) from fact_am) as true_am_bikes,
    sum(a.num_bikes_available) as junior_fanout_inflated_am_bikes
from fact_am as a
join fact_pm as p on a.station_id = p.station_id;