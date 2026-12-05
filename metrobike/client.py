"""Resilient http client with session pooling and jittered exponential backoff"""

import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from metrobike.config import SETTINGS


class TransientAPIError(Exception):
    """temporary network/hhtp error worth retrying (429, 5xx, timeout)"""


class GBFSClient:
    def __init__(self, timeout_seconds: int = SETTINGS.request_timeout_sec) -> None:
        self.timeout = timeout_seconds
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": SETTINGS.user_agent})

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "GBFSClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    @retry(
        retry=retry_if_exception_type(TransientAPIError),
        stop=stop_after_attempt(4),
        wait=wait_exponential_jitter(initial=1, max=8),
        reraise=True,
    )
    def get_json(self, url: str) -> dict:
        try:
            resp = self.session.get(url, timeout=self.timeout)
        except requests.RequestException as exc:
            raise TransientAPIError(f"Network calling {url}") from exc

        if resp.status_code in {429, 500, 502, 503, 504}:
            raise TransientAPIError(f"Teporary http {resp.status_code} from {url}")
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, dict):
            raise TypeError(
                f"Expected JSON object from {url}, got {type(payload).__name__}"
            )

        return payload
