"""
Stage 5: validate the scorecard the way a bank's model-risk team would.

1. Discrimination on each time period (train 2010-13, validation 2014, test 2015):
     AUC  = chance that a random bad borrower scores lower than a random good one (0.5 = coin toss)
     Gini = 2 x AUC - 1 (the number banks quote)
     KS   = biggest gap between the cumulative bad and good score distributions
   Benchmarked against Lending Club's own sub-grade on the same loans.
2. Calibration: predicted default rate vs actual, by score band, on the test year.
   The score is re-centred once on the 2014 validation year (a standard step), never on the test year.
3. Stability (PSI): do newer applicants (2015-2018) score like the ones the model learned from?
     PSI < 0.10 stable, 0.10-0.25 watch, > 0.25 investigate.
4. Leakage demo: the same model with "future" columns added looks far better and is useless.

Output  outputs/validation_metrics.csv, outputs/calibration_test.csv, outputs/psi.csv,
        outputs/leakage_demo.csv, outputs/model/calibration.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
SUBGRADES = [f"{g}{i}" for g in "ABCDEFG" for i in range(1, 6)]


def metrics(y: np.ndarray, risk: np.ndarray) -> dict:
    """risk: higher = riskier."""
    auc = roc_auc_score(y, risk)
    fpr, tpr, _ = roc_curve(y, risk)
    return {"auc": auc, "gini": 2 * auc - 1, "ks": float(np.max(tpr - fpr))}


def psi(expected: pd.Series, actual: pd.Series, edges: np.ndarray) -> float:
    e = np.histogram(expected, edges)[0] / len(expected)
    a = np.histogram(actual, edges)[0] / len(actual)
    e, a = np.clip(e, 1e-6, None), np.clip(a, 1e-6, None)
    return float(np.sum((a - e) * np.log(a / e)))


def main():
    s = pd.read_parquet(ROOT / "data" / "clean" / "scored.parquet")
    base = pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet", columns=["id"])
    mb = s[s["id"].isin(base["id"])].copy()
    mb["y"] = mb["is_bad"].astype(int)
    mb["lc_risk"] = mb["sub_grade"].map({g: i for i, g in enumerate(SUBGRADES)})
    periods = {"train 2010-2013": mb["vintage_year"].between(2010, 2013),
               "validation 2014": mb["vintage_year"] == 2014,
               "test 2015": mb["vintage_year"] == 2015,
               "crisis 2007-2009 (never seen)": mb["vintage_year"].between(2007, 2009)}

    rows = []
    for name, mask in periods.items():
        d = mb[mask]
        ours = metrics(d["y"].to_numpy(), -d["score"].to_numpy())
        lc = metrics(d["y"].to_numpy(), d["lc_risk"].to_numpy())
        rows.append({"period": name, "loans": len(d), "default_rate": d["y"].mean(),
                     "scorecard_auc": ours["auc"], "scorecard_gini": ours["gini"], "scorecard_ks": ours["ks"],
                     "lc_subgrade_gini": lc["gini"], "lc_subgrade_ks": lc["ks"]})
    met = pd.DataFrame(rows)
    met.round(4).to_csv(OUT / "validation_metrics.csv", index=False)
    print(met.round(3).to_string(index=False))

    # calibration: shift log-odds so the mean PD matches the 2014 validation year
    v = mb[periods["validation 2014"]]
    from scipy.optimize import brentq
    logit = np.log(v["pd"] / (1 - v["pd"]))
    shift = brentq(lambda c: (1 / (1 + np.exp(-(logit + c)))).mean() - v["y"].mean(), -3, 3)
    (OUT / "model" / "calibration.json").write_text(json.dumps({"logodds_shift": shift,
                                                               "fitted_on": "2014 validation year"}, indent=1))
    t = mb[periods["test 2015"]].copy()
    t["pd_cal"] = 1 / (1 + np.exp(-(np.log(t["pd"] / (1 - t["pd"])) + shift)))
    t["band"] = pd.cut(t["score"], [0, 540, 560, 570, 580, 590, 600, 610, 620, 640, 999])
    cal = t.groupby("band", observed=True).agg(loans=("y", "size"), predicted_pd=("pd_cal", "mean"),
                                               actual_default=("y", "mean")).reset_index()
    cal["band"] = cal["band"].astype(str)
    cal.round(4).to_csv(OUT / "calibration_test.csv", index=False)
    print(f"\ncalibration shift (log-odds, from 2014): {shift:+.3f}")
    print(cal.round(3).to_string(index=False))

    # stability: score distribution of each application year vs the training years (all applicants)
    edges = np.array([0, 540, 560, 570, 580, 590, 600, 610, 620, 640, 2000])
    ref = s.loc[s["vintage_year"].between(2010, 2013) & (s["term_months"] == 36), "score"]
    ps = [{"year": y, "applicants": int((s["vintage_year"] == y).sum()),
           "mean_score": s.loc[s["vintage_year"] == y, "score"].mean(),
           "psi_vs_train": psi(ref, s.loc[(s["vintage_year"] == y) & (s["term_months"] == 36), "score"], edges)}
          for y in range(2014, 2019)]
    ps = pd.DataFrame(ps)
    ps["status"] = pd.cut(ps["psi_vs_train"], [-1, .1, .25, 9], labels=["stable", "watch", "investigate"])
    ps.round(4).to_csv(OUT / "psi.csv", index=False)
    print("\n" + ps.round(3).to_string(index=False))

    leakage_demo(mb)


def leakage_demo(mb: pd.DataFrame):
    """Same simple model, with and without columns only known after the loan was issued."""
    honest = ["fico", "annual_inc", "dti", "revol_util", "inq_last_6mths", "loan_to_income"]
    leaky = honest + ["last_fico_range_high", "total_rec_late_fee", "last_pymnt_amnt"]
    tr = mb[mb["vintage_year"].between(2010, 2013)]
    te = mb[mb["vintage_year"] == 2015]
    rows = []
    for name, cols in [("application data only (honest)", honest), ("+ 3 'future' columns (leaky)", leaky)]:
        med = tr[cols].median()
        lr = LogisticRegression(max_iter=2000)
        Xtr, Xte = tr[cols].fillna(med), te[cols].fillna(med)
        mu, sd = Xtr.mean(), Xtr.std().replace(0, 1)
        lr.fit((Xtr - mu) / sd, tr["y"])
        p = lr.predict_proba((Xte - mu) / sd)[:, 1]
        rows.append({"model": name, "columns": len(cols), "test_auc": roc_auc_score(te["y"], p),
                     "test_gini": 2 * roc_auc_score(te["y"], p) - 1})
    d = pd.DataFrame(rows)
    d.round(4).to_csv(OUT / "leakage_demo.csv", index=False)
    print("\nleakage demo:\n" + d.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
