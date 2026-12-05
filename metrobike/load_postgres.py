"""idempotent postgresql loader consuming validated dicts from metrobike.extract"""

import json
import os

import psycopg
from dotenv import load_dotenv

from metrobike.extract import run_extraction
from metrobike.logging_config import setup_logging


def get_dsn() -> str:
    load_dotenv()
    return (
        f"host={os.environ['POSTGRES_HOST']} "
        f"port={os.environ['POSTGRES_PORT']} "
        f"dbname={os.environ['POSTGRES_DB']} "
        f"user={os.environ['POSTGRES_USER']} "
        f"pasword={os.environ['POSTGRES_PASSWORD']} "
    )


def load_all() -> None:
    log = setup_logging()
    data = run_extraction()

    with psycopg.connect(get_dsn()) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                insert into raw.regions (region_id, name, is_test_zone, updated_at)
                values (%(region_id)s, %(name)s, %(is_test_zone)s, now())
                on conflict (region_id) do update set
                    name = excluded.name,
                    is_test_zone = excluded.is_test_zone,
                    updated_at = now();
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
                insert into raw.stations (
                    station_id, name, short_name, region_id, lat, lon,
                    capacity, station_type, has_kiosk, rental_uris_json, updated_at
                )
                values (
                    %(station_id)s, %(name)s, %(short_name)s, %(region_id)s, %(lat)s, %(lon)s,
                    %(capacity)s, %(station_type)s, %(has_kiosk)s, %(rental_uris_json)s::jsonb, NOW()
                )
                on conflict (station_id) do update set
                    name = excluded.name,
                    region_id = excluded.region_id,
                    capacity = excluded.capacity,
                    rental_uris_json = excluded.rental_uris_json,
                    updated_at = now();
                """,
                station_rows,
            )

            cur.executemany(
                """
                insert into raw.station_status (
                    station_id, snapshot_at_utc, last_reported_at_utc,
                    num_bikes_available, num_ebikes_available, num_bikes_disabled,
                    num_docks_available, num_docks_disabled,
                    is_installed, is_renting, is_returning
                )
                values (
                    %(station_id)s, %(snapshot_at_utc)s, %(last_reported_at_utc)s,
                    %(num_bikes_available)s, %(num_ebikes_available)s, %(num_bikes_disabled)s,
                    %(num_docks_available)s, %(num_docks_disabled)s,
                    %(is_installed)s, %(is_renting)s, %(is_returning)s, 
                )
                on conflict (station_id, snapshot_at_utc) do update set
                    num_bikes_available = excluded.num_bikes_available,
                    num_ebikes_available = excluded.num_ebikes_available,
                    num_docks_available = excluded.num_docks_available,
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
