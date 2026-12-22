"""offline http mocking tests verifying GBFSClient retries 429 and fails fast on 404."""

import time

import pytest
import requests
import responses

from metrobike.client import GBFSClient


@responses.activate
def test_client_retries_429_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "sleep", lambda _: None)
    url = "https://gbfs.citibikenyc.com/gbfs/en/system_regions.json"
    responses.add(responses.GET, url, status=429)
    responses.add(responses.GET, url, json={"data": {"regions": []}}, status=200)

    with GBFSClient() as client:
        result = client.get_json(url)
    assert result == {"data": {"regions": []}}
    assert len(responses.calls) == 2


@responses.activate
def test_client_fails_fast_on_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "sleep", lambda _: None)
    url = "https://gbfs.citibikenyc.com/gbfs/en/does_not_exist.json"
    responses.add(responses.GET, url, status=404)

    with GBFSClient() as client:
        with pytest.raises(requests.HTTPError):
            client.get_json(url)
    assert len(responses.calls) == 1
