# storage/local_store.py
# Lightweight local persistence for processed runs (no external DB).

from __future__ import annotations
import json
import os
import re
import time
import typing as t
import pandas as pd

# Optional Parquet support
try:
    import pyarrow  # noqa: F401
    _HAS_PARQUET = True
except Exception:
    _HAS_PARQUET = False

RUNS_DIR = "runs"

def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)

def _safe_slug(s: str) -> str:
    s = s.strip().replace(" ", "_")
    return re.sub(r"[^a-zA-Z0-9_\-\.]", "", s)

def new_run_path(source_label: str) -> str:
    ts = time.strftime("%Y%m%d_%H%M%S")
    root = os.path.join(RUNS_DIR, f"{ts}_{_safe_slug(source_label or 'run')}")
    _ensure_dir(root)
    return root

def save_run(root: str, full_df: pd.DataFrame, valid_df: pd.DataFrame, invalid_df: pd.DataFrame, meta: dict) -> dict:
    _ensure_dir(root)
    # Save meta
    with open(os.path.join(root, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    # Save data
    if _HAS_PARQUET:
        full_df.to_parquet(os.path.join(root, "processed.parquet"), index=False)
        valid_df.to_parquet(os.path.join(root, "valid.parquet"), index=False)
        invalid_df.to_parquet(os.path.join(root, "invalid.parquet"), index=False)
        # Also CSV for easy viewing
        full_df.to_csv(os.path.join(root, "processed.csv"), index=False)
        valid_df.to_csv(os.path.join(root, "valid.csv"), index=False)
        invalid_df.to_csv(os.path.join(root, "invalid.csv"), index=False)
    else:
        full_df.to_csv(os.path.join(root, "processed.csv"), index=False)
        valid_df.to_csv(os.path.join(root, "valid.csv"), index=False)
        invalid_df.to_csv(os.path.join(root, "invalid.csv"), index=False)
    return {"root": root, "saved": True}

def list_runs() -> list[dict]:
    if not os.path.isdir(RUNS_DIR):
        return []
    items = []
    for name in sorted(os.listdir(RUNS_DIR)):
        root = os.path.join(RUNS_DIR, name)
        if not os.path.isdir(root):
            continue
        meta_path = os.path.join(root, "meta.json")
        meta = {}
        if os.path.isfile(meta_path):
            try:
                meta = json.load(open(meta_path, "r", encoding="utf-8"))
            except Exception:
                meta = {}
        items.append({"name": name, "root": root, "meta": meta})
    return sorted(items, key=lambda x: x["name"], reverse=True)

def load_run(root: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    meta = {}
    mp = os.path.join(root, "meta.json")
    if os.path.isfile(mp):
        try:
            meta = json.load(open(mp, "r", encoding="utf-8"))
        except Exception:
            meta = {}
    # Prefer Parquet if present
    def _read_df(base: str) -> pd.DataFrame:
        pq = os.path.join(root, f"{base}.parquet")
        if _HAS_PARQUET and os.path.isfile(pq):
            return pd.read_parquet(pq)
        csvp = os.path.join(root, f"{base}.csv")
        if os.path.isfile(csvp):
            return pd.read_csv(csvp)
        return pd.DataFrame()
    full_df = _read_df("processed")
    valid_df = _read_df("valid")
    invalid_df = _read_df("invalid")
    return full_df, valid_df, invalid_df, meta
