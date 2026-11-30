"""
Stage 10b: decision letters, written by Claude, checked by guardrails, with a template fallback.

The LLM never sees the model or the data, only the facts of one decision (name, decision,
amounts, the three reason codes). Every letter is checked before it can be sent:

  1. right decision     approval letters must say approved; declines must not
  2. reasons complete   a decline must mention each of its three reasons
  3. no invented reasons a decline must not mention a factor that was not one of its reasons
  4. numbers match       every $ amount and % in the letter must come from the decision
  5. no sensitive topics nothing about age, gender, race, religion, marital status, nationality, health...
  6. required notice     declines carry the fixed notice-of-rights sentence word for word
  7. length              at most 250 words

If any check fails, or there is no API key, the fixed template is used instead,
and the result records which one was sent and why.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

MODEL = "claude-opus-5-5"
NOTICE = ("You have the right to request the specific reasons for this decision and a free copy of the "
          "credit information we used, by replying to this email within 60 days.")
LENDER = "Lend Smart (demonstration lender)"

# customer-friendly wording and the words a letter must (or must not) use for each reason
REASON_TEXT = {
    "Credit score": ("your credit score", ["credit score"]),
    "Annual income": ("your annual income", ["annual income", "income level"]),
    "Mortgage accounts": ("your history with mortgage accounts", ["mortgage"]),
    "Loan amount relative to income": ("the size of the loan compared with your income", ["loan amount", "size of the loan"]),
    "Existing debt payments relative to income": ("your existing debt payments compared with your income",
                                                  ["existing debt", "debt payments", "debt-to-income"]),
    "Share of card limits already used": ("how much of your credit card limits is already in use",
                                          ["credit card", "card limit", "utilisation", "utilization"]),
    "Recent credit applications (last 6 months)": ("the number of recent credit applications",
                                                   ["credit applications", "enquiries", "inquiries"]),
    "Home ownership": ("your housing situation", ["housing situation", "home ownership", "homeowner"]),
    "Purpose of the loan": ("the purpose of the loan", ["purpose"]),
}
# whole-word patterns, so harmless words like "agency" or "message" don't trip the check
SENSITIVE = [r"\bage\b", r"\bgender", r"\bsex\b", r"\brace\b", r"\bethnic", r"\breligio", r"\bmarital", r"\bmarried\b",
             r"\bpregnan", r"national origin", r"\bnationality", r"\bdisabilit", r"\bhealth\b", r"\bcaste\b", r"\bcolou?r\b"]


@dataclass
class Letter:
    subject: str
    body: str
    source: str                         # "llm" or "template"
    checks: dict = field(default_factory=dict)
    fallback_reason: str = ""


def money(x: float) -> str:
    return f"${x:,.0f}"


def facts(name: str, d: dict) -> dict:
    f = {"applicant_name": name, "decision": d["decision"], "lender": LENDER,
         "requested_amount": money(d["requested"])}
    if d["decision"] == "APPROVE":
        f.update({"approved_amount": money(d["offered"]), "maximum_amount": money(d["max_loan"]),
                  "annual_interest_rate": f"{d['annual_rate']:.2f}%", "term": "36 months",
                  "monthly_payment": f"${d['monthly_payment']:,.2f}", "counter_offer": d["counter_offer"]})
    else:
        f["reasons"] = [REASON_TEXT[r][0] for r in d["reasons"]]
        f["notice_of_rights"] = NOTICE
    return f


def template_letter(name: str, d: dict) -> Letter:
    f = facts(name, d)
    if d["decision"] == "APPROVE":
        lines = [f"Dear {name},", "",
                 f"Good news: your loan application has been approved for {f['approved_amount']} over {f['term']}, "
                 f"at an annual interest rate of {f['annual_interest_rate']}. Your monthly payment will be {f['monthly_payment']}."]
        if d["counter_offer"]:
            lines += ["", f"You asked for {f['requested_amount']}. Based on your income and existing commitments, "
                          f"the largest amount we can responsibly lend is {f['maximum_amount']}."]
        lines += ["", "Reply to this email to accept the offer or ask any questions.", "", "Kind regards,", LENDER]
        subj = "Your loan application has been approved"
    else:
        reasons = f["reasons"]
        lines = [f"Dear {name},", "",
                 f"Thank you for applying for a loan of {f['requested_amount']}. After careful review, we are unable "
                 "to offer you a loan at this time.", "",
                 "The main factors in this decision were:",
                 *[f"  - {r[0].upper() + r[1:]}" for r in reasons], "",
                 "Improving these factors may help a future application.", "", NOTICE, "",
                 "Kind regards,", LENDER]
        subj = "Your loan application decision"
    letter = Letter(subj, "\n".join(lines), "template")
    letter.checks = check(letter, d)
    return letter


def llm_letter(name: str, d: dict) -> Letter:
    import anthropic

    client = anthropic.Anthropic()
    f = facts(name, d)
    schema = {"type": "object", "additionalProperties": False, "required": ["subject", "body"],
              "properties": {"subject": {"type": "string"}, "body": {"type": "string"}}}
    rules = ("Write a short, warm, plain-English email (max 180 words) to a loan applicant.\n"
             "Use ONLY the facts provided. Do not add any other reason, number, promise or advice.\n"
             "Never mention age, gender, race, religion, marital status, nationality or health.\n"
             "For a decline: name every reason listed, in plain words, and end with the notice_of_rights sentence exactly as given.\n"
             "For an approval: state the approved amount, rate, term and monthly payment; if counter_offer is true, "
             "explain that the requested amount could not be offered in full.\n"
             f"Sign off as: {LENDER}.")
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        system=rules,
        messages=[{"role": "user", "content": json.dumps(f, indent=1)}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("model declined")
    out = json.loads(next(b.text for b in resp.content if b.type == "text"))
    letter = Letter(out["subject"], out["body"], "llm")
    letter.checks = check(letter, d)
    return letter


def check(letter: Letter, d: dict) -> dict:
    text = (letter.subject + "\n" + letter.body)
    low = text.lower()
    c = {}
    if d["decision"] == "APPROVE":
        c["right_decision"] = "approved" in low and not re.search(r"unable to offer|declin|not approved", low)
    else:
        c["right_decision"] = not re.search(r"\bapproved\b|congratulat", low)
        given = set(d["reasons"])
        c["reasons_complete"] = all(any(k in low for k in REASON_TEXT[r][1]) for r in given)
        others = [r for r in REASON_TEXT if r not in given]
        c["no_invented_reasons"] = not any(any(k in low for k in REASON_TEXT[r][1]) for r in others
                                           if r not in ("Annual income",))      # 'income' appears inside other reasons
        c["notice_included"] = NOTICE in text
    allowed = {money(d["requested"]), money(d["offered"]), money(d["max_loan"]), f"${d['monthly_payment']:,.2f}",
               money(d["monthly_payment"]), f"{d['annual_rate']:.2f}%", f"{d['annual_rate']:.1f}%"}
    found = re.findall(r"\$[\d,]+(?:\.\d{2})?|\d+(?:\.\d+)?%", text)
    c["numbers_match"] = all(x in allowed for x in found)
    c["no_sensitive_topics"] = not any(re.search(w, low) for w in SENSITIVE)
    c["length_ok"] = len(text.split()) <= 250
    return c


def make_letter(name: str, d: dict, use_llm: bool | None = None) -> Letter:
    """Try the LLM (if a key is set), keep it only if every guardrail passes, else use the template."""
    if use_llm is None:
        use_llm = bool(os.environ.get("ANTHROPIC_API_KEY"))
    if not use_llm:
        t = template_letter(name, d)
        t.fallback_reason = "no API key set"
        return t
    try:
        letter = llm_letter(name, d)
    except Exception as e:                       # network, API or parsing problem
        t = template_letter(name, d)
        t.fallback_reason = f"LLM unavailable ({type(e).__name__})"
        return t
    failed = [k for k, ok in letter.checks.items() if not ok]
    if failed:
        t = template_letter(name, d)
        t.fallback_reason = "LLM letter failed checks: " + ", ".join(failed)
        return t
    return letter


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from decision import Applicant, Engine
    e = Engine()
    for a in [Applicant("Asha Rao", "asha@example.com", 705, 62000, 18.5, 45, 1, 0, "RENT", "debt_consolidation", 15000),
              Applicant("Vikram Shah", "vikram@example.com", 667, 38000, 31, 88, 4, 0, "RENT", "small_business", 20000),
              Applicant("Meera Iyer", "meera@example.com", 742, 95000, 12, 20, 0, 2, "MORTGAGE", "home_improvement", 45000)]:
        L = make_letter(a.name, e.decide(a).to_dict())
        print(f"--- {L.subject} [{L.source}; {L.fallback_reason}] checks={L.checks}\n{L.body}\n")
