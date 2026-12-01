"""
Generate the Lend Smart Power BI Project (PBIP) as plain-text files.

    python powerbi/build_pbip.py        (run from the lend-smart folder; also part of run_pipeline.py)

Output (open LendSmart.pbip in Power BI Desktop):
    powerbi/LendSmart.pbip
    powerbi/LendSmart.SemanticModel/   12 tables from powerbi_data/*.csv, a Cutoff parameter table, DAX measures (TMDL)
    powerbi/LendSmart.Report/          3 report pages in PBIR: Portfolio, Risk & Recession, Approval Strategy

The 'Approval Strategy' page has a live cutoff: pick a score and every KPI and chart recomputes
from the real 2015 loans. See docs/POWERBI_GUIDE.md.
"""
from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "LendSmart"
SM = HERE / f"{NAME}.SemanticModel"
RP = HERE / f"{NAME}.Report"
DEFAULT_FOLDER = "C:\\LendSmart\\powerbi_data\\"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
V_REPORT, V_PAGE, V_VISUAL = "3.0.0", "2.0.0", "2.4.0"
CUTOFF_DEFAULT, CUTOFF_MIN, CUTOFF_MAX, CUTOFF_STEP = 570, 520, 650, 5


def tag(*parts: str) -> str:
    """Stable lineage tag, so regenerating does not create a diff."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "lendsmart/" + "/".join(parts)))


def q(name: str) -> str:
    """Quote a TMDL object name when it contains anything but letters, digits and _."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


# ============================================================================
# SEMANTIC MODEL
# ============================================================================
T, I, D = ("string", "type text", None), ("int64", "Int64.Type", "#,0"), ("double", "type number", None)
P = ("double", "type number", "0.0%")          # a share stored as 0-1

TABLES: dict[str, dict] = {
    "portfolio": {"file": "t1_portfolio_by_quarter_grade.csv", "cols": {
        "vintage_q": T, "vintage_year": I, "grade": T, "term_months": I, "loans": I, "funded_usd": D,
        "avg_rate": D, "finished_loans": I, "defaults": I}},
    "score_economics": {"file": "t2_score_economics_2015.csv", "cols": {
        "score": I, "loans": I, "defaults": I, "funded_usd": D, "net_profit_usd": D}},
    "decline_reasons": {"file": "t3_decline_reasons_2015.csv", "cols": {"reason": T, "rank": I, "declines": I}},
    "by_state": {"file": "t4_by_state.csv", "cols": {"addr_state": T, "loans": I, "funded_usd": D, "default_rate": P}},
    "purpose_grade": {"file": "t5_purpose_grade.csv", "cols": {
        "purpose": T, "grade": T, "loans": I, "default_rate": P, "realised_return_pct": D}},
    "vintage_curves": {"file": "t6_vintage_curves.csv", "cols": {
        "vintage_year": I, "months_on_book": I, "loans_old_enough": I, "cum_default_pct": D}},
    "profit_curve": {"file": "t7_profit_curve_2015.csv", "cols": {
        "approval_rate": P, "scorecard_net_profit_musd": D, "scorecard_default_rate": P,
        "lc_grade_net_profit_musd": D, "lc_grade_default_rate": P,
        "challenger_net_profit_musd": D, "challenger_default_rate": P}},
    "policies": {"file": "t8_policy_comparison_2015.csv", "cols": {
        "policy": T, "approval_rate": P, "loans": I, "default_rate": P, "funded_musd": D, "net_profit_musd": D,
        "net_return_pct": D, "net_profit_per_loan": D, "profit_vs_approve_all_musd": D}},
    "stress_projection": {"file": "t9_portfolio_stress.csv", "cols": {
        "book": T, "scenario": T, "funded_musd": D, "expected_default_rate": P, "expected_loss_musd": D,
        "expected_loss_pct": D, "net_profit_musd": D, "net_return_pct": D}},
    "crisis_vs_calm": {"file": "t10_crisis_vs_calm_by_band.csv", "cols": {
        "score_band": T, "crisis_loans": I, "crisis_default": P, "crisis_ci_low": P, "crisis_ci_high": P,
        "calm_loans": I, "calm_default": P, "multiplier": D, "crisis_return_pct": D, "calm_return_pct": D}},
    "occupation": {"file": "t11_occupation_vs_scorecard.csv", "cols": {
        "occupation": T, "loans": I, "actual_default": P, "predicted_default": P,
        "actual_minus_predicted_pts": D, "group_name": T}},
    "approval_funnel": {"file": "t12_approval_funnel.csv", "cols": {
        "year": I, "approved": I, "rejected": I, "applications": I, "approval_rate_pct": D}},
}
PERCENT_COLS: set = set()            # shares are typed with format via P above
SORT_BY: dict = {}
NO_SUMMARIZE = {"vintage_year", "term_months", "score", "rank", "months_on_book", "year"}

CUT = "[Cutoff Value]"
SE = "score_economics"
# (table, name, DAX, format, folder)
MEASURES = [
    ("portfolio", "Total Loans", "SUM ( portfolio[loans] )", "#,0", "Portfolio"),
    ("portfolio", "Total Funded ($bn)", "SUM ( portfolio[funded_usd] ) / 1000000000", "$#,0.0", "Portfolio"),
    # only loans that had time to finish (36-month, issued 2007-2015); recent years would show only early endings
    ("portfolio", "Default Rate (finished loans)",
     "CALCULATE (\n    DIVIDE ( SUM ( portfolio[defaults] ), SUM ( portfolio[finished_loans] ) ),\n"
     "    portfolio[term_months] = 36,\n    portfolio[vintage_year] <= 2015\n)", "0.0%", "Portfolio"),
    ("portfolio", "Avg Interest Rate",
     "DIVIDE ( SUMX ( portfolio, portfolio[avg_rate] * portfolio[loans] ), SUM ( portfolio[loans] ) ) / 100", "0.0%", "Portfolio"),
    ("approval_funnel", "Approval Rate", "DIVIDE ( SUM ( approval_funnel[approved] ), SUM ( approval_funnel[applications] ) )", "0.0%", ""),
    ("purpose_grade", "Grade Default Rate",
     "DIVIDE ( SUMX ( purpose_grade, purpose_grade[default_rate] * purpose_grade[loans] ), SUM ( purpose_grade[loans] ) )", "0.0%", ""),
    ("purpose_grade", "Grade Realised Return",
     "DIVIDE ( SUMX ( purpose_grade, purpose_grade[realised_return_pct] * purpose_grade[loans] ), SUM ( purpose_grade[loans] ) ) / 100",
     "0.0%", ""),
    ("by_state", "State Funded ($M)", "SUM ( by_state[funded_usd] ) / 1000000", "#,0", ""),
    # ---- the live cutoff
    ("Cutoff", "Cutoff Value", f"SELECTEDVALUE ( Cutoff[Value], {CUTOFF_DEFAULT} )", "0", ""),
    (SE, "Approved Loans",
     f"VAR c = {CUT}\nRETURN\n    CALCULATE ( SUM ( {SE}[loans] ), {SE}[score] >= c )", "#,0", "Cutoff"),
    (SE, "Approval Share", f"DIVIDE ( [Approved Loans], SUM ( {SE}[loans] ) )", "0.0%", "Cutoff"),
    (SE, "Approved Default Rate",
     f"VAR c = {CUT}\nRETURN\n    DIVIDE ( CALCULATE ( SUM ( {SE}[defaults] ), {SE}[score] >= c ), [Approved Loans] )",
     "0.0%", "Cutoff"),
    (SE, "Net Profit at Cutoff ($M)",
     f"VAR c = {CUT}\nRETURN\n    CALCULATE ( SUM ( {SE}[net_profit_usd] ), {SE}[score] >= c ) / 1000000", "$#,0.0", "Cutoff"),
    (SE, "Profit vs Approve-All ($M)",
     f"[Net Profit at Cutoff ($M)] - SUM ( {SE}[net_profit_usd] ) / 1000000", "+$#,0.0;-$#,0.0;$0.0", "Cutoff"),
    (SE, "Profit Approved ($M)",
     f"VAR c = {CUT}\nRETURN\n    IF ( MAX ( {SE}[score] ) >= c, SUM ( {SE}[net_profit_usd] ) / 1000000 )", "0.00", "Cutoff"),
    (SE, "Profit Declined ($M)",
     f"VAR c = {CUT}\nRETURN\n    IF ( MAX ( {SE}[score] ) < c, SUM ( {SE}[net_profit_usd] ) / 1000000 )", "0.00", "Cutoff"),
    # ---- other views
    ("decline_reasons", "Main Reason Declines",
     "CALCULATE ( SUM ( decline_reasons[declines] ), decline_reasons[rank] = 1 )", "#,0", ""),
    ("vintage_curves", "Cumulative Charged Off", "SUM ( vintage_curves[cum_default_pct] ) / 100", "0.0%", ""),
    ("crisis_vs_calm", "Calm Default Rate", "SUM ( crisis_vs_calm[calm_default] )", "0.0%", ""),
    ("crisis_vs_calm", "Crisis Default Rate", "SUM ( crisis_vs_calm[crisis_default] )", "0.0%", ""),
    ("stress_projection", "Projected Net Profit ($M)", "SUM ( stress_projection[net_profit_musd] )", "#,0", ""),
    ("occupation", "Default vs Prediction (pts)", "SUM ( occupation[actual_minus_predicted_pts] )", "+0.0;-0.0;0.0", ""),
    ("profit_curve", "Scorecard ($M)", "SUM ( profit_curve[scorecard_net_profit_musd] )", "0.0", ""),
    ("profit_curve", "Lending Club grade ($M)", "SUM ( profit_curve[lc_grade_net_profit_musd] )", "0.0", ""),
    ("profit_curve", "AI challenger ($M)", "SUM ( profit_curve[challenger_net_profit_musd] )", "0.0", ""),
]
RELATIONSHIPS: list = []             # summary tables for separate views: no joins needed


def m_partition(table: str, spec: dict) -> str:
    types = ", ".join(f'{{"{c}", {t[1]}}}' for c, t in spec["cols"].items())
    lines = [
        "let",
        f'    Source = Csv.Document(File.Contents(DataFolder & "{spec["file"]}"), '
        "[Delimiter = \",\", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),",
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")',
        "in",
        "    Typed",
    ]
    return "\n".join("\t\t\t\t" + l for l in lines)


def table_tmdl(name: str, spec: dict) -> str:
    out = [f"table {q(name)}", f"\tlineageTag: {tag('table', name)}"]
    if spec.get("date_table"):
        out.append("\tdataCategory: Time")
    out.append("")
    for tname, mname, dax, fmt, folder in MEASURES:
        if tname != name:
            continue
        if "\n" in dax:
            out.append(f"\tmeasure {q(mname)} =")
            out += ["\t\t\t" + l for l in dax.split("\n")]
        else:
            out.append(f"\tmeasure {q(mname)} = {dax}")
        out.append(f"\t\tformatString: {fmt}")
        if folder:
            out.append(f"\t\tdisplayFolder: {folder}")
        out += [f"\t\tlineageTag: {tag('measure', name, mname)}", ""]
    for col, (dtype, _, fmt) in spec["cols"].items():
        out.append(f"\tcolumn {q(col)}")
        out.append(f"\t\tdataType: {dtype}")
        if spec.get("date_table") and col == "date":
            out.append("\t\tisKey")
        if col in PERCENT_COLS:
            out.append("\t\tformatString: 0.0%")
        elif fmt:
            out.append(f"\t\tformatString: {fmt}")
        out.append(f"\t\tlineageTag: {tag('column', name, col)}")
        numeric = dtype in ("int64", "double")
        out.append(f"\t\tsummarizeBy: {'sum' if numeric and col not in NO_SUMMARIZE else 'none'}")
        out.append(f"\t\tsourceColumn: {col}")
        if (name, col) in SORT_BY:
            out.append(f"\t\tsortByColumn: {SORT_BY[(name, col)]}")
        if dtype == "dateTime":
            out += ["", "\t\tannotation UnderlyingDateTimeDataType = Date"]
        out.append("")
    out += [f"\tpartition {q(name)} = m", "\t\tmode: import", "\t\tsource =", m_partition(name, spec), "",
            "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)



def cutoff_table_tmdl() -> str:
    """What-if parameter: a calculated table of candidate cutoffs. A slicer on it drives every measure."""
    lines = ["table Cutoff", f"\tlineageTag: {tag('table', 'Cutoff')}", ""]
    for tname, mname, dax, fmt, folder in MEASURES:
        if tname == "Cutoff":
            lines += [f"\tmeasure {q(mname)} = {dax}", f"\t\tformatString: {fmt}",
                      f"\t\tlineageTag: {tag('measure', 'Cutoff', mname)}", ""]
    lines += ["\tcolumn Value", "\t\tdataType: int64", "\t\tformatString: 0",
              f"\t\tlineageTag: {tag('column', 'Cutoff', 'Value')}", "\t\tsummarizeBy: none",
              "\t\tisNameInferred", "\t\tsourceColumn: [Value]", "",
              "\tpartition Cutoff = calculated", "\t\tmode: import",
              f"\t\tsource = GENERATESERIES ( {CUTOFF_MIN}, {CUTOFF_MAX}, {CUTOFF_STEP} )", ""]
    return "\n".join(lines)


def build_semantic_model():
    d = SM / "definition"
    (d / "tables").mkdir(parents=True)
    write_json(SM / "definition.pbism", {
        "$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {}})
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1567\n\n")
    order = json.dumps(["DataFolder", *TABLES])
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects",
             "\t\treturnErrorValuesAsNull", "",
             f"annotation PBI_QueryOrder = {order}", "",
             "annotation __PBI_TimeIntelligenceEnabled = 0", ""]
    model += [f"ref table {q(t)}" for t in [*TABLES, "Cutoff"]] + [""]
    (d / "model.tmdl").write_text("\n".join(model))
    (d / "expressions.tmdl").write_text(
        f'expression DataFolder = "{DEFAULT_FOLDER}" meta [IsParameterQuery = true, Type = "Text", '
        f'IsParameterQueryRequired = true]\n\tlineageTag: {tag("expression", "DataFolder")}\n\n'
        "\tannotation PBI_ResultType = Text\n\n")
    for name, spec in TABLES.items():
        (d / "tables" / f"{name}.tmdl").write_text(table_tmdl(name, spec))
    (d / "tables" / "Cutoff.tmdl").write_text(cutoff_table_tmdl())


# ============================================================================
# REPORT (PBIR)
# ============================================================================
INK, INK2, ACCENT = "#0B0B0B", "#52514E", "#2A78D6"


def lit(v) -> dict:
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, (int, float)):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def color(hex_: str) -> dict:
    return {"solid": {"color": lit(hex_)}}


def col(entity: str, prop: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def meas(entity: str, prop: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field: dict, display: str | None = None) -> dict:
    kind = "Column" if "Column" in field else "Measure"
    ent, prop = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    p = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        p["displayName"] = display
    return p


class Page:
    def __init__(self, name: str, display: str):
        self.name, self.display, self.visuals = name, display, []

    def add(self, vid: str, x, y, w, h, visual: dict):
        self.visuals.append({
            "$schema": f"{SCHEMA}/item/report/definition/visualContainer/{V_VISUAL}/schema.json",
            "name": vid,
            "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "height": h, "width": w,
                         "tabOrder": len(self.visuals) * 1000},
            "visual": visual,
        })


def container(title: str | None, subtitle: str | None = None) -> dict:
    o = {"background": [{"properties": {"show": lit(True), "color": color("#FFFFFF")}}],
         "border": [{"properties": {"show": lit(True), "color": color("#E5E4DF"), "radius": lit(6)}}],
         "padding": [{"properties": {"top": lit(8), "bottom": lit(8), "left": lit(10), "right": lit(10)}}]}
    if title:
        o["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(INK),
                                      "fontSize": lit(12), "bold": lit(True)}}]
    else:
        o["title"] = [{"properties": {"show": lit(False)}}]
    if subtitle:
        o["subTitle"] = [{"properties": {"show": lit(True), "text": lit(subtitle), "fontColor": color(INK2),
                                         "fontSize": lit(9)}}]
    return o


def textbox(text: str, size: int = 20, bold: bool = True, ink: str = INK, sub: str | None = None) -> dict:
    paras = [{"textRuns": [{"value": text, "textStyle": {"fontWeight": "bold" if bold else "normal",
                                                          "fontSize": f"{size}pt", "color": ink}}]}]
    if sub:
        paras.append({"textRuns": [{"value": sub, "textStyle": {"fontSize": "10pt", "color": INK2}}]})
    return {"visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": paras}}]},
            "visualContainerObjects": {"background": [{"properties": {"show": lit(False)}}],
                                       "border": [{"properties": {"show": lit(False)}}]}}


def card(field: dict, label: str) -> dict:
    return {"visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(field, label)]}}},
            "objects": {"labels": [{"properties": {"fontSize": lit(26), "color": color(INK)}}],
                        "categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(10),
                                                           "color": color(INK2)}}]},
            "visualContainerObjects": container(None)}


def slicer(field: dict, title: str) -> dict:
    return {"visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj(field)]}}},
            "objects": {"data": [{"properties": {"mode": lit("Dropdown")}}],
                        "header": [{"properties": {"show": lit(True), "text": lit(title), "fontColor": color(INK2)}}]},
            "visualContainerObjects": {"title": [{"properties": {"show": lit(False)}}],
                                       "background": [{"properties": {"show": lit(False)}}]}}


def bar(category: dict, value: dict, title: str, sub: str | None = None, desc: bool = True,
        color_hex: str = ACCENT, value_label: str | None = None) -> dict:
    return {"visualType": "clusteredBarChart",
            "query": {"queryState": {"Category": {"projections": [proj(category)]},
                                     "Y": {"projections": [proj(value, value_label)]}},
                      "sortDefinition": {"sort": [{"field": value, "direction": "Descending" if desc else "Ascending"}],
                                         "isDefaultSort": False}},
            "objects": {"dataPoint": [{"properties": {"fill": color(color_hex)}}],
                        "labels": [{"properties": {"show": lit(True), "color": color(INK2)}}],
                        "valueAxis": [{"properties": {"show": lit(False)}}],
                        "categoryAxis": [{"properties": {"showAxisTitle": lit(False)}}]},
            "visualContainerObjects": container(title, sub)}


def line(category: dict, values: list[tuple[dict, str]], title: str, sub: str | None = None,
         series: dict | None = None) -> dict:
    qs = {"Category": {"projections": [proj(category)]},
          "Y": {"projections": [proj(v, label) for v, label in values]}}
    if series:
        qs["Series"] = {"projections": [proj(series)]}
    return {"visualType": "lineChart",
            "query": {"queryState": qs},
            "objects": {"lineStyles": [{"properties": {"strokeWidth": lit(2)}}],
                        "categoryAxis": [{"properties": {"showAxisTitle": lit(False)}}],
                        "valueAxis": [{"properties": {"showAxisTitle": lit(False)}}],
                        "legend": [{"properties": {"show": lit(len(values) > 1 or series is not None),
                                                   "position": lit("Top")}}]},
            "visualContainerObjects": container(title, sub)}


def table(fields: list[tuple[dict, str]], title: str, sub: str | None = None,
          sort: dict | None = None) -> dict:
    v = {"visualType": "tableEx",
         "query": {"queryState": {"Values": {"projections": [proj(f, label) for f, label in fields]}}},
         "objects": {"columnHeaders": [{"properties": {"bold": lit(True), "fontColor": color(INK)}}],
                     "values": [{"properties": {"wordWrap": lit(True)}}]},
         "visualContainerObjects": container(title, sub)}
    if sort:
        v["query"]["sortDefinition"] = {"sort": [{"field": sort, "direction": "Descending"}], "isDefaultSort": False}
    return v


def matrix(rows: dict, cols: dict, value: dict, title: str, sub: str | None = None) -> dict:
    return {"visualType": "pivotTable",
            "query": {"queryState": {"Rows": {"projections": [proj(rows)]},
                                     "Columns": {"projections": [proj(cols)]},
                                     "Values": {"projections": [proj(value)]}}},
            "objects": {"columnHeaders": [{"properties": {"bold": lit(True)}}],
                        "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}]},
            "visualContainerObjects": container(title, sub)}



def column(category: dict, values: list[tuple[dict, str]], title: str, sub: str | None = None,
           series: dict | None = None, stacked: bool = False, labels: bool = True) -> dict:
    """Vertical columns: several measures side by side, or one measure split by a series column."""
    qs = {"Category": {"projections": [proj(category)]},
          "Y": {"projections": [proj(v, lab) for v, lab in values]}}
    if series:
        qs["Series"] = {"projections": [proj(series)]}
    return {"visualType": "columnChart" if stacked else "clusteredColumnChart",
            "query": {"queryState": qs},
            "objects": {"labels": [{"properties": {"show": lit(labels), "color": color(INK2)}}],
                        "categoryAxis": [{"properties": {"showAxisTitle": lit(False)}}],
                        "valueAxis": [{"properties": {"showAxisTitle": lit(False)}}],
                        "legend": [{"properties": {"show": lit(len(values) > 1 or series is not None),
                                                   "position": lit("Top")}}]},
            "visualContainerObjects": container(title, sub)}


def single_slicer(field: dict, title: str) -> dict:
    s = slicer(field, title)
    s["objects"]["selection"] = [{"properties": {"singleSelect": lit(True), "strictSingleSelect": lit(True)}}]
    return s


FOOT = "Lending Club public data, 2007-2018. Net profit = repaid - lent - 5% funding & servicing cost."


def build_pages() -> list[Page]:
    # ---------------- Page 1: Portfolio ----------------
    p1 = Page("portfolio", "1 · Portfolio")
    p1.add("pf_title", 16, 8, 1248, 56, textbox(
        "2.26M loans, a 7.6% approval rate, and a lender that got stricter", 20, sub=FOOT))
    kpis = [(meas("portfolio", "Total Loans"), "Loans issued 2007-2018"),
            (meas("portfolio", "Total Funded ($bn)"), "Amount lent"),
            (meas("approval_funnel", "Approval Rate"), "Applications approved"),
            (meas("portfolio", "Default Rate (finished loans)"), "Default rate (36-month loans, 2007-15)")]
    for i, (m, lab) in enumerate(kpis):
        p1.add(f"pf_kpi{i}", 16 + i * 312, 72, 300, 92, card(m, lab))
    p1.add("pf_funnel", 16, 176, 404, 260, line(
        col("approval_funnel", "year"), [(meas("approval_funnel", "Approval Rate"), "Approval rate")],
        "Approval rate by year", "Fell from 15% (2013) to 5% (2018)"))
    p1.add("pf_volume", 436, 176, 828, 260, column(
        col("portfolio", "vintage_year"), [(meas("portfolio", "Total Funded ($bn)"), "Funded ($bn)")],
        "Amount lent by year and grade", "Stacked by Lending Club grade A-G",
        series=col("portfolio", "grade"), stacked=True, labels=False))
    p1.add("pf_grade_def", 16, 448, 404, 256, column(
        col("purpose_grade", "grade"), [(meas("purpose_grade", "Grade Default Rate"), "Default rate")],
        "Default rate by grade", "Finished 36-month loans, 2007-2015"))
    p1.add("pf_grade_ret", 436, 448, 404, 256, column(
        col("purpose_grade", "grade"), [(meas("purpose_grade", "Grade Realised Return"), "Realised return")],
        "Realised return by grade (before costs)", "Grade G charged 23.9% but returned about 3.5%"))
    p1.add("pf_states", 856, 448, 408, 256, bar(
        col("by_state", "addr_state"), meas("by_state", "State Funded ($M)"),
        "Where the money went ($M)", "Concentration risk; state is never a scoring input", value_label="$M lent"))

    # ---------------- Page 2: Risk & recession ----------------
    p2 = Page("risk", "2 · Risk & Recession")
    p2.add("rk_title", 16, 8, 1248, 56, textbox(
        "Same score, worse economy: defaults ×1.47 in the 2008 crisis", 20, sub=FOOT))
    p2.add("rk_band", 16, 72, 620, 310, column(
        col("crisis_vs_calm", "score_band"),
        [(meas("crisis_vs_calm", "Calm Default Rate"), "Calm years 2010-12"),
         (meas("crisis_vs_calm", "Crisis Default Rate"), "Crisis 2007-08")],
        "Default rate by score band: crisis vs calm", "Scorecard never saw these loans; same score, higher default"))
    p2.add("rk_stress", 652, 72, 612, 310, column(
        col("stress_projection", "book"), [(meas("stress_projection", "Projected Net Profit ($M)"), "Net profit ($M)")],
        "If 2008 happened again: projected net profit ($M)", "2015 book, decision-time (2014) economics",
        series=col("stress_projection", "scenario")))
    p2.add("rk_vintage", 16, 394, 620, 310, line(
        col("vintage_curves", "months_on_book"), [(meas("vintage_curves", "Cumulative Charged Off"), "Charged off")],
        "Vintage curves: cumulative % charged off", "2016-2017 loans went bad faster at the same age",
        series=col("vintage_curves", "vintage_year")))
    p2.add("rk_occ", 652, 394, 612, 310, bar(
        col("occupation", "group_name"), meas("occupation", "Default vs Prediction (pts)"),
        "Occupation signal the scorecard misses", "Actual default minus scorecard prediction (points), from AI-grouped job titles",
        value_label="points"))

    # ---------------- Page 3: Approval strategy ----------------
    p3 = Page("strategy", "3 · Approval Strategy")
    p3.add("st_title", 16, 8, 960, 56, textbox(
        "Approving 25% fewer loans earns more. Pick a cutoff and see why.", 20, sub=FOOT))
    p3.add("st_cutoff", 992, 8, 272, 56, single_slicer(col("Cutoff", "Value"), f"Approval cutoff (default {CUTOFF_DEFAULT})"))
    k = [(meas(SE, "Approval Share"), "Applicants approved (2015)"),
         (meas(SE, "Approved Default Rate"), "Default rate of approved"),
         (meas(SE, "Net Profit at Cutoff ($M)"), "Net profit"),
         (meas(SE, "Profit vs Approve-All ($M)"), "vs approving everyone")]
    for i, (m, lab) in enumerate(k):
        p3.add(f"st_kpi{i}", 16 + i * 312, 72, 300, 92, card(m, lab))
    p3.add("st_score", 16, 176, 828, 270, column(
        col(SE, "score"), [(meas(SE, "Profit Approved ($M)"), "Approved"), (meas(SE, "Profit Declined ($M)"), "Declined")],
        "Net profit of 2015 loans at each score ($M)", "Lowest scores lose money; the cutoff decides which bars you keep",
        stacked=True, labels=False))
    p3.add("st_reasons", 860, 176, 404, 270, bar(
        col("decline_reasons", "reason"), meas("decline_reasons", "Main Reason Declines"),
        "Top reason given to declined applicants", "Reason code 1, at the recession-aware cutoff", value_label="declines"))
    p3.add("st_curve", 16, 458, 620, 246, line(
        col("profit_curve", "approval_rate"),
        [(meas("profit_curve", "Scorecard ($M)"), "Scorecard"), (meas("profit_curve", "Lending Club grade ($M)"), "Lending Club grade"),
         (meas("profit_curve", "AI challenger ($M)"), "AI challenger")],
        "Net profit by approval rate ($M)", "Each ranking approves its safest applicants first"))
    p3.add("st_policies", 652, 458, 612, 246, table(
        [(col("policies", "policy"), "Policy"), (col("policies", "approval_rate"), "Approved"),
         (col("policies", "default_rate"), "Default rate"), (col("policies", "net_profit_musd"), "Net profit ($M)")],
        "Four policies on the same 2015 applicants", "AI challenger earns most; the lender's grade avoids most defaults"))
    return [p1, p2, p3]


def build_report():
    d = RP / "definition"
    (d / "pages").mkdir(parents=True)
    write_json(RP / "definition.pbir", {
        "$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(d / "version.json", {
        "$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    theme = "LendSmartTheme.json"
    write_json(d / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/{V_REPORT}/schema.json",
        "themeCollection": {"customTheme": {
            "name": theme, "type": "RegisteredResources",
            "reportVersionAtImport": {"visual": V_VISUAL, "page": V_PAGE, "report": V_REPORT}}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": theme, "path": theme, "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}})
    res = RP / "StaticResources" / "RegisteredResources"
    res.mkdir(parents=True)
    write_json(res / theme, {
        "name": "LendSmart",
        "dataColors": ["#2A78D6", "#EB6834", "#1BAF7A", "#EDA100", "#E87BA4", "#008300", "#6250D6", "#E34948"],
        "foreground": INK, "background": "#FFFFFF", "tableAccent": ACCENT,
        "good": "#0CA30C", "neutral": "#EDA100", "bad": "#E34948",
        "visualStyles": {"page": {"*": {"background": [{"color": {"solid": {"color": "#F4F4F2"}},
                                                        "transparency": 0}]}}}})
    pages = build_pages()
    write_json(d / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})
    for p in pages:
        pd_ = d / "pages" / p.name
        write_json(pd_ / "page.json", {
            "$schema": f"{SCHEMA}/item/report/definition/page/{V_PAGE}/schema.json",
            "name": p.name, "displayName": p.display, "displayOption": "FitToPage", "height": 720, "width": 1280})
        for v in p.visuals:
            write_json(pd_ / "visuals" / v["name"] / "visual.json", v)


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def main():
    for p in (SM, RP):
        if p.exists():
            shutil.rmtree(p)
    build_semantic_model()
    build_report()
    write_json(HERE / f"{NAME}.pbip", {
        "$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
    (HERE / ".gitignore").write_text("# Power BI Desktop local caches\n**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    n = sum(1 for _ in HERE.rglob("*") if _.is_file())
    print(f"PBIP written to {HERE} ({n} files)")


if __name__ == "__main__":
    main()
