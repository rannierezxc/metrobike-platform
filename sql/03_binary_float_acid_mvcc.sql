--1. Prove the IEEE 754 float rounding bug vs exact numeric math
select 
    (0.1::float + 0.2::float) as buggy_float_sum,
    (0.1::numeric(10,2) + 0.2::numeric(10,2)) as exact_numeric_sum;

--2. Inspect default postgres transaction isolation level
show transaction_isolation;

--3. Prove ACID atomicity using begin -> delete -> rollback
begin;
delete from raw.regions;
select count(*) as count_inside_uncommitted_tx from raw.regions;
rollback;

select count(*) as count_safely_restored from raw.regions;

--4. Inspect MVCC dead tuples & run VACUUM ANALYZE
VACUUM ANALYZE raw.regions;
select relname, n_live_tup, n_dead_tup
from pg_stat_user_tables
where schemaname = 'raw'
order by relname;