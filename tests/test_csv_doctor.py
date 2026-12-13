from pathlib import Path

import pandas as pd
from typer.testing import CliRunner

from csv_doctor.analyze import analyze, parse_date
from csv_doctor.clean import clean
from csv_doctor.cli import app

SAMPLE = Path(__file__).parent.parent / "examples" / "messy_orders_synthetic.csv"
runner = CliRunner()


def frame(**cols):
    return pd.DataFrame(cols, dtype=str)


def test_parse_date_formats():
    assert parse_date("2024-02-05", dayfirst=True) == "2024-02-05"  # ISO is never day-first
    assert parse_date("05/02/2024", dayfirst=True) == "2024-02-05"
    assert parse_date("05/02/2024", dayfirst=False) == "2024-05-02"
    assert parse_date("Jan 20 2024", dayfirst=True) == "2024-01-20"
    assert parse_date("2024-02-30", dayfirst=True) is None
    assert parse_date("hello", dayfirst=True) is None


def test_analyze_finds_each_problem():
    df = frame(
        city=["Sydney", "sydney", " Perth", "N/A", "Sydney", "Sydney"],
        n=["1", "2", "3", "4", "abc", "5"],
        d=["2024-01-01", "01/02/2024", "x", "2024-01-04", "2024-01-05", "2024-01-06"],
    )
    c = analyze(df).counts()
    assert c["missing values"] == 1
    assert c["inconsistent casing cells"] == 1
    assert c["extra whitespace cells"] == 1
    assert c["mixed-type values"] == 1
    assert c["bad dates"] == 1


def test_outlier_flagged_not_changed():
    vals = [str(x) for x in [10, 11, 12, 13, 14, 15, 16, 17, 18, 5000]]
    df = frame(v=vals)
    assert analyze(df).counts()["outliers (flagged only)"] == 1
    cleaned, log = clean(df)
    assert cleaned["v"].tolist() == vals
    assert log.empty


def test_clean_fixes_and_logs_everything():
    df = frame(a=["x ", "X", "x", "NA"], b=["1", "2", "3", "4"])
    cleaned, log = clean(df)
    assert cleaned["a"].tolist() == ["x", "x", "x", ""]  # one spelling wins; "NA" becomes empty
    assert set(log["step"]) <= {"trim_whitespace", "fix_case", "missing_value", "drop_duplicate"}
    assert (log["step"] == "missing_value").sum() == 1
    assert len(df) - len(cleaned) == (log["step"] == "drop_duplicate").sum()


def test_clean_is_idempotent():
    df = pd.read_csv(SAMPLE, dtype=str, keep_default_na=False)
    once, log1 = clean(df)
    twice, log2 = clean(once)
    assert not log1.empty
    assert log2.empty
    assert once.equals(twice)


def test_cli_never_touches_input(tmp_path):
    src = tmp_path / "data.csv"
    src.write_bytes(SAMPLE.read_bytes())
    before = src.read_bytes()
    out = tmp_path / "clean.csv"
    r = runner.invoke(app, ["clean", str(src), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert src.read_bytes() == before
    assert out.exists() and out.with_suffix(".changes.csv").exists() and out.with_suffix(".report.md").exists()


def test_cli_refuses_to_overwrite_input(tmp_path):
    src = tmp_path / "data.csv"
    src.write_bytes(SAMPLE.read_bytes())
    before = src.read_bytes()
    r = runner.invoke(app, ["clean", str(src), "-o", str(src)])
    assert r.exit_code == 2
    assert src.read_bytes() == before
    r = runner.invoke(app, ["profile", str(src), "-o", str(src)])
    assert r.exit_code == 2
    assert src.read_bytes() == before


def test_cli_profile_prints_report():
    r = runner.invoke(app, ["profile", str(SAMPLE)])
    assert r.exit_code == 0
    assert "Issue counts" in r.output and "bad dates" in r.output


def test_cli_empty_file(tmp_path):
    p = tmp_path / "e.csv"
    p.write_text("")
    assert runner.invoke(app, ["profile", str(p)]).exit_code == 2


def test_word_like_date_in_name_is_not_a_date_column():
    # "candidate" contains "date" but is not a date; 2 of 10 values look like dates
    vals = ["2024-01-01", "2024-01-02"] + ["Ann", "Bo", "Cy", "Di", "Ed", "Flo", "Gus", "Hal"]
    for name in ["candidate", "update", "validate"]:
        c = analyze(frame(**{name: vals})).columns[0]
        assert c.facts.kind == "text"
    cleaned, log = clean(frame(candidate=vals))
    assert cleaned["candidate"].tolist() == vals and log.empty
    assert analyze(frame(order_date=vals)).columns[0].facts.kind == "text"  # 20% is below the 30% bar
    assert analyze(frame(startDate=["2024-01-01", "2024-01-02", "2024-01-03", "Ann", "Bo", "Cy", "Di", "Ed"])).columns[0].facts.kind == "date"


def test_id_like_columns_get_no_outlier_flags():
    spread = [str(x) for x in [1, 2, 3, 4, 5, 6, 7, 8, 9, 5000]]
    assert analyze(frame(score=spread)).counts()["outliers (flagged only)"] == 1
    assert analyze(frame(user_id=spread)).counts()["outliers (flagged only)"] == 0
    zeros = ["007", "012", "013", "014", "015", "016", "017", "018", "019", "9999"]
    assert analyze(frame(code=zeros)).counts()["outliers (flagged only)"] == 0
    seq = [str(x) for x in range(1000, 1010)]
    assert analyze(frame(n=seq)).counts()["outliers (flagged only)"] == 0


def test_formula_cells_are_escaped_but_numbers_are_not():
    df = frame(note=["=1+1", "+cmd", "@SUM(A1)", "-hello", "fine"], amt=["-5", "3", "4", "5", "6"])
    cleaned, log = clean(df)
    assert cleaned["note"].tolist() == ["'=1+1", "'+cmd", "'@SUM(A1)", "'-hello", "fine"]
    assert cleaned["amt"].tolist() == ["-5", "3", "4", "5", "6"]
    assert (log["step"] == "escape_formula").sum() == 4
    raw, raw_log = clean(df, safe=False)
    assert raw["note"].tolist()[0] == "=1+1" and raw_log.empty


def test_cli_output_names_for_odd_paths(tmp_path):
    src = tmp_path / "data.csv"
    src.write_bytes(SAMPLE.read_bytes())
    r = runner.invoke(app, ["clean", str(src), "-o", str(tmp_path / "v1.2.csv")])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "v1.2.changes.csv").exists() and (tmp_path / "v1.2.report.md").exists()
    r = runner.invoke(app, ["clean", str(src), "-o", str(tmp_path / "result")])  # no extension
    assert r.exit_code == 0, r.output
    assert (tmp_path / "result").is_file() and (tmp_path / "result.changes.csv").is_file()


def test_change_log_file_does_not_hold_live_formulas(tmp_path):
    src = tmp_path / "f.csv"
    src.write_text("a,b\n=1+1,x\n", encoding="utf-8")
    assert runner.invoke(app, ["clean", str(src), "-o", str(tmp_path / "o.csv")]).exit_code == 0
    lines = (tmp_path / "o.changes.csv").read_text(encoding="utf-8").splitlines()
    assert lines[1] == "1,a,escape_formula,'=1+1,'=1+1"


def test_renamed_headers_are_reported(tmp_path):
    src = tmp_path / "h.csv"
    src.write_text("a,a,\n1,2,3\n", encoding="utf-8")
    r = runner.invoke(app, ["profile", str(src)])
    assert r.exit_code == 0
    assert "'a' was renamed to 'a.1'" in r.output and "was renamed to 'Unnamed: 2'" in r.output


def test_version_flag():
    r = runner.invoke(app, ["--version"])
    assert r.exit_code == 0 and r.output.startswith("csv-doctor 0.")


def test_safe_escapes_headers_and_log_column(tmp_path):
    src = tmp_path / "h.csv"
    src.write_text("=cmd|calc,b\n x ,y\n", encoding="utf-8")
    out = tmp_path / "o.csv"
    assert runner.invoke(app, ["clean", str(src), "-o", str(out)]).exit_code == 0
    assert out.read_text(encoding="utf-8").splitlines()[0] == "'=cmd|calc,b"
    assert "'=cmd|calc" in (tmp_path / "o.changes.csv").read_text(encoding="utf-8")
    assert ",=cmd" not in (tmp_path / "o.changes.csv").read_text(encoding="utf-8")
    out2 = tmp_path / "n.csv"
    assert runner.invoke(app, ["clean", str(src), "-o", str(out2), "--no-safe"]).exit_code == 0
    assert out2.read_text(encoding="utf-8").splitlines()[0] == "=cmd|calc,b"


def test_extra_field_in_every_row_keeps_data_aligned(tmp_path):
    src = tmp_path / "x.csv"
    src.write_text("a,b\n1,2,3\n4,5,6\n", encoding="utf-8")
    out = tmp_path / "o.csv"
    r = runner.invoke(app, ["clean", str(src), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "more fields than the header" in r.output
    assert out.read_text(encoding="utf-8").splitlines() == ["a,b,extra_field", "1,2,3", "4,5,6"]


def test_two_extra_fields_keep_data_aligned(tmp_path):
    src = tmp_path / "x.csv"
    src.write_text("a,b\n1,2,3,4\n5,6,7,8\n", encoding="utf-8")
    out = tmp_path / "o.csv"
    r = runner.invoke(app, ["clean", str(src), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "more fields than the header" in r.output
    assert out.read_text(encoding="utf-8").splitlines() == ["a,b,extra_field,extra_field_2", "1,2,3,4", "5,6,7,8"]


def test_version_strings_are_not_dates():
    assert parse_date("1.2.3", dayfirst=True) is None
    assert parse_date("1.10.0", dayfirst=True) is None
    assert parse_date("05/02/24", dayfirst=True) == "2024-02-05"
    df = frame(v=["1.2.3", "1.10.0", "2.0.1", "3.1.4"])
    cleaned, log = clean(df)
    assert cleaned["v"].tolist() == df["v"].tolist() and log.empty


def test_dotted_two_digit_year_dates_still_parse():
    assert parse_date("15.01.24", dayfirst=True) == "2024-01-15"
    assert parse_date("31.12.23", dayfirst=True) == "2023-12-31"
    assert parse_date("1.2.3", dayfirst=True) is None
    assert parse_date("1.10.12", dayfirst=True) is None
    assert parse_date("32.01.24", dayfirst=True) is None
    assert parse_date("15.13.24", dayfirst=True) is None


def test_unwritable_output_exits_2_without_traceback(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("a,b\n1,2\n", encoding="utf-8")
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")  # a file, so a folder cannot be made under it
    for args in (["clean", str(src), "-o", str(blocker / "out.csv")],
                 ["profile", str(src), "-o", str(blocker / "r.md")]):
        r = CliRunner().invoke(app, args)
        assert r.exit_code == 2 and "Cannot write" in r.output
        assert not isinstance(r.exception, OSError)


def test_scientific_notation_is_a_number():
    vals = ["1e5", "2.5E-3", "-4e+2", "12", "3.5", "abc"]
    df = frame(v=vals)
    facts = analyze(df).columns[0].facts
    assert facts.kind == "numeric"
    assert facts.conflicts == [(5, "abc")]
    cleaned, log = clean(df)
    assert cleaned["v"].tolist() == ["1e5", "2.5E-3", "-4e+2", "12", "3.5", ""]
    assert log["step"].tolist() == ["bad_number"]
    assert clean(frame(t=["-1e5"]))[0]["t"].tolist() == ["-1e5"]  # a number, so not escaped as a formula


def test_timestamps_keep_their_time():
    assert parse_date("2024-01-15T10:30:00Z", dayfirst=True) == "2024-01-15T10:30:00Z"
    assert parse_date("15/01/2024 10:30", dayfirst=True) == "2024-01-15 10:30"
    assert parse_date("1/15/2024 9:30 AM", dayfirst=False) == "2024-01-15 9:30 AM"
    assert parse_date("2024-01-15 25:00", dayfirst=True) is None  # no hour 25
    assert parse_date("2024-02-30 10:00", dayfirst=True) is None  # no Feb 30
    df = frame(created_at=["2024-01-15 10:30", "16/01/2024 08:00:05", "2024-01-17T23:59:59+10:00", "2024-02-30 10:00"])
    out, log = clean(df)
    assert out["created_at"].tolist() == ["2024-01-15 10:30", "2024-01-16 08:00:05", "2024-01-17T23:59:59+10:00", ""]
    assert log["step"].tolist() == ["fix_date", "bad_date"]


DUPES = "id,d,f\n1,03/04/2024,=SUM(A1)\n1,03/04/2024,=SUM(A1)\n2,05/06/2024,x\n"


def _clean_cli(tmp_path, text, *args):
    src = tmp_path / "in.csv"
    src.write_text(text, encoding="utf-8")
    out = tmp_path / "out.csv"
    r = runner.invoke(app, ["clean", str(src), "-o", str(out), *args])
    assert r.exit_code == 0, r.output
    return out.read_text(encoding="utf-8"), pd.read_csv(tmp_path / "out.changes.csv", dtype=str, keep_default_na=False)


def test_exact_duplicate_dropped_and_logged(tmp_path):
    out, log = _clean_cli(tmp_path, DUPES)
    assert out.splitlines()[1:] == ["1,2024-04-03,'=SUM(A1)", "2,2024-06-05,x"]  # first copy kept
    dropped = log[log["step"] == "drop_duplicate"]
    assert dropped[["row", "new"]].values.tolist() == [["2", "same as row 1"]]


def test_monthfirst_reads_ambiguous_dates_month_first(tmp_path):
    out, _ = _clean_cli(tmp_path, DUPES, "--monthfirst")
    assert [line.split(",")[1] for line in out.splitlines()[1:]] == ["2024-03-04", "2024-05-06"]


def test_no_safe_leaves_formulas_as_written(tmp_path):
    out, log = _clean_cli(tmp_path, DUPES, "--no-safe")
    assert out.splitlines()[1] == "1,2024-04-03,=SUM(A1)"
    assert "escape_formula" not in set(log["step"])


def test_non_utf8_input_exits_2_with_message(tmp_path):
    src = tmp_path / "latin1.csv"
    src.write_bytes("name,city\nJos\xe9,Paris\n".encode("latin-1"))
    r = runner.invoke(app, ["profile", str(src)])
    assert r.exit_code == 2
    assert "Cannot read" in r.output and "utf-8" in r.output
    assert "Traceback" not in r.output


def test_header_only_file_gives_empty_clean_output(tmp_path):
    out, log = _clean_cli(tmp_path, "a,b\n")
    assert out == "a,b\n"
    assert log.empty
    r = runner.invoke(app, ["profile", str(tmp_path / "in.csv")])
    assert r.exit_code == 0, r.output
    assert "0 rows, 2 columns." in r.output


def test_extra_field_name_already_in_header_is_skipped(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("a,extra_field,extra_field_2\n1,2,3,4,5\n6,7,8,9,10\n", encoding="utf-8")
    out = tmp_path / "out.csv"
    r = CliRunner().invoke(app, ["clean", str(src), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert out.read_text(encoding="utf-8").splitlines()[0] == "a,extra_field,extra_field_2,extra_field_3,extra_field_4"
    assert out.read_text(encoding="utf-8").splitlines()[1:] == ["1,2,3,4,5", "6,7,8,9,10"]


def test_one_extra_field_after_header_named_extra_field(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("a,extra_field\n1,2,3\n", encoding="utf-8")
    out = tmp_path / "out.csv"
    r = CliRunner().invoke(app, ["clean", str(src), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "kept as 'extra_field_2'" in r.output
    assert out.read_text(encoding="utf-8").splitlines() == ["a,extra_field,extra_field_2", "1,2,3"]
