"""
Download the Lending Club data from Kaggle (about 650 MB compressed).

    python src/download_data.py

Needs a Kaggle API token: kaggle.com -> Settings -> API -> Create New Token, which downloads kaggle.json.
Either place it at ~/.kaggle/kaggle.json, or set KAGGLE_USERNAME and KAGGLE_KEY.
The files are not stored in this repository because of their size.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = "wordsforthewise/lending-club"
FILES = ["accepted_2007_to_2018Q4.csv.gz", "rejected_2007_to_2018Q4.csv.gz"]


def auth_header() -> dict:
    user, key = os.environ.get("KAGGLE_USERNAME"), os.environ.get("KAGGLE_KEY")
    cfg = Path.home() / ".kaggle" / "kaggle.json"
    if not (user and key) and cfg.exists():
        d = json.loads(cfg.read_text())
        user, key = d["username"], d["key"]
    if not (user and key):
        return {}          # e.g. a proxy that injects credentials
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{key}".encode()).decode()}


def main():
    out = ROOT / "data" / "raw"
    out.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        dest = out / f
        if dest.exists():
            print(f"{f}: already downloaded")
            continue
        url = f"https://www.kaggle.com/api/v1/datasets/download/{DATASET}/{f}"
        req = urllib.request.Request(url, headers=auth_header())
        print(f"downloading {f} ...")
        with urllib.request.urlopen(req) as r, open(dest, "wb") as fh:
            while chunk := r.read(1 << 20):
                fh.write(chunk)
        print(f"{f}: {dest.stat().st_size / 1e6:,.0f} MB")


if __name__ == "__main__":
    main()
