"""Pydantic v2 data contracts enforcing schema and sanity rules on live GBFS JSON."""

from datetime import UTC, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from metrobike.config import SETTINGS


class RegionRecord(BaseModel):
    region_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    is_test_zone: bool = False

    @model_validator(mode="after")
    def flag_internal_test_zones(self) -> "RegionRecord":
        if self.name.lower() in {"testzone", "ic hq"}:
            self.is_test_zone = True
        return self


class StationInfoRecord(BaseModel):
    station_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    short_name: str | None = None
    region_id: str | None = None
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    capacity: int = Field(ge=0, le=500)
    station_type: str = "classic"
    has_kiosk: bool = True
    rental_uris_json: dict | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))


class StationStatusRecord(BaseModel):
    station_id: str = Field(min_length=1)
    num_bikes_available: int = Field(ge=0)
    num_ebikes_available: int = Field(default=0, ge=0)
    num_bikes_disabled: int = Field(default=0, ge=0)
    num_docks_available: int = Field(ge=0)
    num_docks_disabled: int = Field(default=0, ge=0)
    is_installed: bool
    is_renting: bool
    is_returning: bool
    last_reported_unix: int
    snapshot_at_utc: datetime

    @field_validator("last_reported_unix")
    @classmethod
    def check_sane_clock(cls, val: int) -> int:
        if val < SETTINGS.min_valid_unix_ts:
            raise ValueError(f"Broken sensor clock: last_reported={val} is before 2020")
        return val

    @model_validator(mode="after")
    def check_ebikes_do_not_exceed_total(self) -> "StationStatusRecord":
        if self.num_ebikes_available > self.num_bikes_available:
            raise ValueError(f"ebikes ({self.num_ebikes_available}) > total bikes ({self.num_bikes_available})")
        return self

    @property
    def last_reported_at_utc(self) -> datetime:
        return datetime.fromtimestamp(self.last_reported_unix, tz=UTC)
