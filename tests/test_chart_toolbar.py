"""No Plotly toolbar on any chart: it sits on top of the end of a long title."""

import json
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from eda_agent.schemas import ChartSpec, TotalsRow, TotalsTable
from eda_agent.stages.draw import chart_page, draw

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
OFF = re.compile(r'"displayModeBar":\s*false')

SPEC = ChartSpec(
    type="bar",
    by="Country",
    time_step="",
    measure="Quantity",
    times="",
    total="sum",
    top=10,
    filter_column="",
    operator="",
    value="",
    log_scale=False,
    title="Units",
)
TABLE = TotalsTable(
    spec=SPEC,
    measure_name="total_quantity",
    rows=[
        TotalsRow(label="UK", value=2, kind="group"),
        TotalsRow(label="NO", value=1, kind="group"),
    ],
)


def test_the_report_div_and_the_chat_chart_page_have_no_toolbar() -> None:
    assert OFF.search(draw(SPEC, TABLE))
    assert OFF.search(chart_page(SPEC, TABLE))


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_no_chart_in_the_app_has_a_toolbar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "chat_sample"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    button(at, "Use the sample file").click().run()
    at = button(at, "Run").click().run()
    for r in at.radio:
        r.set_value("No" if r.label == "Restore and apply?" else "Yes")
    at = button(at, "Approve fixes").click().run()
    at.chat_input[0].set_value("units per day in the UK")
    at = at.run()

    configs = [json.loads(c.proto.config) for c in at.get("plotly_chart")]
    assert len(configs) == 4  # 3 result charts and the chat's one
    assert all(c.get("displayModeBar") is False for c in configs)
