-- --JUNIOR:

-- --1. IEEE 754 Float drift across 10,000 fractional fees vs exact numeric
-- select
--     sum(0.1::float) as junior_float_10k_sum,
--     sum(0.1::numeric(10,2)) as senior_numeric_10k_sum,
--     (sum(0.1::float) = 1000.0::float) as float_equals_1000
-- from generate_series(1,10000);

-- --2. Partial failure without a transaction (autocommit leaves half-finished corrupt state!)
-- create temp table junior_ledger (step text not null, delta numeric(10,2) not null);
-- insert into junior_ledger values ('debit_rider', -2.50);
-- -- simulate mid-flight crash on the second step (division by zero)
-- insert into junior_ledger values ('credit_partrner', 100/0);
-- select * from junior_ledger;

-- --3. MVCC dead-tuple bloat: 5000 updates without vacuum
-- create temp table junior_mvcc_bloat as 
-- select gs as id, 0 as updates from generate_series(1,5000) as gs;

-- select pg_size_pretty(pg_relation_size('junior_mvcc_bloat')) as size_before_updates;
-- update junior_mvcc_bloat set updates = updates + 1;
-- select pg_stat_force_next_flush();
-- select
--     relname,
--     n_live_tup,
--     n_dead_tup,
--     pg_size_pretty(pg_relation_size('junior_mvcc_bloat')) as bloated_size_after_5k_updates
-- from pg_stat_user_tables
-- where relname = 'junior_mvcc_bloat';

-- --4. Unnormalized 0NF comma-separated list ("key", "card") causing false substring matches
-- create temp table junior_0nf_stations (station_id text, rental_methods text);
-- insert into junior_0nf_stations values 
--     ('st-1', 'key,creditcard'),
--     ('st-2', 'giftcard_only');
-- select station_id, rental_methods
-- from junior_0nf_stations
-- where rental_methods like '%card%';


-- --5. Confirm safe rollback buble leaves raw.regions completely untouched
-- begin;
-- delete from raw.regions where region_id = (select region_id from raw.regions limit 1);
-- rollback;


-- TIP

-- Junior Flaw → Senior Fix Checklist:

-- FLOAT rounding drift → Use exact base-10 NUMERIC(10,2) for rates, money, and percentages.
-- Autocommit partial failure → Wrap multi-statement writes in BEGIN; ... COMMIT; (with ROLLBACK on error) and understand transaction_isolation.
-- MVCC n_dead_tup bloat → Monitor pg_stat_user_tables and run VACUUM ANALYZE (plus autovacuum tuning & PgBouncer pooling in production).
-- 0NF "KEY,CARD" / transitive duplicates → Normalize operational tables to 3NF (raw.regions separated from raw.stations).


--SENIOR:

-- 1. Prove the IEEE 754 FLOAT rounding bug vs exact NUMERIC math
SELECT
    (0.1::FLOAT + 0.2::FLOAT) AS buggy_float_sum,
    (0.1::NUMERIC(10,2) + 0.2::NUMERIC(10,2)) AS exact_numeric_sum;

-- 2. Inspect default Postgres transaction isolation level
SHOW transaction_isolation;

-- 3. Prove ACID Atomicity using BEGIN -> DELETE -> ROLLBACK
BEGIN;
DELETE FROM raw.regions;
SELECT COUNT(*) AS count_inside_uncommitted_tx FROM raw.regions;
ROLLBACK;

SELECT COUNT(*) AS count_safely_restored FROM raw.regions;

-- 4. Inspect MVCC dead tuples & run VACUUM ANALYZE
VACUUM ANALYZE raw.regions;
SELECT relname, n_live_tup, n_dead_tup
FROM pg_stat_user_tables
WHERE schemaname = 'raw'
ORDER BY relname;