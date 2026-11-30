import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from clean import emp_years, month, months_between  # noqa: E402
from run_queries import parse_queries  # noqa: E402


def test_emp_years():
    s = pd.Series(["10+ years", "< 1 year", "3 years", "n/a", None])
    out = emp_years(s).tolist()
    assert out[:3] == [10, 0.5, 3] and pd.isna(out[3]) and pd.isna(out[4])


def test_month_and_age():
    a, b = month(pd.Series(["Dec-2015"])), month(pd.Series(["Mar-2017"]))
    assert a.iloc[0] == pd.Timestamp("2015-12-01")
    assert months_between(a, b).iloc[0] == 15


def test_every_query_is_named():
    blocks = parse_queries((Path(__file__).resolve().parents[1] / "sql" / "queries.sql").read_text())
    assert len(blocks) >= 12
    assert all(sql.strip().upper().startswith(("SELECT", "WITH")) for _, _, sql in blocks)
