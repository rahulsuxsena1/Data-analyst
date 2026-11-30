"""
Stage 7: recession stress test, measured from the real 2008 crisis.

The data contains loans issued in 2007-2008, just before and during the global financial crisis.
The scorecard never saw them (it learned from 2010-2013). So we can ask an honest question:

    For borrowers with the SAME score, how much more often did they default in the crisis
    than in calm years (2010-2012)?

That ratio is the stress multiplier. Comparing at the same score matters: it separates
"the economy got worse" from "the lender approved weaker borrowers".

Pooled multiplier = actual crisis defaults / defaults expected at calm-year rates for the same score bands.
A bootstrap gives its 95% range, because there are only ~3,000 crisis loans.

Output  outputs/stress_by_band.csv, outputs/stress_multiplier.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
BANDS = [0, 560, 570, 580, 590, 600, 610, 2000]
CRISIS, CALM = (2007, 2008), (2010, 2012)


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def load() -> pd.DataFrame:
    s = pd.read_parquet(ROOT / "data" / "clean" / "scored.parquet",
                        columns=["id", "vintage_year", "score", "is_bad", "profit", "funded_amnt"])
    b = pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet", columns=["id"])
    m = s[s["id"].isin(b["id"])].copy()
    m["y"] = m["is_bad"].astype(int)
    m["band"] = pd.cut(m["score"], BANDS, right=False).astype(str)
    return m


def pooled_multiplier(crisis: pd.DataFrame, calm_rate: pd.Series) -> float:
    expected = crisis["band"].map(calm_rate).sum()
    return crisis["y"].sum() / expected


def main() -> dict:
    m = load()
    crisis = m[m["vintage_year"].between(*CRISIS)]
    calm = m[m["vintage_year"].between(*CALM)]
    calm_rate = calm.groupby("band")["y"].mean()

    rows = []
    for b, g in crisis.groupby("band"):
        lo, hi = wilson(g["y"].sum(), len(g))
        rows.append({"score_band": b, "crisis_loans": len(g), "crisis_default": g["y"].mean(),
                     "crisis_ci_low": lo, "crisis_ci_high": hi,
                     "calm_loans": int((calm["band"] == b).sum()), "calm_default": calm_rate.get(b, np.nan),
                     "multiplier": g["y"].mean() / calm_rate.get(b, np.nan),
                     "crisis_return_pct": 100 * g["profit"].sum() / g["funded_amnt"].sum(),
                     "calm_return_pct": 100 * calm.loc[calm["band"] == b, "profit"].sum()
                     / calm.loc[calm["band"] == b, "funded_amnt"].sum()})
    by_band = pd.DataFrame(rows).sort_values("score_band")
    by_band.round(4).to_csv(OUT / "stress_by_band.csv", index=False)

    mult = pooled_multiplier(crisis, calm_rate)
    rng = np.random.default_rng(7)
    boots = []
    for _ in range(2000):
        c = crisis.sample(len(crisis), replace=True, random_state=int(rng.integers(1e9)))
        k = calm.sample(len(calm), replace=True, random_state=int(rng.integers(1e9)))
        boots.append(pooled_multiplier(c, k.groupby("band")["y"].mean()))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    res = {"multiplier": mult, "ci_low": lo, "ci_high": hi, "crisis_years": list(CRISIS), "calm_years": list(CALM),
           "crisis_loans": len(crisis), "crisis_default_rate": crisis["y"].mean(),
           "calm_default_rate": calm["y"].mean(),
           "crisis_return_pct": 100 * crisis["profit"].sum() / crisis["funded_amnt"].sum(),
           "calm_return_pct": 100 * calm["profit"].sum() / calm["funded_amnt"].sum()}
    (OUT / "stress_multiplier.json").write_text(json.dumps(res, indent=1))
    print(by_band.round(3).to_string(index=False))
    print(f"\npooled stress multiplier (same score, crisis vs calm): {mult:.2f}x  (95% range {lo:.2f}-{hi:.2f})")
    return res


if __name__ == "__main__":
    main()
