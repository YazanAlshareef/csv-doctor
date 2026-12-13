# Improvement log

## 2026-11-15, cycle 1

Baseline: 16 tests pass on main (1582e2f), run with the project's `.venv` python. No linter or type checker is configured.

### Done this cycle (branches awaiting review, not merged)

Every branch below changes behaviour.

| Item | Branch | Commit | Result |
|---|---|---|---|
| Rows longer than the header lost alignment. Extra fields are now kept and named `extra_field`, `extra_field_2`, and so on. On main, rows with two extra fields were silently misaligned. Rows of mixed length still exit 2 with a clear message, same as main. | fix/extra-field-columns | 91f2803 | 18 tests pass |
| Version numbers were read as dates. A dotted `dd.mm.yy` with a valid day and month still parses as a date. Versions like `1.2.3` and `1.10.0` stay text. `1.2.24` is now text. `10.12.24` would still read as a date. | fix/version-not-date | 604735f | 18 tests pass |
| Header names were not escaped under `--safe`. Now the cleaned file and the change log escape them, and the markdown report shows the escaped names. | fix/escape-header-log | 73e3bc5 | 17 tests pass |

Each branch holds one commit on top of main. The test counts are per branch, not combined.

### Known limit

A header already named `extra_field` would collide with the new names. Fixed 2026-12-13: on main before this, such a file crashed `clean` with a traceback (exit 1); now names already in the header are skipped (`extra_field_2`, `extra_field_3`, ...).

### Backlog, top 5 not yet done

1. Timestamps in a date column are blanked as bad dates (src/csv_doctor/analyze.py:15-19, :61-62, src/csv_doctor/clean.py:42-44). Effort M, risk medium. Touches the same lines as the version fix, so do it after that branch lands. Done 2026-12-12: a valid time of day after the date is kept (`15/01/2024 10:30` -> `2024-01-15 10:30`); an impossible time (25:00) is still a bad date.
2. Scientific notation is not read as a number, so cells like `1e5` are emptied (src/csv_doctor/analyze.py:14). Effort S for the exponent, M for separators. Risk low. Done 2026-12-12 for the exponent (`1e5`, `2.5E-3`); thousands separators are still not read.
3. Output write errors give a raw traceback and exit 1 (src/csv_doctor/cli.py:107-113 and :57-59, other read errors use exit 2 at :34-37). Effort S, risk low. Done: test_unwritable_output_exits_2_without_traceback.
4. Missing tests for duplicates, `--monthfirst`, `--no-safe`, non-UTF-8 input, header-only files and more (tests/test_csv_doctor.py:27-38, :50-56, :59-65). Effort M, risk low. Done 2026-12-12: 5 CLI tests (exact duplicate dropped and logged, --monthfirst, --no-safe, Latin-1 input exits 2, header-only file).
5. Type and lint problems, and no lint or type step (src/csv_doctor/report.py:67, src/csv_doctor/cli.py:16, :64, :36, :53). Found by reading, not by running a linter. Effort S, risk low. Lint done 2026-12-10: ruff runs in CI. Type check done 2026-12-12: mypy 2.3.1 with pandas-stubs runs in CI on Python 3.12 (config in pyproject.toml); the report.py:67 case (bounds may be None) is now checked, the cli.py lines pass.

### Diagrams

Diagrams live on the `docs/diagrams` branch, in `docs/diagrams/` (column-logic.md, components.md, sequences.md). They are not on main.

### Lessons

- Run the tests with the project's `.venv` python. The system python has neither typer nor the package, so collection fails there.
- The date fix is a rule, not a full answer. `10.12.24` is ambiguous and still reads as a date.
- Fixing extra fields by naming them adds a naming rule, and that rule can collide with a real header.

### Not verified

- Linting and type checks (no tools configured).
- Behaviour on real exports beyond the sample files and the test cases.

### Status

All branches are local. Nothing is pushed or merged. They await the owner's approval.

## 2026-12-13, status update

The "Status" and "Not verified" lines above are out of date. Checked against main (9d2723f):

- The cycle-1 branches are merged: extra-field columns (ec1cc88), version numbers not read as dates (089f794), header escaping under `--safe` (f66c80b) and the exit 2 on write errors (2153859).
- Backlog items 1, 3, 4 and 5 are done (pull requests #1, #5 to #8). Item 2 is done for exponents only: thousands separators such as `1,234` are still not read as numbers.
- The known limit (a header already named `extra_field`) is fixed in pull request #9.
- Lint and type checks run in CI: ruff, and mypy on Python 3.12.
- 41 tests pass on main.
- The diagrams are on main in docs/diagrams/ and linked from the README; there is no docs/diagrams branch on GitHub.
- The web demo refuses a file whose rows have more fields than the header ("Fix the file and try again"), where the CLI keeps the extra fields as `extra_field` columns. Both behaviours are covered by tests (tests/test_web_helpers.py, tests/test_csv_doctor.py).
