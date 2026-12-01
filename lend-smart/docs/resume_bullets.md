# Resume bullets

**Lend Smart: Credit Risk Analytics & Lending Strategy** | SQL (DuckDB), Python, Excel, Power BI (DAX), XGBoost, Claude API | [link]

- Built a bank-style credit scorecard (WOE/IV, logistic regression, reason codes) on **2.26M real loans**, validated out-of-time
  (Gini 0.30 on an unseen year) and benchmarked against the lender's own grades.
- Chose a recession-aware approval cutoff that approved **25% fewer loans** yet raised net profit **from $56.0M to $58.7M** on the
  test year; an XGBoost challenger with SHAP explanations reached **$62.5M** at the same approval rate.
- Stress-tested the portfolio with real 2008 crisis loans (defaults **×1.47** at the same score): projected recession profit
  **$60M vs $40M** for the lender's approve-all book.
- Set loan limits by score band and affordability; loans above the limit defaulted **16.0% vs 11.6%**.
- Built a 3-page **Power BI** report (25 DAX measures) with a what-if cutoff slicer that recomputes approvals, defaults and
  profit live, plus an **Excel** scorecard calculator that returns a decision, reasons and a recommended loan amount.
- Used an LLM to classify **185,000 job titles** (accuracy measured on a held-out sample) and built a decision app that emails
  AI-written letters via Gmail, with **7 guardrail checks** and a template fallback.

**Shorter version (3 bullets):**
- Credit scorecard + recession-aware cutoff on 2.26M real loans: 25% fewer approvals, +$2.7M net profit on an unseen year.
- Stress test from real 2008 loans (defaults ×1.47); XGBoost + SHAP challenger (+$3.8M); loan limits that cut defaults 16.0% → 11.6%.
- Decision app with Claude-written letters checked by 7 guardrails and sent via Gmail; LLM classification of 185k job titles.
