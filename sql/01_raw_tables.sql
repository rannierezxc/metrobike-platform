CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.regions (
    region_id TEXT PRIMARY KEY,
    name text not null,
    is_test_zone boolean not null default false,
    updated_at timestamptz not null default now()

);

create table if not exists raw.stations(
    station_id text primary key,
    name text not null,
    short_name text,
    region_id text,
    lat double precision not null,
    lon double precision not null,
    capacity integer not null,
    station_type text not null,
    has_kiosk boolean not null,
    rental_uris_json jsonb,
    updated_at timestamptz not null default now()
);

create table if not exists raw.station_status (
    station_id text not null,
    snapshot_at_utc timestamptz not null,
    last_reported_at_utc timestamptz not null,
    num_bikes_available integer not null,
    num_ebikes_available integer not null,
    num_bikes_disabled integer not null,
    num_docks_available integer not null,
    num_docks_disabled integer not null,
    is_installed boolean not null,
    is_renting boolean not null,
    is_returning boolean not null,
    primary key (station_id, snapshot_at_utc)

);

