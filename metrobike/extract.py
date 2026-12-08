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
