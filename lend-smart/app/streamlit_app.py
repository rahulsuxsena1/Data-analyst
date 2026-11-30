"""
Lend Smart loan decision app.

    pip install -r requirements.txt
    streamlit run app/streamlit_app.py

Apply -> scorecard decision -> AI letter (checked by guardrails) -> email via Gmail (or dry run).
Settings live in a private .env file: copy .env.example to .env and fill it in.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from decision import Applicant, Engine  # noqa: E402
from emailer import settings  # noqa: E402
from emailer import send as send_email  # noqa: E402
from letters import make_letter  # noqa: E402

st.set_page_config(page_title="Lend Smart: loan decision", page_icon="🏦", layout="wide")


@st.cache_resource
def engine() -> Engine:
    return Engine()


cfg = settings()
e = engine()
llm_on = bool(os.environ.get("ANTHROPIC_API_KEY"))

with st.sidebar:
    st.header("Settings")
    st.write(f"**Email mode:** {'Dry run (saved to outbox/)' if cfg['dry_run'] else 'LIVE: sends real email'}")
    st.write(f"**Allowed recipients:** {len(cfg['allowlist'])} on the allowlist")
    st.write(f"**Letters:** {'AI-written (Claude) + guardrails' if llm_on else 'Template (no API key set)'}")
    st.write(f"**Approval cutoff:** score {e.policy['cutoff_score']}")
    st.caption("Change these in the .env file, then restart the app.")
    st.divider()
    st.caption("Demonstration only. Built on US Lending Club data for a data analytics portfolio. "
               "Not a real lender and not a credit decision.")

st.title("Lend Smart: loan application")
st.caption("Scorecard decision, recommended loan amount, an AI-written letter checked by guardrails, and an email.")

with st.form("apply"):
    c1, c2, c3 = st.columns(3)
    name = c1.text_input("Full name", "Asha Rao")
    email = c1.text_input("Email (must be on the allowlist)", cfg["allowlist"][0] if cfg["allowlist"] else "")
    amount = c1.number_input("Loan amount requested ($)", 1000, 40000, 15000, step=500)
    purpose = c1.selectbox("Purpose", ["debt_consolidation", "credit_card", "home_improvement", "major_purchase",
                                       "medical", "car", "small_business", "moving", "vacation", "house", "other"])
    fico = c2.number_input("Credit score (FICO 300-850)", 300, 850, 705)
    income = c2.number_input("Annual income ($)", 5000, 1_000_000, 62000, step=1000)
    dti = c2.number_input("Existing debt-to-income (%)", 0.0, 100.0, 18.5, step=0.5,
                          help="Monthly debt payments / monthly income x 100, excluding this loan")
    util = c3.number_input("Credit card limit used (%)", 0.0, 150.0, 45.0, step=1.0)
    inq = c3.number_input("Credit applications in the last 6 months", 0, 30, 1)
    mort = c3.number_input("Mortgage accounts", 0, 20, 0)
    home = c3.selectbox("Home ownership", ["RENT", "MORTGAGE", "OWN", "OTHER"])
    submitted = st.form_submit_button("Get decision", type="primary")

if submitted:
    a = Applicant(name, email, fico, income, dti, util, inq, mort, home, purpose, amount)
    d = e.decide(a).to_dict()
    st.session_state["result"] = (a, d, make_letter(name, d))

if "result" in st.session_state:
    a, d, letter = st.session_state["result"]
    approved = d["decision"] == "APPROVE"
    st.divider()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Decision", "Approved" if approved else "Declined")
    m2.metric("Score", d["score"], f"{d['score'] - d['cutoff']:+d} vs cutoff {d['cutoff']}")
    m3.metric("Chance of default", f"{d['pd']:.1%}")
    m4.metric("Recommended maximum", f"${d['max_loan']:,.0f}" if approved else "n/a")
    if approved:
        st.success(f"Offer: ${d['offered']:,.0f} over 36 months at {d['annual_rate']:.2f}% "
                   f"= ${d['monthly_payment']:,.2f} a month. Expected loss to the lender: ${d['expected_loss']:,.0f}.")
    for n in d["notes"]:
        st.info(n)
    st.write("**Main factors (reason codes):** " + " · ".join(d["reasons"]))

    st.subheader("Decision letter")
    st.caption(f"Written by: {'Claude (AI)' if letter.source == 'llm' else 'fixed template'}"
               + (f" · {letter.fallback_reason}" if letter.fallback_reason else ""))
    st.text_input("Subject", letter.subject, disabled=True)
    st.text_area("Body", letter.body, height=300, disabled=True)
    with st.expander("Guardrail checks"):
        for k, ok in letter.checks.items():
            st.write(("✅ " if ok else "❌ ") + k.replace("_", " "))
    if st.button("Send email" if not cfg["dry_run"] else "Send (dry run: save to outbox)"):
        status, detail = send_email(a.email, letter.subject, letter.body)
        {"sent": st.success, "dry_run": st.info}.get(status, st.error)(detail)
