"""parametrized unit tests verifying pydantic contracts catch broken GBFS rows."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from metrobike.models import RegionRecord, StationStatusRecord, StationInfoRecord


@pytest.mark.parametrize(
    ("name", "expected_flag"),
    [
        ("testzone", True),
        ("IC HQ", True),
        ("NYC District", False),
    ],
)
def test_region_flags_test_zones(name: str, expected_flag: bool) -> None:
    reg = RegionRecord(region_id="190", name=name)
    assert reg.is_test_zone is expected_flag


def test_status_rejects_1970_broken_clock() -> None:
    with pytest.raises(ValidationError, match="Broken sensor clock"):
        StationStatusRecord(
            station_id="abc-123",
            num_bikes_available=5,
            num_ebikes_available=2,
            num_docks_available=10,
            is_installed=True,
            is_renting=True,
            is_returning=True,
            last_reported_unix=86400,
            snapshot_at_utc=datetime.now(tz=UTC),
        )


def test_status_rejects_ebikes_greater_than_total_bikes() -> None:
    with pytest.raises(ValidationError, match="ebikes"):
        StationStatusRecord(
            station_id="abc-123",
            num_bikes_available=2,
            num_ebikes_available=5,
            num_docks_available=10,
            is_installed=True,
            is_renting=True,
            is_returning=True,
            last_reported_unix=1_796_000_000,
            snapshot_at_utc=datetime.now(tz=UTC),
        )


def test_station_info_defaults_updated_at() -> None:
    info = StationInfoRecord(
        station_id="abc-123",
        name="Broadway & W 41 St",
        lat=40.755,
        lon=-73.987,
        capacity=55,
    )
    assert info.updated_at.tzinfo == UTC
