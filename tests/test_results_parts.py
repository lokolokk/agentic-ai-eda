"""The before-and-after part of the results page (T20): what cleaning changed, in a table."""

from eda_agent.stages.before_after import AfterRow, BeforeAfter, RemovedRow
from eda_agent.stages.report import TEMPLATES


def draw(ba: BeforeAfter, rows_before: int = 5000, rows_after: int = 4909) -> str:
    return TEMPLATES.get_template("parts/before_after.html.j2").render(
        ba=ba, rows_before=rows_before, rows_after=rows_after
    )


BA = BeforeAfter(
    columns=["Description", "Qty"],
    rows=[
        AfterRow(10, ["POPPY", "6"], ["Description"], {"Description": "POPPY "}),
        AfterRow(13, ["MUG", None], ["Qty"], {"Qty": None}),
    ],
    removed=[RemovedRow(517, ["TAG", "1"])],
    removed_total=91,
    changed_rows=948,
    changed_cells=950,
)


def test_the_summary_line_has_the_counts() -> None:
    html = draw(BA)
    assert "<h2>Before and after</h2>" in html
    assert "5,000 rows → 4,909 rows" in html
    assert "950 cells changed in 948 rows" in html and "91 rows removed" in html


def test_it_says_these_are_the_changed_rows_not_the_first_rows() -> None:
    assert "The first 2 rows that changed" in draw(BA)


def test_a_changed_cell_is_marked_and_shows_what_it_was() -> None:
    html = draw(BA)
    assert '<td class="changed">POPPY<small>was: “POPPY ”</small></td>' in html
    assert "<td>6</td>" in html  # an untouched cell is plain


def test_a_missing_cell_is_said_in_words_and_row_numbers_count_from_one() -> None:
    html = draw(BA)
    assert "<td>11</td>" in html and "<td>14</td>" in html  # input rows 10 and 13, counted from 1
    assert "was: (missing)" in html


def test_removed_rows_are_listed_with_how_many_more_there_are() -> None:
    html = draw(BA)
    assert "<h3>Removed rows</h3>" in html and "<td>518</td>" in html and "<td>TAG</td>" in html
    assert "and 90 more" in html


def test_nothing_changed_and_nothing_removed_says_so() -> None:
    html = draw(BeforeAfter(["a"], [], [], 0, 0, 0), 5, 5)
    assert "No cell changed and no row was removed." in html
    assert "<table" not in html


def test_cell_text_cannot_become_markup() -> None:
    evil = BeforeAfter(
        ["<b>c</b>"],
        [AfterRow(0, ["<script>x</script>"], ["<b>c</b>"], {"<b>c</b>": "<i>old</i>"})],
        [RemovedRow(1, ["<img src=x onerror=y>"])],
        1,
        1,
        1,
    )
    html = draw(evil)
    assert "<script>" not in html and "<b>c</b>" not in html and "<i>old</i>" not in html
    assert "<img" not in html and "&lt;script&gt;x" in html
