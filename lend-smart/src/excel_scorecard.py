"""
Stage 9: the Excel scorecard calculator (outputs/Lend_Smart_Scorecard.xlsx).

Type an applicant's details into the yellow cells; the workbook returns the score, the probability
of default, approve/decline, the top-3 reasons and the recommended loan amount. Every result is a
live formula over the 'Scorecard' and 'Policy' sheets, so a credit officer can audit each step.
"""
from __future__ import annotations

import json
import re
import statistics
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "Lend_Smart_Scorecard.xlsx"

FONT = "Arial"
BLUE, BLACK, GREEN = "0000FF", "000000", "008000"
YELLOW = PatternFill("solid", fgColor="FFFF00")
HEAD = PatternFill("solid", fgColor="0F2A4A")
SOFT = PatternFill("solid", fgColor="F2F4F8")
THIN = Border(bottom=Side(style="thin", color="DDDDDD"))

INPUTS = [  # variable, label, example, number format, note
    ("fico", "Credit score (FICO, 300-850)", 705, "0", "US credit score; the Indian equivalent is CIBIL"),
    ("annual_inc", "Annual income ($)", 62000, "$#,##0", "Self-reported annual income"),
    ("dti", "Existing debt-to-income (%)", 18.5, "0.0", "Monthly debt payments / monthly income x 100, excluding this loan"),
    ("revol_util", "Card limit used (%)", 45, "0.0", "Credit card balances / card limits x 100"),
    ("inq_last_6mths", "Credit enquiries, last 6 months", 1, "0", "Number of recent credit applications"),
    ("mort_acc", "Mortgage accounts", 0, "0", "Leave blank if unknown"),
    ("home_ownership", "Home ownership", "RENT", "@", "MORTGAGE, RENT, OWN or OTHER"),
    ("purpose", "Purpose of the loan", "debt_consolidation", "@", "Choose from the list"),
    ("loan_amnt", "Loan amount requested ($)", 15000, "$#,##0", "What the applicant asked for"),
]


def lower_bound(label: str) -> float:
    m = re.match(r"\((min|-?[\d.]+), ", label)
    return -1e9 if m.group(1) == "min" else float(m.group(1)) + 1e-9   # bands are (lower, upper]


def style_head(ws, row, cols):
    for c in range(1, cols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(name=FONT, bold=True, color="FFFFFF")
        cell.fill = HEAD


def main():
    card = json.loads((ROOT / "outputs" / "model" / "scorecard.json").read_text())
    policy = json.loads((ROOT / "outputs" / "model" / "policy.json").read_text())
    shift = json.loads((ROOT / "outputs" / "model" / "calibration.json").read_text())["logodds_shift"]
    keep = card["keep"]

    wb = Workbook()
    calc = wb.active
    calc.title = "Calculator"
    sc = wb.create_sheet("Scorecard")
    pol = wb.create_sheet("Policy")
    guide = wb.create_sheet("Guide")
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False

    # ---------------- Scorecard sheet: one block per variable ----------------
    sc.append(["Variable", "Meaning", "Band", "Lower bound (exclusive)", "Points"])
    style_head(sc, 1, 5)
    ranges, missing_pts, best_pts = {}, {}, {}
    for v in keep:
        pts = card["points"][v]
        start = sc.max_row + 1
        numeric = v not in ("home_ownership", "purpose")
        items = [(k, p) for k, p in pts.items() if k != "Missing"]
        if numeric:
            items.sort(key=lambda kp: lower_bound(kp[0]))
        for k, p in items:
            sc.append([v, card["reasons"][v], k, lower_bound(k) if numeric else None, p])
        end = sc.max_row
        ranges[v] = (start, end, numeric)
        # unknown value: the 'Missing' band if the model has one, else the median band (same rule as scorecard.score)
        missing_pts[v] = pts.get("Missing", round(float(statistics.median(pts.values())), 2))
        best_pts[v] = max(pts.values())
    for row in sc.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name=FONT, color=BLUE if c.column in (4, 5) else BLACK)
            c.border = THIN
        row[3].number_format = "0.00"
        row[4].number_format = "0.0"
    sc.column_dimensions["A"].width = 20
    sc.column_dimensions["B"].width = 40
    sc.column_dimensions["C"].width = 22
    sc.column_dimensions["D"].width = 22
    sc.column_dimensions["E"].width = 10
    sc.cell(row=sc.max_row + 2, column=1, value="Source: logistic regression on Weight of Evidence, fitted on "
            "167,149 Lending Club loans issued 2010-2013 (src/scorecard.py). 600 points = odds 15:1; +20 points doubles the odds."
            ).font = Font(name=FONT, italic=True, color="666666")

    # ---------------- Policy sheet ----------------
    pol.append(["Setting", "Value", "Meaning"])
    style_head(pol, 1, 3)
    settings = [("Approval cutoff (score)", policy["cutoff_score"], "0", "Lowest score approved: the recession-aware cutoff (strategy.py)"),
                ("Score offset", card["offset"], "0.000", "Score = offset + factor x ln(good:bad odds)"),
                ("Score factor", card["factor"], "0.000", "20 / ln(2): 20 points doubles the odds"),
                ("Calibration shift (log-odds)", shift, "0.000", "Re-centres PD on the 2014 validation year"),
                ("Loss given default (LGD)", policy["lgd"], "0.0%", "Share of the owed amount never recovered (2014 defaults)"),
                ("Exposure share at default (EAD)", policy["ead_share"], "0.0%", "Share of the loan still owed when it defaults"),
                ("Max total debt-to-income (%)", policy["max_total_dti"], "0.0", "Existing debts + new instalment must stay below this"),
                ("Max loan ($)", policy["max_loan"], "$#,##0", "Product maximum"),
                ("Term (months)", 36, "0", "All recommendations assume a 36-month loan")]
    for name, val, fmt, note in settings:
        pol.append([name, val, note])
        pol.cell(row=pol.max_row, column=2).number_format = fmt
        pol.cell(row=pol.max_row, column=2).font = Font(name=FONT, color=BLUE)
    P = {name: f"Policy!$B${i + 2}" for i, (name, *_rest) in enumerate(settings)}
    band_start = pol.max_row + 3
    pol.cell(row=band_start - 1, column=1, value="Score bands (limits apply from the cutoff upwards)").font = Font(name=FONT, bold=True)
    pol.append([])
    hdr = ["Min score", "Max score", "Typical rate (%)", "Max loan / income"]
    for j, h in enumerate(hdr, 1):
        pol.cell(row=band_start, column=j, value=h)
    style_head(pol, band_start, 4)
    for i, lim in enumerate(policy["limits"]):
        r = band_start + 1 + i
        for j, (val, fmt) in enumerate([(lim["min_score"], "0"), (lim["max_score"], "0"),
                                        (lim["avg_rate"], "0.00"), (lim["max_loan_to_income"], "0%")], 1):
            c = pol.cell(row=r, column=j, value=val)
            c.number_format = fmt
            c.font = Font(name=FONT, color=BLUE)
    b0, b1 = band_start + 1, band_start + len(policy["limits"])
    for row in pol.iter_rows(min_row=2, max_row=pol.max_row):
        for c in row:
            if c.font.color is None or c.font.color.rgb in (None, "FF000000"):
                c.font = Font(name=FONT, bold=c.font.bold)
    pol.column_dimensions["A"].width = 32
    pol.column_dimensions["B"].width = 14
    pol.column_dimensions["C"].width = 62
    pol.column_dimensions["D"].width = 18

    # ---------------- Calculator sheet ----------------
    calc.column_dimensions["A"].width = 38
    calc.column_dimensions["B"].width = 22
    calc.column_dimensions["C"].width = 4
    calc.column_dimensions["D"].width = 44
    calc.column_dimensions["E"].width = 12
    calc.column_dimensions["F"].width = 14
    calc["A1"] = "Lend Smart: credit scorecard calculator"
    calc["A1"].font = Font(name=FONT, bold=True, size=16, color="0F2A4A")
    calc["A2"] = "Edit only the yellow cells. Everything else is calculated. The example applicant shows the expected format."
    calc["A2"].font = Font(name=FONT, italic=True, color="666666")
    calc["A4"], calc["B4"] = "Applicant", "Input"
    style_head(calc, 4, 2)
    cell_of = {}
    for i, (v, label, example, fmt, note) in enumerate(INPUTS):
        r = 5 + i
        calc.cell(row=r, column=1, value=label).font = Font(name=FONT)
        c = calc.cell(row=r, column=2, value=example)
        c.fill, c.font, c.number_format = YELLOW, Font(name=FONT, color=BLUE), fmt
        c.comment = Comment(note, "Lend Smart")
        cell_of[v] = f"$B${r}"
    r_lti = 5 + len(INPUTS)
    calc.cell(row=r_lti, column=1, value="Loan amount / income (calculated)").font = Font(name=FONT)
    calc.cell(row=r_lti, column=2, value=f"=IFERROR({cell_of['loan_amnt']}/{cell_of['annual_inc']},0)").number_format = "0.0%"
    cell_of["loan_to_income"] = f"$B${r_lti}"

    dv_home = DataValidation(type="list", formula1='"MORTGAGE,RENT,OWN,OTHER"', allow_blank=False)
    purposes = [k for k in card["points"]["purpose"] if k != "Missing"]
    pol.cell(row=1, column=6, value="Purposes").font = Font(name=FONT, bold=True)
    for i, p in enumerate(sorted(purposes)):
        pol.cell(row=2 + i, column=6, value=p).font = Font(name=FONT)
    dv_purp = DataValidation(type="list", formula1=f"=Policy!$F$2:$F${1 + len(purposes)}", allow_blank=False)
    calc.add_data_validation(dv_home)
    calc.add_data_validation(dv_purp)
    dv_home.add(cell_of["home_ownership"])
    dv_purp.add(cell_of["purpose"])

    # points per variable (columns D-F)
    calc["D4"], calc["E4"], calc["F4"] = "Scorecard factor", "Points", "Points lost"
    style_head(calc, 4, 6)
    calc["C4"].fill = PatternFill(fill_type=None)
    pts_cells, lost_cells = [], []
    for i, v in enumerate(keep):
        r = 5 + i
        s, e, numeric = ranges[v]
        x = cell_of[v]
        calc.cell(row=r, column=4, value=card["reasons"][v]).font = Font(name=FONT)
        if numeric:
            f = (f'=IF({x}="",{missing_pts[v]},INDEX(Scorecard!$E${s}:$E${e},'
                 f'MATCH({x},Scorecard!$D${s}:$D${e},1)))')
        else:
            other = card["points"][v].get("other_rare", missing_pts[v])
            f = f'=IFERROR(INDEX(Scorecard!$E${s}:$E${e},MATCH({x},Scorecard!$C${s}:$C${e},0)),{other})'
        c = calc.cell(row=r, column=5, value=f)
        c.number_format, c.font = "0.0", Font(name=FONT, color=GREEN)
        lost = calc.cell(row=r, column=6, value=f"={best_pts[v]}-E{r}+ROW()/1000000")
        lost.number_format, lost.font = "0.0", Font(name=FONT)
        pts_cells.append(f"E{r}")
        lost_cells.append(f"$F${5}:$F${4 + len(keep)}")
    last = 4 + len(keep)

    r0 = r_lti + 2
    calc.cell(row=r0, column=1, value="Result").font = Font(name=FONT)
    style_head(calc, r0, 2)
    results = [
        ("Score (points)", f"=ROUND(SUM(E5:E{last}),0)", "0"),
        ("Probability of default (PD)", f"=1/(1+EXP(-(LN(1/(1+EXP((B{r0 + 1}-{P['Score offset']})/{P['Score factor']})))"
                                        f"-LN(1-1/(1+EXP((B{r0 + 1}-{P['Score offset']})/{P['Score factor']}))))"
                                        f"-{P['Calibration shift (log-odds)']}))", "0.0%"),
        ("Decision", f'=IF(B{r0 + 1}>={P["Approval cutoff (score)"]},"APPROVE","DECLINE")', "@"),
        ("Reason 1", f"=INDEX($D$5:$D${last},MATCH(LARGE($F$5:$F${last},1),$F$5:$F${last},0))", "@"),
        ("Reason 2", f"=INDEX($D$5:$D${last},MATCH(LARGE($F$5:$F${last},2),$F$5:$F${last},0))", "@"),
        ("Reason 3", f"=INDEX($D$5:$D${last},MATCH(LARGE($F$5:$F${last},3),$F$5:$F${last},0))", "@"),
        ("Band: max loan / income", f"=IF(B{r0 + 3}=\"APPROVE\",INDEX(Policy!$D${b0}:$D${b1},MATCH(B{r0 + 1},Policy!$A${b0}:$A${b1},1)),0)", "0%"),
        ("Band: typical annual rate (%)", f"=IF(B{r0 + 3}=\"APPROVE\",INDEX(Policy!$C${b0}:$C${b1},MATCH(B{r0 + 1},Policy!$A${b0}:$A${b1},1)),0)", "0.00"),
        ("Limit by income ($)", f"=B{r0 + 7}*{cell_of['annual_inc']}", "$#,##0"),
        ("Room for new monthly payment ($)", f"=MAX(0,({P['Max total debt-to-income (%)']}-{cell_of['dti']})/100*{cell_of['annual_inc']}/12)", "$#,##0"),
        ("Limit by affordability ($)", f"=IF(B{r0 + 8}>0,PV(B{r0 + 8}/1200,{P['Term (months)']},-B{r0 + 10}),0)", "$#,##0"),
        ("Recommended maximum loan ($)", f"=IF(B{r0 + 3}=\"APPROVE\",FLOOR(MIN(B{r0 + 9},B{r0 + 11},{P['Max loan ($)']}),500),0)", "$#,##0"),
        ("Amount offered ($)", f"=MIN({cell_of['loan_amnt']},B{r0 + 12})", "$#,##0"),
        ("Monthly payment ($)", f"=IF(B{r0 + 13}>0,PMT(B{r0 + 8}/1200,{P['Term (months)']},-B{r0 + 13}),0)", "$#,##0"),
        ("Expected loss on amount offered ($)", f"=B{r0 + 2}*{P['Exposure share at default (EAD)']}*{P['Loss given default (LGD)']}*B{r0 + 13}", "$#,##0"),
    ]
    for i, (label, f, fmt) in enumerate(results):
        r = r0 + 1 + i
        calc.cell(row=r, column=1, value=label).font = Font(name=FONT, bold=label in ("Decision", "Recommended maximum loan ($)"))
        c = calc.cell(row=r, column=2, value=f)
        c.number_format = fmt
        c.font = Font(name=FONT, bold=label in ("Score (points)", "Decision", "Recommended maximum loan ($)"))
        c.alignment = Alignment(horizontal="right")
        if i % 2 == 0:
            calc.cell(row=r, column=1).fill = SOFT
            c.fill = SOFT
    calc.freeze_panes = "A5"

    # ---------------- Guide ----------------
    lines = [
        ("How to use", True),
        ("1. Go to the Calculator sheet and change the yellow cells (blue text = inputs).", False),
        ("2. The score, PD, decision, reasons and loan limit update automatically.", False),
        ("3. Points per factor are shown in column E; 'Points lost' compares each factor with its best band.", False),
        ("   The three factors with the most points lost are the reasons given to a declined applicant.", False),
        ("", False),
        ("Colour code", True),
        ("Blue text = an input or a model parameter. Black = a formula. Green = a formula reading another sheet.", False),
        ("Yellow fill = a cell you are expected to edit.", False),
        ("", False),
        ("Where the numbers come from", True),
        ("Scorecard points: src/scorecard.py, trained on 2010-2013 Lending Club loans, tested on 2014-2015.", False),
        ("Cutoff and loan limits: src/strategy.py, chosen on 2014 data so the policy stays profitable even if", False),
        ("default rates rose to 2008-crisis levels (x" + f"{policy['stress_multiplier']:.2f}" + ", src/stress.py).", False),
        ("Loan limit = lower of (band's max loan-to-income x income) and what keeps total DTI below the maximum.", False),
        ("", False),
        ("Caveat", True),
        ("Built on US data from one lender, for learning and demonstration. Not a credit decision tool.", False),
    ]
    guide.column_dimensions["A"].width = 110
    for i, (t, bold) in enumerate(lines, 1):
        guide.cell(row=i, column=1, value=t).font = Font(name=FONT, bold=bold, size=12 if bold else 10)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None and (c.font is None or c.font.name != FONT):
                    c.font = Font(name=FONT, bold=c.font.bold if c.font else False,
                                  color=c.font.color if c.font else None)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(f"saved {OUT.relative_to(ROOT)}; input cells: {cell_of}")


if __name__ == "__main__":
    main()
