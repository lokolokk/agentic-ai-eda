"""Station map and CSV preview (T19): plain code, counted by hand. The nodes are the graph's
(`build_graph`): ingest, profiler, rules, inspector, planner, measure, approve, cleaner, chart,
totals, insight, report."""

from pathlib import Path

from eda_agent.stages.preview import preview
from eda_agent.stages.report import TEMPLATES
from eda_agent.stages.stations import NAMES, stations

UP_TO_PLAN = ["ingest", "profiler", "rules", "inspector", "planner", "measure"]
ALL = [*UP_TO_PLAN, "approve", "cleaner", "chart", "totals", "insight", "report"]


def states(*args, **kw) -> list[tuple[str, str]]:
    return [(s.name, s.state) for s in stations(*args, **kw)]


def test_the_eight_stations_in_order() -> None:
    assert NAMES == ["Upload", "Issues", "Plan", "Approve", "Clean", "Charts", "Claims", "Report"]


def test_before_anything_ran_the_first_station_is_lit() -> None:
    got = states([])
    assert got[0] == ("Upload", "lit") and {s for _, s in got[1:]} == {"later"}


def test_a_station_is_done_only_when_all_its_nodes_are() -> None:
    got = states(["ingest"])  # Upload also needs profiler
    assert got[0] == ("Upload", "lit")
    got = states(["ingest", "profiler"])
    assert got[0] == ("Upload", "done") and got[1] == ("Issues", "lit")


def test_at_the_pause_approve_waits_for_you() -> None:
    got = states(UP_TO_PLAN, waiting=True)
    assert got == [
        ("Upload", "done"), ("Issues", "done"), ("Plan", "done"), ("Approve", "waiting"),
        ("Clean", "later"), ("Charts", "later"), ("Claims", "later"), ("Report", "later"),
    ]  # fmt: skip


def test_after_the_answer_the_later_stations_light_in_turn() -> None:
    got = states([*UP_TO_PLAN, "approve", "cleaner", "chart"])
    assert [s for _, s in got] == ["done"] * 5 + ["lit", "later", "later"]  # Charts needs totals


def test_a_finished_run_has_every_station_done() -> None:
    assert {s for _, s in states(ALL, finished=True)} == {"done"}


def test_unknown_node_names_are_ignored() -> None:
    assert states(["nonsense"])[0] == ("Upload", "lit")


def test_the_part_draws_the_states_with_ticks_and_no_emoji() -> None:
    html = TEMPLATES.get_template("parts/stations.html.j2").render(
        stations=stations(UP_TO_PLAN, waiting=True)
    )
    assert html.count('class="station done"') == 3 and 'class="station waiting"' in html
    assert "✓ Upload" in html and "Approve" in html and "later" in html


def test_the_preview_shows_the_first_rows_as_text(tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    path.write_text("d,q\nMUG,1\n,2\nCUP,\nBOWL,4\n", encoding="utf-8")
    columns, rows = preview(path, 3)
    assert columns == ["d", "q"]
    assert rows == [("MUG", "1"), ("", "2"), ("CUP", "")]  # a missing cell is empty text


def test_a_short_file_gives_all_its_rows(tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    path.write_text("d\nx\n", encoding="utf-8")
    assert preview(path, 10) == (["d"], [("x",)])


def test_the_preview_part_escapes_the_data() -> None:
    html = TEMPLATES.get_template("parts/preview.html.j2").render(
        columns=["<b>c</b>"], rows=[("<script>x</script>",)]
    )
    assert "<script>" not in html and "&lt;script&gt;x" in html and "<b>c</b>" not in html
