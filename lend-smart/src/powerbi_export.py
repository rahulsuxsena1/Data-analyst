"""
Stage 11: compact tables for the Power BI dashboard (powerbi_data/*.csv).

The full loan file (2.26M rows) is too big for GitHub, so each table is pre-aggregated
for one report view. The Power BI project in powerbi/ loads these files; see docs/POWERBI_GUIDE.md.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
TD = ROOT / "powerbi_data"
COST = 0.05


def main():
    TD.mkdir(exist_ok=True)
    s = pd.read_parquet(ROOT / "data" / "clean" / "scored.parquet",
                        columns=["id", "vintage_year", "vintage_q", "issue_date", "grade", "purpose", "addr_state",
                                 "term_months", "funded_amnt", "int_rate", "is_bad", "status_group", "profit", "score",
                                 "reason_1", "reason_2", "reason_3"])
    base = set(pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet", columns=["id"])["id"])

    # 1. portfolio by issue quarter x grade x term (all 2.26M loans)
    s["finished"] = (s["status_group"] != "open").astype(int)
    s["bad"] = s["is_bad"].fillna(0).astype(int)
    p = s.groupby(["vintage_q", "vintage_year", "grade", "term_months"]).agg(
        loans=("id", "size"), funded_usd=("funded_amnt", "sum"), avg_rate=("int_rate", "mean"),
        finished_loans=("finished", "sum"), defaults=("bad", "sum")).reset_index()
    p.to_csv(TD / "t1_portfolio_by_quarter_grade.csv", index=False)

    # 2. economics per score point on the 2015 test year -> cutoff slider
    t = s[s["id"].isin(base) & (s["vintage_year"] == 2015)].copy()
    t["net_profit"] = t["profit"] - COST * t["funded_amnt"]
    e = t.groupby("score").agg(loans=("id", "size"), defaults=("bad", "sum"), funded_usd=("funded_amnt", "sum"),
                               net_profit_usd=("net_profit", "sum")).reset_index()
    e.to_csv(TD / "t2_score_economics_2015.csv", index=False)

    # 3. declined-by-policy reason codes (2015, below the cutoff)
    import json
    cut = json.loads((OUT / "model" / "policy.json").read_text())["cutoff_score"]
    d = t[t["score"] < cut]
    r = pd.concat([d[f"reason_{k}"].rename("reason").to_frame().assign(rank=k) for k in (1, 2, 3)])
    r.groupby(["reason", "rank"]).size().rename("declines").reset_index().to_csv(TD / "t3_decline_reasons_2015.csv", index=False)

    # 4. by state (concentration map), finished 36-month loans
    m = s[s["id"].isin(base)]
    m.groupby("addr_state").agg(loans=("id", "size"), funded_usd=("funded_amnt", "sum"),
                                default_rate=("bad", "mean")).reset_index().to_csv(TD / "t4_by_state.csv", index=False)

    # 5. by purpose and grade
    m.groupby(["purpose", "grade"]).agg(loans=("id", "size"), default_rate=("bad", "mean"),
                                        net_return=("profit", lambda x: x.sum()), funded=("funded_amnt", "sum")) \
        .assign(realised_return_pct=lambda x: 100 * x["net_return"] / x["funded"]) \
        .drop(columns=["net_return", "funded"]).reset_index().to_csv(TD / "t5_purpose_grade.csv", index=False)

    # 6-11: analysis tables as they are
    copies = {"query_results/q07_vintage_curves.csv": "t6_vintage_curves.csv",
              "profit_curve_2015.csv": "t7_profit_curve_2015.csv",
              "policy_comparison_2015.csv": "t8_policy_comparison_2015.csv",
              "portfolio_stress_2015.csv": "t9_portfolio_stress.csv",
              "stress_by_band.csv": "t10_crisis_vs_calm_by_band.csv",
              "occupation_vs_scorecard.csv": "t11_occupation_vs_scorecard.csv",
              "query_results/q01_approval_funnel.csv": "t12_approval_funnel.csv"}
    for src, dst in copies.items():
        shutil.copy(OUT / src, TD / dst)
    for f in sorted(TD.glob("*.csv")):
        print(f"powerbi_data/{f.name:<36} {sum(1 for _ in open(f)) - 1:>7,} rows  {f.stat().st_size / 1e3:>7,.0f} KB")


if __name__ == "__main__":
    main()
