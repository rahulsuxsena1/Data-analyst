# Tableau Public dashboard: build guide

Build three dashboards in **Tableau Public** (free, Windows and Mac) from the small CSVs in `tableau_data/`,
then publish them to get a **public link** for your CV. Expect 3-4 hours the first time.

> Tableau Public saves to the web, so it never contains private data. These tables are aggregated public Lending Club data.

## 0. Connect the data

1. Install Tableau Public from public.tableau.com and sign in.
2. **Connect → Text file** → open `tableau_data/t1_portfolio_by_quarter_grade.csv`.
3. Add every other CSV as a **separate data source** (Data → New Data Source). They are summaries for different views,
   so do not join them.
4. Check types: `score`, `loans`, `defaults` = Number (whole); `*_usd`, `*_musd`, rates = Number (decimal);
   `vintage_q` = String; `addr_state` = **Geographic role → State/Province**.

## Dashboard 1: Portfolio

**Title:** "2.26M loans, 7.6% approval rate, and a lender that got stricter"

| Sheet | Build |
|---|---|
| KPI tiles | From `t1`: `SUM(loans)`, `SUM(funded_usd)`, and `SUM(defaults) / SUM(finished_loans)` as "Default rate (finished loans)". One Text sheet each |
| Approval funnel | `t12`: Columns `year`, Rows `approval_rate_pct`, Marks: Line + labels |
| Lending by quarter | `t1`: Columns `vintage_q`, Rows `SUM(funded_usd)`, Color `grade` (stacked bars) |
| Map | `t4`: double-click `addr_state` → filled map, Color `funded_usd`, Tooltip `default_rate` |
| Grade risk vs return | `t5`: Columns `grade`, Rows `AVG(default_rate)` and `AVG(realised_return_pct)` as **two separate sheets** (never a dual axis) |

## Dashboard 2: Risk and vintages

**Title:** "Same score, worse economy: the 2008 crisis multiplied defaults by 1.47"

| Sheet | Build |
|---|---|
| Vintage curves | `t6`: Columns `months_on_book`, Rows `cum_default_pct`, Color `vintage_year` (as discrete). Filter years 2012-2017 |
| Crisis vs calm | `t10`: Columns `score_band`, Rows `calm_default` and `crisis_default` side by side (Measure Names on Color) |
| Stress test | `t9`: Columns `book`, `scenario`; Rows `net_profit_musd`; Color `scenario` |
| Occupation signal | `t11`: Rows `group_name`, Columns `actual_minus_predicted_pts`, sorted; Color by sign (calculated field `[actual_minus_predicted_pts] > 0`) |

## Dashboard 3: Approval strategy, with a live cutoff slider

**Title:** "Approving 25% fewer loans earns more"

1. In data source `t2_score_economics_2015`, create a **parameter** `Cutoff`: Integer, range 520-660, step 5, current value **570**.
   Right-click it → **Show Parameter** (this is the slider).
2. Calculated fields:

```
Approved?            [score] >= [Cutoff]
Approved loans       SUM(IF [score] >= [Cutoff] THEN [loans] END)
Approval rate        [Approved loans] / SUM([loans])
Approved defaults    SUM(IF [score] >= [Cutoff] THEN [defaults] END)
Default rate         [Approved defaults] / [Approved loans]
Net profit ($M)      SUM(IF [score] >= [Cutoff] THEN [net_profit_usd] END) / 1000000
Profit vs approve-all ($M)   [Net profit ($M)] - SUM([net_profit_usd]) / 1000000
```

3. Sheets:
   * **KPI row:** Approval rate, Default rate, Net profit ($M), Profit vs approve-all ($M). Each updates as the slider moves.
   * **Profit by score:** Columns `score` (continuous), Rows `SUM(net_profit_usd)`, Color `Approved?`. Shows which scores lose money.
   * **Profit curve:** `t7`: Columns `approval_rate`, Rows `scorecard_net_profit_musd`, `lc_grade_net_profit_musd`, `challenger_net_profit_musd` (Measure Values, one axis).
   * **Policy table:** `t8` as a text table.
   * **Why applicants are declined:** `t3`: Rows `reason`, Columns `SUM(declines)`, filter `rank` = 1.

4. Try the slider: at 570 you should see about 74.6% approved, 11.9% default rate and $58.7M net profit.

## Publish

**File → Save to Tableau Public**, name it "Lend Smart: credit risk and lending strategy". Copy the link into the README,
the showcase page and your CV. Take screenshots of the three dashboards and save them as `images/tableau_portfolio.png`,
`images/tableau_risk.png` and `images/tableau_strategy.png`.

## Design rules

- Every dashboard title is a **finding**, not a label.
- One accent colour for what matters; everything else grey.
- No dual axes and no pie charts; label units ("$M", "%").
- A small note on each dashboard: "Lending Club public data, 2007-2018. Net profit assumes a 5% funding & servicing cost."
