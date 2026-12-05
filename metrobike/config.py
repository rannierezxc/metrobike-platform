"""Static immutable configuration: GBFS endpoints, validation limits, and storage folders."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MetroBikeSettings:
    regions_url: str = "https://gbfs.citibikenyc.com/gbfs/en/system_regions.json"
    station_info_url: str = (
        "https://gbfs.citibikenyc.com/gbfs/en/station_information.json"
    )
    station_status_url: str = "https://gbfs.citibikenyc.com/gbfs/en/station_status.json"
    user_agent: str = "MetroBikeDataPlatform/1.0"
    request_timeout_sec: int = 15
    min_valid_unix_ts: int = 1_577_836_800  # 2020-01-01T00:00:00Z
    raw_dir: Path = Path("data/raw")
    processed_dir: Path = Path("data/processed")
    dlq_dir: Path = Path("data/quarantine")
    log_dir: Path = Path("logs")
    max_dlq_ratio: float = (
        0.20  # Trip circuit breaker if >20% of records fail validation
    )


SETTINGS = MetroBikeSettings()
