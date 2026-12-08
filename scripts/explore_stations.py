"""First hands-on MetroBike script: fetch live GBFS feeds and join via O(1) dict lookups."""

import requests

REGIONS_URL = "https://gbfs.citibikenyc.com/gbfs/en/system_regions.json"
INFO_URL = "https://gbfs.citibikenyc.com/gbfs/en/station_information.json"
STATUS_URL = "https://gbfs.citibikenyc.com/gbfs/en/station_status.json"


def fetch_json(url: str) -> dict:
    """Download JSON from a URL with a 15-second timeout and fail-fast HTTP check."""
    response = requests.get(url, headers={"User-Agent": "MetroBikeLearner/1.0"}, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise TypeError(f"Expected JSON object from {url}, got {type(payload).__name__}")

    return payload


def main() -> None:
    regions_raw = fetch_json(REGIONS_URL)["data"]["regions"]
    info_raw = fetch_json(INFO_URL)["data"]["stations"]
    status_raw = fetch_json(STATUS_URL)["data"]["stations"]

    # Build O(1) hash maps ONCE so lookups inside the loop are instant!
    region_by_id: dict[str, str] = {r["region_id"]: r["name"] for r in regions_raw}
    info_by_id: dict[str, dict] = {s["station_id"]: s for s in info_raw}

    enriched: list[dict] = []
    missing_region_count = 0
    seen_ids: set[str] = set()

    for st in status_raw:
        sid = st["station_id"]
        if sid in seen_ids:
            continue
        seen_ids.add(sid)

        meta = info_by_id.get(sid)
        if not meta or st.get("is_renting") != 1 or meta.get("capacity", 0) == 0:
            continue

        reg_id = meta.get("region_id")
        if not reg_id:
            missing_region_count += 1
        region_name = region_by_id.get(reg_id or "", "Unknown Region")

        enriched.append(
            {
                "station_id": sid,
                "name": meta["name"],
                "region": region_name,
                "bikes": st["num_bikes_available"],
                "ebikes": st.get("num_ebikes_available", 0),
                "docks_free": st["num_docks_available"],
                "capacity": meta["capacity"],
            }
        )

    top_full = sorted(enriched, key=lambda row: row["bikes"], reverse=True)[:5]
    empty_stations = [row for row in enriched if row["bikes"] == 0]

    print(f"Active renting stations: {len(enriched)}")
    print(f"Stations missing region_id: {missing_region_count}")
    print(f"Currently EMPTY stations (0 bikes): {len(empty_stations)}\n")
    print("Top 5 Stations With Most Bikes Right Now:")
    for s in top_full:
        print(f"  - {s['name']} ({s['region']}): {s['bikes']} bikes ({s['ebikes']} e-bikes), {s['docks_free']} free docks")


if __name__ == "__main__":
    main()
