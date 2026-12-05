CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.regions (
    region_id     TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    is_test_zone  BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS raw.stations (
    station_id        TEXT PRIMARY KEY,
    name              TEXT NOT NULL,
    short_name        TEXT,
    region_id         TEXT,
    lat               DOUBLE PRECISION NOT NULL,
    lon               DOUBLE PRECISION NOT NULL,
    capacity          INTEGER NOT NULL,
    station_type      TEXT NOT NULL,
    has_kiosk         BOOLEAN NOT NULL,
    rental_uris_json  JSONB,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS raw.station_status (
    station_id            TEXT NOT NULL,
    snapshot_at_utc       TIMESTAMPTZ NOT NULL,
    last_reported_at_utc  TIMESTAMPTZ NOT NULL,
    num_bikes_available   INTEGER NOT NULL,
    num_ebikes_available  INTEGER NOT NULL,
    num_bikes_disabled    INTEGER NOT NULL,
    num_docks_available   INTEGER NOT NULL,
    num_docks_disabled    INTEGER NOT NULL,
    is_installed          BOOLEAN NOT NULL,
    is_renting            BOOLEAN NOT NULL,
    is_returning          BOOLEAN NOT NULL,
    ingested_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (station_id, snapshot_at_utc)
);