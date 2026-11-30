"""
Decision engine: one applicant in, one complete credit decision out.

Uses exactly the same scorecard, cutoff and loan-limit rules as the analysis
(outputs/model/scorecard.json, calibration.json, policy.json), so the app, the Excel
calculator and the reported results can never disagree.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from scorecard import score
from strategy import limit_for

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "outputs" / "model"


@dataclass
class Applicant:
    name: str
    email: str
    fico: float
    annual_inc: float
    dti: float
    revol_util: float
    inq_last_6mths: float
    mort_acc: float | None
    home_ownership: str
    purpose: str
    loan_amnt: float


@dataclass
class Decision:
    decision: str                   # APPROVE / DECLINE
    score: int
    pd: float                       # calibrated probability of default
    cutoff: int
    reasons: list[str]
    requested: float
    max_loan: float
    offered: float
    annual_rate: float
    monthly_payment: float
    expected_loss: float
    counter_offer: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class Engine:
    def __init__(self):
        self.card = json.loads((MODEL_DIR / "scorecard.json").read_text())
        self.shift = json.loads((MODEL_DIR / "calibration.json").read_text())["logodds_shift"]
        self.policy = json.loads((MODEL_DIR / "policy.json").read_text())
        self.limits = pd.DataFrame(self.policy["limits"])

    def decide(self, a: Applicant) -> Decision:
        row = pd.DataFrame([{
            "fico": a.fico, "annual_inc": a.annual_inc, "dti": a.dti, "revol_util": a.revol_util,
            "inq_last_6mths": a.inq_last_6mths, "mort_acc": np.nan if a.mort_acc is None else a.mort_acc,
            "home_ownership": a.home_ownership, "purpose": a.purpose, "loan_amnt": a.loan_amnt,
            "loan_to_income": a.loan_amnt / a.annual_inc if a.annual_inc > 0 else np.nan}])
        s = score(row, self.card).iloc[0]
        pd_raw = float(s["pd"])
        pd_cal = 1 / (1 + np.exp(-(np.log(pd_raw / (1 - pd_raw)) + self.shift)))
        cutoff = int(self.policy["cutoff_score"])
        approve = int(s["score"]) >= cutoff
        reasons = [s["reason_1"], s["reason_2"], s["reason_3"]]
        notes = []
        if approve:
            max_loan = limit_for(int(s["score"]), a.annual_inc, a.dti, self.limits)
            band = self.limits[(self.limits["min_score"] <= s["score"]) & (s["score"] < self.limits["max_score"])]
            rate = float(band["avg_rate"].iloc[0]) if len(band) else 0.0
            offered = min(a.loan_amnt, max_loan)
            if max_loan < 1000:                         # nothing affordable to offer
                approve, offered = False, 0.0
                notes.append("Score passed, but existing debts leave no room for a new monthly payment.")
                reasons = ["Existing debt payments relative to income"] + [r for r in reasons if r != "Existing debt payments relative to income"][:2]
        else:
            max_loan, rate, offered = 0.0, 0.0, 0.0
        n = self.policy["term_months"]
        i = rate / 1200
        payment = offered * i / (1 - (1 + i) ** -n) if offered and i else 0.0
        el = pd_cal * self.policy["ead_share"] * self.policy["lgd"] * offered
        counter = approve and offered < a.loan_amnt
        if counter:
            notes.append(f"Requested ${a.loan_amnt:,.0f}; the recommended maximum is ${max_loan:,.0f}.")
        return Decision("APPROVE" if approve else "DECLINE", int(s["score"]), float(pd_cal), cutoff, reasons,
                        float(a.loan_amnt), float(max_loan), float(offered), round(rate, 2), round(payment, 2),
                        round(el, 2), counter, notes)


if __name__ == "__main__":
    e = Engine()
    for a in [Applicant("Asha Rao", "asha@example.com", 705, 62000, 18.5, 45, 1, 0, "RENT", "debt_consolidation", 15000),
              Applicant("Vikram Shah", "vikram@example.com", 667, 38000, 31, 88, 4, 0, "RENT", "small_business", 20000),
              Applicant("Meera Iyer", "meera@example.com", 742, 95000, 12, 20, 0, 2, "MORTGAGE", "home_improvement", 45000)]:
        print(a.name, e.decide(a).to_dict())
