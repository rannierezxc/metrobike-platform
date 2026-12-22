# # Junior Engineer Version:

# import time

# import requests


# regions = requests.get("https://gbfs.citibikenyc.com/gbfs/en/system_regions.json").json()["data"]["regions"]
# info = requests.get("https://gbfs.citibikenyc.com/gbfs/en/station_information.json").json()["data"]["stations"]
# status = requests.get("https://gbfs.citibikenyc.com/gbfs/en/station_status.json").json()["data"]["stations"]

# t0 = time.perf_counter()
# comparisons = 0
# matched = []
# for st in status:
#     for meta in info:
#         comparisons += 1
#         if meta["station_id"] == st["station_id"]:
#             matched.append((st, meta))
#             break
# elapsed_ms = (time.perf_counter() - t0) * 1000
# print(f"0(N^2) nested loop did {comparisons:} comparsions in {elapsed_ms:.1f} ms")

# for st, meta in matched:
#     region_id = meta["region_id"]  # Crashes with KeyError on stations missing optional region_id!
#     region_name = next((r["name"] for r in regions if r["region_id"] == region_id), "Unknown")
#     if st["num_bikes_available"] > 50:
#         print(meta["name"], region_name, st["num_bikes_available"])

# Problems:
# 1)Reliability & Correctness: Direct meta["region_id"] indexing, no raise_for_status(), and no duplicate station_id guard
# Issue: Pipeline crashes with KeyError on valid optional fields; HTTP 404/500 errors fail cryptically at .json(); duplicate feed rows double counts
# 2)Efficiency & Performance: Nested for st in status: for meta in info: (O(N²)) instead of dict hash maps
# Issue:	Burns CPU doing N × M (~6.3M worst-case) comparisons instead of O(N + M) (~5K) lookups
# 3) Scale & High-Volume Ops: requests.get(url) without timeout= and O(N²) join scaling
# Issue: A stalled socket hangs Airflow/Cloud Run workers indefinitely; at 1M rows, O(N²) explodes to 1 trillion checks and times out
# 4) Maintainability & Team Velocity : Top-level script execution without if __name__ == "__main__":, functions, or type hints
# Issue: Cannot be safely imported, unit-tested, or verified with mypy

# Senior Engineer Version:
# Junior Flaw → Senior Fix Checklist:

# O(N²) nested loops → Pre-build region_by_id and info_by_id dict comprehensions for O(1) lookups
# meta["region_id"] KeyError → Use meta.get("region_id") and st.get("num_ebikes_available", 0) with safe defaults
# Missing timeout= & raise_for_status() → Enforce timeout=15 and call response.raise_for_status() immediately
# No dedup / no main() guard → Track seen_ids: set[str] (O(1)) and wrap execution in def main() -> None: + if __name__ == "__main__":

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
