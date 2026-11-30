-- Lend Smart: analysis queries (DuckDB SQL).
-- Each block starts with "-- name:" and states the business question it answers.
-- Run all:  python src/run_queries.py
-- "bad" = Charged Off / Default. Rates on model_base use only loans with a final outcome.


-- name: q01_approval_funnel
-- How selective was the lender? Approval rate per year (approved / all applications).
SELECT yr AS year, approved, rejected,
       approved + rejected AS applications,
       round(100.0 * approved / (approved + rejected), 1) AS approval_rate_pct
FROM applications_by_year
ORDER BY yr;


-- name: q02_portfolio_growth
-- How big is the book? Loans, money lent and mix by year (all 2.26M loans).
SELECT vintage_year AS year,
       count(*) AS loans,
       round(sum(funded_amnt) / 1e6, 1) AS funded_musd,
       round(avg(funded_amnt)) AS avg_loan_usd,
       round(avg(int_rate), 2) AS avg_rate_pct,
       round(100.0 * avg(CASE WHEN term_months = 60 THEN 1 ELSE 0 END), 1) AS pct_60_month,
       round(100.0 * sum(funded_amnt) / sum(sum(funded_amnt)) OVER (), 1) AS pct_of_all_lending
FROM loans
GROUP BY 1
ORDER BY 1;


-- name: q03_grade_risk_and_return
-- Current policy: does each Lending Club grade earn enough interest to cover its defaults?
-- realised return = (total received - amount lent) / amount lent, over the life of the loan.
SELECT grade,
       count(*) AS loans,
       round(avg(int_rate), 1) AS avg_rate_pct,
       round(100.0 * avg(is_bad), 1) AS default_rate_pct,
       round(100.0 * sum(profit) / sum(funded_amnt), 1) AS realised_return_pct,
       round(100.0 * (avg(is_bad) - 1.96 * sqrt(avg(is_bad) * (1 - avg(is_bad)) / count(*))), 1) AS default_ci_low,
       round(100.0 * (avg(is_bad) + 1.96 * sqrt(avg(is_bad) * (1 - avg(is_bad)) / count(*))), 1) AS default_ci_high
FROM model_base
GROUP BY grade
ORDER BY grade;


-- name: q04_default_by_credit_score
-- The single strongest signal: default rate by credit score (FICO) band.
SELECT CASE WHEN fico < 680 THEN '1. <680'
            WHEN fico < 700 THEN '2. 680-699'
            WHEN fico < 720 THEN '3. 700-719'
            WHEN fico < 750 THEN '4. 720-749'
            ELSE '5. 750+' END AS fico_band,
       count(*) AS loans,
       round(100.0 * avg(is_bad), 1) AS default_rate_pct,
       round(100.0 * sum(profit) / sum(funded_amnt), 1) AS realised_return_pct
FROM model_base
GROUP BY 1
ORDER BY 1;


-- name: q05_dti_by_income_matrix
-- Affordability: default rate by debt-to-income band within each income band.
SELECT CASE WHEN annual_inc < 40000 THEN '1. <40k'
            WHEN annual_inc < 65000 THEN '2. 40-65k'
            WHEN annual_inc < 100000 THEN '3. 65-100k'
            ELSE '4. 100k+' END AS income_band,
       round(100.0 * avg(CASE WHEN dti < 10 THEN is_bad END), 1) AS dti_under_10,
       round(100.0 * avg(CASE WHEN dti >= 10 AND dti < 20 THEN is_bad END), 1) AS dti_10_20,
       round(100.0 * avg(CASE WHEN dti >= 20 AND dti < 30 THEN is_bad END), 1) AS dti_20_30,
       round(100.0 * avg(CASE WHEN dti >= 30 THEN is_bad END), 1) AS dti_30_plus,
       count(*) AS loans
FROM model_base
GROUP BY 1
ORDER BY 1;


-- name: q06_purpose_ranking
-- Which loan purposes are riskiest? RANK among purposes with at least 2,000 loans.
SELECT purpose,
       count(*) AS loans,
       round(100.0 * avg(is_bad), 1) AS default_rate_pct,
       RANK() OVER (ORDER BY avg(is_bad) DESC) AS risk_rank
FROM model_base
GROUP BY purpose
HAVING count(*) >= 2000
ORDER BY risk_rank;


-- name: q07_vintage_curves
-- Vintage curves: cumulative % of 36-month loans charged off by months since issue, per issue year.
-- Each point uses only loans old enough to have reached that age by the Dec 2018 snapshot,
-- so young vintages (2016-2017) can be compared fairly with old ones at the same age.
WITH base AS (
    SELECT vintage_year, issue_date, months_to_default,
           date_diff('month', issue_date, DATE '2018-12-01') AS age_at_snapshot
    FROM loans
    WHERE term_months = 36 AND vintage_year BETWEEN 2009 AND 2017
),
ages AS (SELECT unnest([3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36]) AS mob)
SELECT b.vintage_year, a.mob AS months_on_book,
       count(*) AS loans_old_enough,
       round(100.0 * avg(CASE WHEN b.months_to_default <= a.mob THEN 1 ELSE 0 END), 2) AS cum_default_pct
FROM base b CROSS JOIN ages a
WHERE b.age_at_snapshot >= a.mob
GROUP BY 1, 2
HAVING count(*) >= 500
ORDER BY 1, 2;


-- name: q08_vintage_12m_yoy
-- Early warning by vintage: 12-month default rate per issue quarter, vs the same quarter a year earlier (LAG).
WITH q AS (
    SELECT vintage_q,
           count(*) AS loans,
           avg(CASE WHEN months_to_default <= 12 THEN 1.0 ELSE 0 END) AS d12
    FROM loans
    WHERE term_months = 36
      AND issue_date <= DATE '2017-12-01'
      AND vintage_year >= 2010
    GROUP BY 1
)
SELECT vintage_q, loans,
       round(100 * d12, 2) AS default_12m_pct,
       round(100 * (d12 - LAG(d12, 4) OVER (ORDER BY vintage_q)), 2) AS change_vs_year_before_pts
FROM q
ORDER BY vintage_q;


-- name: q09_crisis_vs_calm_by_grade
-- Preview of the stress test: how much worse did 2007-08 (crisis) loans do than 2010-12 (calm) loans, per grade?
WITH g AS (
    SELECT grade,
           avg(CASE WHEN vintage_year IN (2007, 2008) THEN is_bad END) AS crisis,
           avg(CASE WHEN vintage_year BETWEEN 2010 AND 2012 THEN is_bad END) AS calm,
           count(CASE WHEN vintage_year IN (2007, 2008) THEN 1 END) AS crisis_loans
    FROM model_base
    GROUP BY grade
)
SELECT grade, crisis_loans,
       round(100 * crisis, 1) AS crisis_default_pct,
       round(100 * calm, 1) AS calm_default_pct,
       round(crisis / calm, 2) AS stress_multiplier
FROM g
WHERE crisis_loans >= 100
ORDER BY grade;


-- name: q10_loss_components
-- Expected loss building blocks by grade: PD (default rate), EAD (share still owed), LGD (share not recovered).
-- Loss per dollar lent = PD x EAD share x LGD.
SELECT grade,
       round(100.0 * avg(is_bad), 1) AS pd_pct,
       round(100.0 * sum(ead) / sum(CASE WHEN is_bad = 1 THEN funded_amnt END), 1) AS ead_share_pct,
       round(100.0 * avg(lgd), 1) AS lgd_pct,
       round(100.0 * avg(is_bad)
             * sum(ead) / sum(CASE WHEN is_bad = 1 THEN funded_amnt END)
             * avg(lgd), 2) AS loss_per_100_lent
FROM model_base
GROUP BY grade
ORDER BY grade;


-- name: q11_state_concentration
-- Where is the money? Top 10 states by amount lent, running share (window SUM), and default rate.
-- State is reported for concentration risk only; it is never a scoring input.
WITH s AS (
    SELECT addr_state, sum(funded_amnt) AS funded, avg(is_bad) AS bad
    FROM model_base GROUP BY 1
)
SELECT addr_state,
       round(funded / 1e6, 1) AS funded_musd,
       round(100 * funded / sum(funded) OVER (), 1) AS share_pct,
       round(100 * sum(funded) OVER (ORDER BY funded DESC) / sum(funded) OVER (), 1) AS running_share_pct,
       round(100 * bad, 1) AS default_rate_pct
FROM s
ORDER BY funded DESC
LIMIT 10;


-- name: q12_loan_size_vs_income
-- Loan limits: within each grade, how does default change as the loan gets bigger relative to income?
SELECT grade,
       round(100.0 * avg(CASE WHEN loan_to_income < 0.10 THEN is_bad END), 1) AS lti_under_10pct,
       round(100.0 * avg(CASE WHEN loan_to_income >= 0.10 AND loan_to_income < 0.20 THEN is_bad END), 1) AS lti_10_20pct,
       round(100.0 * avg(CASE WHEN loan_to_income >= 0.20 AND loan_to_income < 0.30 THEN is_bad END), 1) AS lti_20_30pct,
       round(100.0 * avg(CASE WHEN loan_to_income >= 0.30 THEN is_bad END), 1) AS lti_30pct_plus
FROM model_base
GROUP BY grade
ORDER BY grade;


-- name: q13_top_purpose_each_year
-- What were people borrowing for? The top purpose by volume each year (ROW_NUMBER) and its share.
WITH p AS (
    SELECT vintage_year, purpose, count(*) AS n,
           ROW_NUMBER() OVER (PARTITION BY vintage_year ORDER BY count(*) DESC) AS rn,
           count(*) * 1.0 / sum(count(*)) OVER (PARTITION BY vintage_year) AS share
    FROM loans
    GROUP BY 1, 2
)
SELECT vintage_year AS year, purpose AS top_purpose, n AS loans, round(100 * share, 1) AS share_pct
FROM p
WHERE rn = 1
ORDER BY year;


-- name: q14_approved_vs_rejected_profile
-- Who got turned away? Requested amount and DTI of approved vs rejected applicants, 2012-2018.
SELECT 'approved' AS decision, count(*) AS applications,
       round(median(loan_amnt)) AS median_amount, round(median(dti), 1) AS median_dti
FROM loans WHERE vintage_year BETWEEN 2012 AND 2018
UNION ALL
SELECT 'rejected', count(*), round(median(amount_requested)), round(median(dti) FILTER (WHERE dti BETWEEN 0 AND 100), 1)
FROM rejected WHERE year(application_date) BETWEEN 2012 AND 2018;
