"""Runs inside the box: read the messy table, call the given `clean(df)`, print the result as JSON.

One JSON request comes in on stdin: the code, each column's type and the row labels. Whatever the
code prints is thrown away. An error goes back as its type and line number only, never its text,
which could quote a cell.
"""

import json
import math
import os
import sys
import traceback


def main() -> None:
    request = json.load(sys.stdin)
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    nowhere = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nowhere, 1)
    os.dup2(nowhere, 2)
    try:
        reply = run(request)
    except BaseException as error:  # also SystemExit: the code must not end the harness
        reply = {"error": type(error).__name__, "line": line_of(error)}
    json.dump(reply, out, allow_nan=False)
    out.flush()


def run(request: dict) -> dict:
    import pandas as pd

    df = pd.read_csv(
        "/in/data.csv",
        dtype=request["types"],
        keep_default_na=False,  # "NA" and spaces are text like any other
        na_values=[],
        float_precision="round_trip",
    )
    df.index = pd.Index(request["labels"])
    scope: dict = {"__name__": "cleaner"}
    exec(compile(request["code"], "code.py", "exec"), scope)
    clean = scope.get("clean")
    if not callable(clean):
        return {"error": "NoCleanFunction", "line": None}
    result = clean(df)
    if not isinstance(result, pd.DataFrame):
        return {"error": "NotADataFrame", "line": None}
    labels = list(result.index)
    if not all(isinstance(v, int) or hasattr(v, "__index__") for v in labels):
        return {"error": "RowLabels", "line": None}
    columns = [str(c) for c in result.columns]
    data = [[plain(v, pd) for v in row] for row in result.itertuples(index=False, name=None)]
    return {"columns": columns, "labels": [int(v) for v in labels], "data": data}


def plain(value: object, pd) -> object:
    """A value as JSON holds it. A missing value is null; an empty text stays empty text."""
    if value is None or isinstance(value, str):
        return value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):  # a list or another thing that is not one value
        return str(value)
    if hasattr(value, "item"):  # numpy's own number types
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, int):
        return value
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def line_of(error: BaseException) -> int | None:
    """The last line of the given code that the error passed through."""
    if isinstance(error, SyntaxError) and error.filename == "code.py":
        return error.lineno
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == "code.py"]
    return lines[-1] if lines else None


if __name__ == "__main__":
    main()
