"""Idempotent PostgreSQL loader with full-column IS DISTINCT FROM change-guarded upserts."""

import json
import os

import psycopg
from dotenv import load_dotenv

from metrobike.extract import run_extraction
from metrobike.logging_config import setup_logging


def get_dsn() -> str:
    load_dotenv()
    return f"host={os.environ['POSTGRES_HOST']} port={os.environ['POSTGRES_PORT']} dbname={os.environ['POSTGRES_DB']} user={os.environ['POSTGRES_USER']} password={os.environ['POSTGRES_PASSWORD']}"


def load_all() -> None:
    log = setup_logging()
    data = run_extraction()

    with psycopg.connect(get_dsn()) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO raw.regions (region_id, name, is_test_zone, created_at, updated_at)
                VALUES (%(region_id)s, %(name)s, %(is_test_zone)s, NOW(), NOW())
                ON CONFLICT (region_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    is_test_zone = EXCLUDED.is_test_zone,
                    updated_at = NOW()
                WHERE (raw.regions.name, raw.regions.is_test_zone)
                   IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.is_test_zone);
                """,
                data["regions"],
            )

            station_rows = [
                {
                    **s,
                    "rental_uris_json": json.dumps(s["rental_uris_json"])
                    if s["rental_uris_json"] is not None
                    else None,
                }
                for s in data["station_info"]
            ]
            cur.executemany(
                """
                INSERT INTO raw.stations (
                    station_id, name, short_name, region_id, lat, lon,
                    capacity, station_type, has_kiosk, rental_uris_json,
                    created_at, updated_at
                )
                VALUES (
                    %(station_id)s, %(name)s, %(short_name)s, %(region_id)s, %(lat)s, %(lon)s,
                    %(capacity)s, %(station_type)s, %(has_kiosk)s, %(rental_uris_json)s::jsonb,
                    NOW(), NOW()
                )
                ON CONFLICT (station_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    short_name = EXCLUDED.short_name,
                    region_id = EXCLUDED.region_id,
                    lat = EXCLUDED.lat,
                    lon = EXCLUDED.lon,
                    capacity = EXCLUDED.capacity,
                    station_type = EXCLUDED.station_type,
                    has_kiosk = EXCLUDED.has_kiosk,
                    rental_uris_json = EXCLUDED.rental_uris_json,
                    updated_at = NOW()
                WHERE (
                    raw.stations.name, raw.stations.short_name, raw.stations.region_id,
                    raw.stations.lat, raw.stations.lon, raw.stations.capacity,
                    raw.stations.station_type, raw.stations.has_kiosk, raw.stations.rental_uris_json
                ) IS DISTINCT FROM (
                    EXCLUDED.name, EXCLUDED.short_name, EXCLUDED.region_id,
                    EXCLUDED.lat, EXCLUDED.lon, EXCLUDED.capacity,
                    EXCLUDED.station_type, EXCLUDED.has_kiosk, EXCLUDED.rental_uris_json
                );
                """,
                station_rows,
            )

            cur.executemany(
                """
                INSERT INTO raw.station_status (
                    station_id, snapshot_at_utc, last_reported_at_utc,
                    num_bikes_available, num_ebikes_available, num_bikes_disabled,
                    num_docks_available, num_docks_disabled,
                    is_installed, is_renting, is_returning, ingested_at
                )
                VALUES (
                    %(station_id)s, %(snapshot_at_utc)s, %(last_reported_at_utc)s,
                    %(num_bikes_available)s, %(num_ebikes_available)s, %(num_bikes_disabled)s,
                    %(num_docks_available)s, %(num_docks_disabled)s,
                    %(is_installed)s, %(is_renting)s, %(is_returning)s, NOW()
                )
                ON CONFLICT (station_id, snapshot_at_utc) DO UPDATE SET
                    last_reported_at_utc = EXCLUDED.last_reported_at_utc,
                    num_bikes_available = EXCLUDED.num_bikes_available,
                    num_ebikes_available = EXCLUDED.num_ebikes_available,
                    num_bikes_disabled = EXCLUDED.num_bikes_disabled,
                    num_docks_available = EXCLUDED.num_docks_available,
                    num_docks_disabled = EXCLUDED.num_docks_disabled,
                    is_installed = EXCLUDED.is_installed,
                    is_renting = EXCLUDED.is_renting,
                    is_returning = EXCLUDED.is_returning
                WHERE (
                    raw.station_status.last_reported_at_utc, raw.station_status.num_bikes_available,
                    raw.station_status.num_ebikes_available, raw.station_status.num_bikes_disabled,
                    raw.station_status.num_docks_available, raw.station_status.num_docks_disabled,
                    raw.station_status.is_installed, raw.station_status.is_renting,
                    raw.station_status.is_returning
                ) IS DISTINCT FROM (
                    EXCLUDED.last_reported_at_utc, EXCLUDED.num_bikes_available,
                    EXCLUDED.num_ebikes_available, EXCLUDED.num_bikes_disabled,
                    EXCLUDED.num_docks_available, EXCLUDED.num_docks_disabled,
                    EXCLUDED.is_installed, EXCLUDED.is_renting, EXCLUDED.is_returning
                );
                """,
                data["station_status"],
            )
        conn.commit()

    log.info(
        "Upserted into Postgres | regions=%d | stations=%d | status=%d",
        len(data["regions"]),
        len(data["station_info"]),
        len(data["station_status"]),
    )


if __name__ == "__main__":
    load_all()
