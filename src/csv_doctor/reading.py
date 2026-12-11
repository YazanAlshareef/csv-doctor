"""CSV read settings shared by the CLI and the web demo, so both read a file the same way."""
from __future__ import annotations

# Read everything as text: no silent type guessing, no silent "NA" -> NaN.
READ_OPTIONS: dict = {"dtype": str, "keep_default_na": False, "na_values": [], "encoding": "utf-8-sig"}
