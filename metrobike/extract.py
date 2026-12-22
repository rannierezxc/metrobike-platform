# JUNIOR ENGINEER VERSION:

# import csv
# from datetime import UTC, datetime

# import requests

# # 1. hardcoded urls, no session pooling, no timeout, no retries
# resp = requests.get("https://gbfs.citibikenyc.com/gbfs/en/station_status.json")
# stations = resp.json()["data"]["stations"]
# print(f"Downloaded {len(stations)} status rows")

# # 2. non-atomic direct write: a mid-run crash leaves a half-written corrupted csv
# out_csv = "/tmp/metrobike_junior_lab/junior_status.csv"
# bad_clock_count = 0
# with open(out_csv, "w", newline="", encoding="utf-8") as f:
#     writer = csv.writer(f)
#     writer.writerow(["station_id", "num_bikes_available", "last_reported_utc"])
#     for s in stations:
#         try:
#             ts = int(s["last_reported"])
#             dt = datetime.fromtimestamp(ts, tz=UTC).isoformat()
#             if ts < 1_577_836_800:
#                 bad_clock_count += 1
#             writer.writerow([s["station_id"], s["num_bikes_available"], dt])
#         except Exception:
#             pass  # swallows schema errors silently!
# print(f"Wrote {out_csv} (silently poisoned with {bad_clock_count} rows from 1970-01-02!)")

# Problems:
# 1. Security & Compliance: Missing User-Agent and unbounded print() output instead of rotating logs
# Issue: API gateways rate-limit or block unnamed scrapers; unrotated logs fill container disks (ENOSPC outage)

# 2. Reliability & Correctness: try/except: pass, no Pydantic clock validation, non-atomic open(..., "w"), and no retries
# Issue: Broken 1970-01-02 sensors poison dashboards; mid-write crashes corrupt downstream files; a 1-second Wi-Fi blip kills the 3 AM run

# 3. Efficiency & Performance: Opening new TCP/TLS handshakes per request (no Session()) and saving uncompressed CSV only
# Issue: Wastes connection latency and stores data 3x–5x larger than Snappy Parquet, slowing DuckDB/BigQuery scans

# 4. Scale & High-Volume Ops: No jittered backoff and no DLQ failure-rate circuit breaker (max_dlq_ratio)
# Issue: Synchronized retries trigger a Thundering Herd outage; an upstream schema change silently outputs 0 valid rows

# 5. Maintainability & Team Velocity: Monolithic script with hardcoded constants and no metrobike.* package split
# Issue: Cannot be imported by Task 1.6 (load_postgres.py), Phase 5 (producer.py), or tested offline with pytest

# Junior Flaw → Senior Fix Checklist:

# Hardcoded URLs → Freeze endpoints, timeouts & max_dlq_ratio = 0.20 in metrobike/config.py (@dataclass(frozen=True))
# Vanishing print() → Use RotatingFileHandler (2 MB × 3 backups) in metrobike/logging_config.py
# Bare requests.get() → Use requests.Session() + tenacity wait_exponential_jitter in metrobike/client.py
# try/except: pass & 1970-01-02 poison → Enforce Pydantic v2 contracts in metrobike/models.py + JSONL DLQ + circuit breaker
# Non-atomic CSV overwrite → Write .tmp then atomically .replace(), plus Snappy Parquet in metrobike/storage.py
# Monolithic script → Overwrite metrobike/extract.py in Step F and execute via python -m metrobike.extract
# Cleanup from Junior lab: rm -f /tmp/metrobike_junior_lab/junior_status.csv


# Senior Engineer version:
"""Orchestrate live MetroBike GBFS extraction, Pydantic validation, DLQ circuit breaker & Parquet export."""

import argparse
from datetime import UTC, datetime

from pydantic import ValidationError

from metrobike.client import GBFSClient
from metrobike.config import SETTINGS
from metrobike.logging_config import setup_logging
from metrobike.models import RegionRecord, StationInfoRecord, StationStatusRecord
from metrobike.storage import save_clean_csv_and_parquet, save_dlq_jsonl, save_raw_json


def run_extraction(write_files: bool = True) -> dict[str, list[dict]]:
    log = setup_logging()

    log.info("Fetching live Citi Bike GBFS endpoints...")
    with GBFSClient() as client:
        regions_payload = client.get_json(SETTINGS.regions_url)
        info_payload = client.get_json(SETTINGS.station_info_url)
        status_payload = client.get_json(SETTINGS.station_status_url)

    if write_files:
        save_raw_json(regions_payload, "regions")
        save_raw_json(info_payload, "station_info")
        save_raw_json(status_payload, "station_status")
    info_updated_dt = datetime.fromtimestamp(info_payload["last_updated"], tz=UTC)
    snapshot_dt = datetime.fromtimestamp(status_payload["last_updated"], tz=UTC)

    clean_regions = [RegionRecord(**raw).model_dump() for raw in regions_payload["data"]["regions"]]

    clean_info: list[dict] = []
    for raw in info_payload["data"]["stations"]:
        info_rec = StationInfoRecord(
            station_id=raw["station_id"],
            name=raw["name"],
            short_name=raw.get("short_name"),
            region_id=raw.get("region_id"),
            lat=raw["lat"],
            lon=raw["lon"],
            capacity=raw["capacity"],
            station_type=raw.get("station_type", "classic"),
            has_kiosk=bool(raw.get("has_kiosk", True)),
            rental_uris_json=raw.get("rental_uris"),
            updated_at=info_updated_dt,
        )
        clean_info.append(info_rec.model_dump())

    clean_status: list[dict] = []
    dlq_status: list[dict] = []
    for raw in status_payload["data"]["stations"]:
        try:
            status_rec = StationStatusRecord(
                station_id=raw["station_id"],
                num_bikes_available=raw["num_bikes_available"],
                num_ebikes_available=raw.get("num_ebikes_available", 0),
                num_bikes_disabled=raw.get("num_bikes_disabled", 0),
                num_docks_available=raw["num_docks_available"],
                num_docks_disabled=raw.get("num_docks_disabled", 0),
                is_installed=bool(raw["is_installed"]),
                is_renting=bool(raw["is_renting"]),
                is_returning=bool(raw["is_returning"]),
                last_reported_unix=raw["last_reported"],
                snapshot_at_utc=snapshot_dt,
            )
            clean_status.append(
                {
                    "station_id": status_rec.station_id,
                    "snapshot_at_utc": status_rec.snapshot_at_utc,
                    "last_reported_at_utc": status_rec.last_reported_at_utc,
                    "num_bikes_available": status_rec.num_bikes_available,
                    "num_ebikes_available": status_rec.num_ebikes_available,
                    "num_bikes_disabled": status_rec.num_bikes_disabled,
                    "num_docks_available": status_rec.num_docks_available,
                    "num_docks_disabled": status_rec.num_docks_disabled,
                    "is_installed": status_rec.is_installed,
                    "is_renting": status_rec.is_renting,
                    "is_returning": status_rec.is_returning,
                }
            )
        except (ValidationError, KeyError) as exc:
            dlq_status.append({"error": str(exc), "raw": raw})

    dlq_path = save_dlq_jsonl(dlq_status, "station_status") if write_files else None

    total_status = len(clean_status) + len(dlq_status)
    dlq_ratio = (len(dlq_status) / total_status) if total_status > 0 else 1.0
    if dlq_ratio > SETTINGS.max_dlq_ratio or len(clean_status) == 0:
        raise RuntimeError(f"DLQ circuit breaker tripped: {len(dlq_status)}/{total_status} ({dlq_ratio:.1%}) rows failed validation (threshold={SETTINGS.max_dlq_ratio:.0%})! Inspect {dlq_path}")

    if write_files:
        save_clean_csv_and_parquet(clean_regions, "regions")
        save_clean_csv_and_parquet(clean_info, "station_info")
        csv_path, pq_path = save_clean_csv_and_parquet(clean_status, "station_status")
        log.info(
            "Saved CSV (%s bytes) vs Snappy Parquet (%s bytes) | DLQ=%s",
            f"{csv_path.stat().st_size:,}",
            f"{pq_path.stat().st_size:,}",
            dlq_path,
        )

    log.info(
        "Extraction complete | regions=%d | info=%d | valid_status=%d | dlq_status=%d",
        len(clean_regions),
        len(clean_info),
        len(clean_status),
        len(dlq_status),
    )
    return {
        "regions": clean_regions,
        "station_info": clean_info,
        "station_status": clean_status,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and validate Citi Bike GBFS feeds.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and validate without writing files.",
    )
    args = parser.parse_args()
    run_extraction(write_files=not args.dry_run)


if __name__ == "__main__":
    main()
