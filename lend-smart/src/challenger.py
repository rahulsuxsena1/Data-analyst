"""
Stage 6: the AI challenger model (XGBoost) explained with SHAP.

Champion  = the scorecard (explainable, points-based, what the bank deploys)
Challenger = gradient-boosted trees on the same application data (no grade, no rate)

Same time split as the scorecard: learn 2010-2013, early-stop on 2014, test on 2015.
The challenger is judged in strategy.py on PROFIT at the same approval rate, not only on Gini.

SHAP explains each prediction: how much each input pushed this applicant's risk up or down.
That gives the challenger reason codes too, but they are approximations of a complex model,
which is why banks usually keep the scorecard for decisions and use the challenger to find
where the scorecard misses risk.

Output  outputs/challenger_metrics.csv, outputs/shap_importance.csv,
        outputs/shap_example.csv (one applicant explained), data/clean/challenger_pd.parquet
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import shap
import xgboost as xgb

from validate import metrics

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

NUM = ["fico", "annual_inc", "dti", "loan_to_income", "inq_last_6mths", "revol_util", "credit_history_months",
       "emp_years", "open_acc", "total_acc", "delinq_2yrs", "pub_rec", "loan_amnt", "mort_acc", "revol_bal",
       "pub_rec_bankruptcies"]
# NOT used: installment_to_income. The instalment is computed from Lending Club's interest rate,
# which LC sets from its own grade, so it would smuggle the "current policy" into the challenger.
CAT = ["home_ownership", "purpose", "verification_status"]
LABELS = {"fico": "Credit score", "annual_inc": "Annual income", "dti": "Debt-to-income",
          "loan_to_income": "Loan / income", "inq_last_6mths": "Recent credit applications",
          "revol_util": "Card utilisation", "credit_history_months": "Credit history length",
          "emp_years": "Years in job", "open_acc": "Open accounts", "total_acc": "Total accounts",
          "delinq_2yrs": "Missed payments (2y)", "pub_rec": "Public records", "loan_amnt": "Loan amount",
          "mort_acc": "Mortgage accounts", "revol_bal": "Card balance",
          "pub_rec_bankruptcies": "Bankruptcies",
          "home_ownership": "Home ownership", "purpose": "Purpose", "verification_status": "Income verified"}


def features(df: pd.DataFrame) -> pd.DataFrame:
    X = df[NUM].astype(float).copy()
    for c in CAT:
        X[c] = df[c].fillna("Missing").astype("category")
    return X


def main():
    s = pd.read_parquet(ROOT / "data" / "clean" / "scored.parquet")
    base = pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet", columns=["id"])
    mb = s[s["id"].isin(base["id"])].copy()
    cats = {c: sorted(s[c].fillna("Missing").unique()) for c in CAT}
    for c in CAT:
        s[c] = pd.Categorical(s[c].fillna("Missing"), categories=cats[c])
        mb[c] = pd.Categorical(mb[c].fillna("Missing"), categories=cats[c])
    y = mb["is_bad"].astype(int)
    tr = mb["vintage_year"].between(2010, 2013)
    va = mb["vintage_year"] == 2014
    te = mb["vintage_year"] == 2015

    model = xgb.XGBClassifier(n_estimators=2000, learning_rate=0.03, max_depth=4, min_child_weight=50,
                              subsample=0.8, colsample_bytree=0.8, reg_lambda=5, tree_method="hist",
                              enable_categorical=True, eval_metric="auc", early_stopping_rounds=100, n_jobs=4)
    model.fit(features(mb[tr]), y[tr], eval_set=[(features(mb[va]), y[va])], verbose=False)
    print(f"trees used: {model.best_iteration + 1}")

    rows = []
    for name, mask in [("train 2010-2013", tr), ("validation 2014", va), ("test 2015", te),
                       ("crisis 2007-2009 (never seen)", mb["vintage_year"].between(2007, 2009))]:
        p = model.predict_proba(features(mb[mask]))[:, 1]
        a = metrics(y[mask].to_numpy(), p)
        b = metrics(y[mask].to_numpy(), -mb.loc[mask, "score"].to_numpy())
        rows.append({"period": name, "challenger_gini": a["gini"], "challenger_ks": a["ks"],
                     "scorecard_gini": b["gini"], "gini_gain": a["gini"] - b["gini"]})
    met = pd.DataFrame(rows)
    met.round(4).to_csv(OUT / "challenger_metrics.csv", index=False)
    print(met.round(3).to_string(index=False))

    # predictions for every loan (strategy + stress test use them)
    s["challenger_pd"] = model.predict_proba(features(s))[:, 1]
    s[["id", "challenger_pd"]].to_parquet(ROOT / "data" / "clean" / "challenger_pd.parquet", index=False)

    # SHAP on a sample of the test year
    sample = mb[te].sample(20000, random_state=1)
    explainer = shap.TreeExplainer(model)
    sv = explainer.shap_values(features(sample))
    imp = pd.DataFrame({"feature": NUM + CAT, "meaning": [LABELS[c] for c in NUM + CAT],
                        "mean_abs_shap": np.abs(sv).mean(axis=0)}).sort_values("mean_abs_shap", ascending=False)
    imp["share_pct"] = 100 * imp["mean_abs_shap"] / imp["mean_abs_shap"].sum()
    imp.round(4).to_csv(OUT / "shap_importance.csv", index=False)
    print("\n" + imp.head(10).round(3).to_string(index=False))

    # one high-risk applicant explained, for the docs and the interview
    i = int(np.argmax(model.predict_proba(features(sample))[:, 1] * (sample["fico"] > 690)))
    row = sample.iloc[i]
    ex = pd.DataFrame({"feature": [LABELS[c] for c in NUM + CAT],
                       "value": [row[c] for c in NUM + CAT], "shap_logodds": sv[i]})
    ex = ex.reindex(ex["shap_logodds"].abs().sort_values(ascending=False).index).head(8)
    ex["direction"] = np.where(ex["shap_logodds"] > 0, "raises risk", "lowers risk")
    ex.round(4).to_csv(OUT / "shap_example.csv", index=False)
    print(f"\nexample applicant: challenger PD {model.predict_proba(features(sample.iloc[[i]]))[0, 1]:.1%}, "
          f"scorecard {row['score']} points\n" + ex.round(3).to_string(index=False))
    model.save_model(OUT / "model" / "challenger_xgb.json")


if __name__ == "__main__":
    main()
