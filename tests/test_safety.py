"""Hostile-input tests: formula hiding, size limit, report layout, and a property test over random text."""
import csv
import io

import pandas as pd
from hypothesis import given, settings, strategies as st
from typer.testing import CliRunner

from csv_doctor.analyze import analyze
from csv_doctor.clean import clean, escape_formula
from csv_doctor.cli import app
from csv_doctor.report import profile_markdown

runner = CliRunner()


def test_escape_formula_sees_through_leading_control_characters():
    for v in ["\t=1+1", "\r=1+1", "\n@SUM(A1)", "\x00=1", "\t\r+cmd"]:
        assert escape_formula(v) == "'" + v
    assert escape_formula("\t-5") == "\t-5"  # still a number
    assert escape_formula("\tplain") == "\tplain"


def test_log_old_value_cannot_hold_hidden_formula(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text('a\n"\t=cmd|x"\n', encoding="utf-8")
    out = tmp_path / "out.csv"
    r = runner.invoke(app, ["clean", str(src), "-o", str(out)])
    assert r.exit_code == 0, r.output
    for f in (out, tmp_path / "out.changes.csv"):
        for row in csv.reader(io.StringIO(f.read_text(encoding="utf-8"))):
            assert not any(c.lstrip("\t\r\n\x00").startswith("=") for c in row), (f, row)


def test_oversize_input_is_refused_with_exit_2(tmp_path):
    src = tmp_path / "big.csv"
    src.write_text("a\n" + "x\n" * 700_000, encoding="utf-8")  # about 1.3 MB
    r = runner.invoke(app, ["profile", str(src), "--max-mb", "1"])
    assert r.exit_code == 2
    assert "--max-mb" in r.output
    assert runner.invoke(app, ["profile", str(src), "--max-mb", "5"]).exit_code == 0


def test_line_break_in_header_does_not_split_report_table():
    df = pd.DataFrame({"a\nb": ["1"], "c|d": ["2"]}, dtype=str)
    md = profile_markdown(analyze(df, True), "x.csv")
    for line in md.splitlines():
        assert not line.startswith("b`")


cell = st.text(
    alphabet=st.characters(exclude_categories=["Cs"], exclude_characters="\x00"), max_size=12
)


@settings(max_examples=150, deadline=None)
@given(st.lists(st.lists(cell, min_size=3, max_size=3), min_size=1, max_size=8))
def test_clean_never_crashes_never_leaves_formulas_and_is_stable(rows):
    df = pd.DataFrame(rows, columns=["a", "b", "c"], dtype=str)
    out, log = clean(df)
    assert list(out.columns) == ["a", "b", "c"]
    for v in out.to_numpy().ravel():
        assert escape_formula(v) == v
    again, _ = clean(out)
    assert again.equals(out)
    assert profile_markdown(analyze(df, True), "f.csv")
