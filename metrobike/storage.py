"""Persistence helpers: atomic raw JSON, DLQ quarantine JSONL, clean CSV & Snappy Parquet."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from metrobike.config import SETTINGS


def save_raw_json(payload: dict, name: str, base_dir: Path = SETTINGS.raw_dir) -> Path:
    base_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = base_dir / f"{name}_{stamp}.json"
    tmp_path = out_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload), encoding="utf-8")
    tmp_path.replace(out_path)
    return out_path


def save_dlq_jsonl(bad_rows: list[dict], name: str, base_dir: Path = SETTINGS.dlq_dir) -> Path | None:
    if not bad_rows:
        return None
    base_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = base_dir / f"{name}_dlq_{stamp}.jsonl"
    tmp_path = out_path.with_suffix(".jsonl.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        for row in bad_rows:
            f.write(json.dumps(row) + "\n")
    tmp_path.replace(out_path)
    return out_path


def save_clean_csv_and_parquet(
    rows: list[dict],
    name: str,
    base_dir: Path = SETTINGS.processed_dir,
) -> tuple[Path, Path]:
    base_dir.mkdir(parents=True, exist_ok=True)

    normalized_rows = [{k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in row.items()} for row in rows]
    df = pd.DataFrame(normalized_rows)
    for col in df.columns:
        if df[col].isna().all():
            df[col] = df[col].astype("string")

    csv_path = base_dir / f"{name}.csv"
    pq_path = base_dir / f"{name}.parquet"
    csv_tmp = csv_path.with_suffix(".csv.tmp")
    pq_tmp = pq_path.with_suffix(".parquet.tmp")
    df.to_csv(csv_tmp, index=False)
    df.to_parquet(
        pq_tmp,
        index=False,
        compression="snappy",
        coerce_timestamps="us",
        allow_truncated_timestamps=True,
    )
    csv_tmp.replace(csv_path)
    pq_tmp.replace(pq_path)
    return csv_path, pq_path
