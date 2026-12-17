"""Claim check: code recomputes the number a claim cites, from the table it cites.

Every table below is written by hand, so the expected numbers are counted by eye.
"""

import pytest

from eda_agent.agents.summary import Unfixed
from eda_agent.schemas import ChartSpec, Claim, TotalsRow, TotalsTable
from eda_agent.stages.check import check_claim, show, shown_matches


def spec(**fields: object) -> ChartSpec:
    base = {
        "type": "bar",
        "by": "Country",
        "time_step": "",
        "measure": "Quantity",
        "times": "",
        "total": "sum",
        "top": 10,
        "filter_column": "",
        "operator": "",
        "value": "",
        "log_scale": False,
        "title": "t",
    }
    return ChartSpec.model_validate({**base, **fields})


def table(s: ChartSpec, *rows: tuple[str, float | None, str]) -> TotalsTable:
    return TotalsTable(
        spec=s,
        measure_name="sum of Quantity",
        rows=[TotalsRow(label=a, value=b, kind=c) for a, b, c in rows],
    )


def claim(kind: str, group: str, value: str, text: str, answer: bool = False) -> Claim:
    return Claim(kind=kind, table="T1", group=group, value=value, text=text, answer=answer)


# France 110, UK 50, Total 160: France is 68.75% of the total.
BAR = table(spec(), ("France", 110, "group"), ("UK", 50, "group"), ("Total", 160, "total"))
# France 64.7 of 100: a share of 64.7%.
SHARE = table(spec(), ("France", 64.7, "group"), ("UK", 35.3, "group"), ("Total", 100, "total"))


def kept(c: Claim, t: TotalsTable) -> bool:
    return check_claim(c, t).kept


# --- the three kinds ---


def test_total_share_and_top_on_a_bar_table() -> None:
    assert kept(claim("total", "France", "110", "France: 110"), BAR)
    assert kept(claim("share", "France", "68.75", "France is 68.75% of 160"), BAR)
    assert kept(claim("top", "France", "110", "France is #1 with 110"), BAR)


def test_wrong_numbers_are_dropped_with_what_code_found() -> None:
    checked = check_claim(claim("total", "France", "100", "France: 100"), BAR)
    assert not checked.kept
    assert "110" in checked.found
    assert not kept(claim("share", "France", "70", "France is 70%"), BAR)
    top = check_claim(claim("top", "UK", "50", "UK is #1"), BAR)
    assert not top.kept and "France" in top.found


def test_a_kept_claim_reports_what_code_found() -> None:
    found = check_claim(claim("total", "France", "110", "France: 110"), BAR).found
    assert "110" in found and "68.75" in found


def test_unknown_group_and_missing_value_are_dropped() -> None:
    assert not kept(claim("total", "Spain", "1", "Spain: 1"), BAR)
    gap = table(spec(), ("A", None, "group"), ("B", 1, "group"), ("Total", 1, "total"))
    assert not kept(claim("total", "A", "1", "A: 1"), gap)


def test_others_and_missing_rows_can_carry_a_total_or_share_but_not_rank() -> None:
    t = table(
        spec(), ("A", 5, "group"), ("Others", 3, "others"), ("(missing)", 2, "missing"),
        ("Total", 10, "total"),
    )  # fmt: skip
    assert kept(claim("total", "Others", "3", "Others: 3"), t)
    assert kept(claim("share", "(missing)", "20", "20% have no country"), t)
    assert not kept(claim("top", "Others", "3", "Others is #1"), t)


def test_the_total_row_has_a_total_but_no_share() -> None:
    assert kept(claim("total", "Total", "160", "All sales: 160"), BAR)
    assert not kept(claim("share", "Total", "100", "Total is 100%"), BAR)


def test_a_group_named_total_is_the_group_not_the_total_row() -> None:
    t = table(spec(), ("Total", 7, "group"), ("Total", 7, "total"))
    assert kept(claim("total", "Total", "7", "Total: 7"), t)


def test_a_tie_for_first_is_still_first() -> None:
    t = table(spec(), ("A", 5, "group"), ("B", 5, "group"), ("Total", 10, "total"))
    assert kept(claim("top", "B", "5", "B is #1"), t)


# --- which kinds each table allows ---


def test_share_needs_a_total_row() -> None:
    mean = table(spec(total="mean"), ("France", 55, "group"), ("UK", 50, "group"))
    line = table(
        spec(type="line", by="d", time_step="month"),
        ("2011-01", 5, "group"),
        ("2011-02", 9, "group"),
    )
    assert not kept(claim("share", "France", "50", "France is 50%"), mean)
    assert not kept(claim("share", "2011-01", "36", "36% in January"), line)


def test_mean_and_line_tables_allow_total_and_top() -> None:
    mean = table(spec(total="mean"), ("France", 55, "group"), ("UK", 50, "group"))
    assert kept(claim("total", "UK", "50", "UK averages 50"), mean)
    assert kept(claim("top", "France", "55", "France averages most: 55"), mean)


def test_top_on_a_line_ranks_by_value_not_by_time() -> None:
    line = table(
        spec(type="line", by="d", time_step="month"),
        ("2011-01", 5, "group"), ("2011-02", 9, "group"), ("2011-03", 2, "group"),
    )  # fmt: skip
    assert kept(claim("top", "2011-02", "9", "Sales peaked in 2011-02 at 9"), line)
    assert not kept(claim("top", "2011-01", "5", "January was the best month"), line)
    assert not kept(claim("top", "2011-03", "2", "March was the best month"), line)


def test_a_histogram_table_allows_total_only() -> None:
    hist = table(
        spec(type="histogram", by="", total="count"), ("0 to 5", 30, "bin"), ("5 to 10", 12, "bin")
    )
    assert kept(claim("total", "0 to 5", "30", "30 rows hold 0 to 5"), hist)
    assert not kept(claim("top", "0 to 5", "30", "0 to 5 is #1"), hist)
    assert not kept(claim("share", "0 to 5", "71", "71% of rows"), hist)


# --- the numbers in the sentence (rule 6) ---


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("France is 65% of sales", True),  # 64.7 shown with no decimals
        ("France is 64.7% of sales", True),
        ("France is 66% of sales", False),
        ("France is 64% of sales", False),
        ("France is 64.71% of sales", False),  # shows a digit code did not find
        ("France is 64.70% of sales", True),  # 64.7 written with a zero
        ("France is 65 percent of sales", True),
        ("France is 65% of sales, 3 times more than UK", False),  # a stray number
    ],
)
def test_numbers_in_a_share_sentence_match_the_share(text: str, ok: bool) -> None:
    assert kept(claim("share", "France", "65", text), SHARE) is ok


def test_numbers_match_to_their_own_digits() -> None:
    big = table(spec(), ("France", 4909, "group"), ("UK", 110.0, "group"), ("Total", 5019, "total"))
    assert kept(claim("total", "France", "4909", "France bought 4,909"), big)
    assert kept(claim("total", "France", "4,909", "France bought 4909"), big)
    assert kept(claim("total", "UK", "110", "UK bought 110"), big)
    assert not kept(claim("total", "UK", "110", "UK bought 111"), big)


def test_the_amount_and_the_total_of_a_share_claim_may_be_quoted() -> None:
    assert kept(claim("share", "France", "69", "France: 110 of 160, or 69%"), BAR)
    assert not kept(claim("share", "France", "69", "France: 111 of 160, or 69%"), BAR)


def test_a_percent_sign_only_matches_a_share() -> None:
    # 110 is France's amount, but "110%" claims a share
    assert not kept(claim("total", "France", "110", "France reached 110%"), BAR)


def test_a_year_in_the_filter_is_not_checked() -> None:
    s = spec(filter_column="InvoiceDate", operator=">=", value="2011")
    t = table(s, ("France", 110, "group"), ("Total", 110, "total"))
    assert kept(claim("total", "France", "110", "In 2011, France bought 110"), t)
    assert not kept(claim("total", "France", "110", "In 2012, France bought 110"), t)


def test_numbers_in_the_group_label_are_not_checked() -> None:
    t = table(spec(by="StockCode"), ("85123A", 40, "group"), ("Total", 40, "total"))
    assert kept(claim("total", "85123A", "40", "Item 85123A sold 40"), t)
    month = table(
        spec(type="line", by="d", time_step="month"),
        ("2011-03", 9, "group"),
        ("2011-04", 2, "group"),
    )
    assert kept(claim("top", "2011-03", "9", "2011-03 peaked at 9"), month)


def test_a_label_inside_a_longer_number_does_not_hide_it() -> None:
    t = table(spec(), ("5", 110, "group"), ("Total", 110, "total"))
    assert not kept(claim("total", "5", "110", "Group 5 bought 110 of 65"), t)


def test_numbers_in_a_column_name_are_not_checked() -> None:
    s = spec(measure="Q1 sales")
    t = table(s, ("France", 110, "group"), ("Total", 110, "total"))
    assert kept(claim("total", "France", "110", "France sold 110 in Q1 sales"), t)


def test_a_rank_needs_hash_or_a_suffix_and_must_be_the_real_rank() -> None:
    assert kept(claim("top", "France", "110", "France is #1"), BAR)
    assert kept(claim("top", "France", "110", "France ranks 1st with 110"), BAR)
    assert kept(claim("total", "UK", "50", "UK is #2 with 50"), BAR)
    assert not kept(claim("total", "UK", "50", "UK is #1 with 50"), BAR)
    assert not kept(claim("total", "UK", "50", "UK sold 2 with 50"), BAR)


def test_an_unreadable_value_is_dropped() -> None:
    assert not kept(claim("total", "France", "about 110", "France: 110"), BAR)
    assert not kept(claim("total", "France", "", "France: 110"), BAR)


def test_a_zero_total_has_no_share() -> None:
    zero = table(spec(), ("A", 0, "group"), ("Total", 0, "total"))
    assert not kept(claim("share", "A", "0", "A is 0%"), zero)


# --- the claim passes through, and the ⚠ notes (rule 9) ---


def test_the_claim_is_kept_as_written() -> None:
    c = claim("total", "France", "110", "France: 110", answer=True)
    assert check_claim(c, BAR).claim == c


def test_warning_notes_name_the_columns_the_claim_uses() -> None:
    s = spec(by="Country", measure="Quantity", times="UnitPrice", filter_column="Region",
             operator="==", value="EU")  # fmt: skip
    t = table(s, ("France", 110, "group"), ("Total", 110, "total"))
    fixes = [
        Unfixed("I2", "Country", "undone", "trim Country", "touched Quantity"),
        Unfixed("I3", "Quantity", "not approved", "drop_rows_where", ""),
        Unfixed("I4", "Region", "not approved", "fill_missing", ""),
        Unfixed("I5", "Description", "undone", "trim Description", ""),
        Unfixed("I1", "", "not approved", "drop_duplicates", ""),
    ]
    notes = check_claim(claim("total", "France", "110", "France: 110"), t, fixes).notes
    assert notes == [
        "⚠ the fix for Country was undone",
        "⚠ the fix for Quantity was not approved",
        "⚠ the fix for Region was not approved",
    ]
    assert check_claim(claim("total", "France", "110", "France: 110"), t).notes == []


def test_shown_matches_rounds_half_up_to_the_written_digits() -> None:
    assert shown_matches("0.5", 0.45)
    assert shown_matches("1", 0.5)
    assert shown_matches("2", 1.5)
    assert shown_matches("65", 64.7)
    assert not shown_matches("64", 64.7)
    assert shown_matches("80", -80)


def test_the_value_field_must_match_the_sign() -> None:
    plus = table(spec(), ("A", 50, "group"), ("Total", 50, "total"))
    minus = table(spec(), ("A", -50, "group"), ("Total", -50, "total"))
    assert not kept(claim("total", "A", "-50", "A: 50"), plus)
    assert not kept(claim("total", "A", "50", "A: 50"), minus)
    assert kept(claim("total", "A", "-50", "A returned 50"), minus)  # words may carry the sign
    assert kept(claim("total", "A", "50", "A: 50"), plus)


def test_a_tie_on_the_half_rounds_up_the_same_way_everywhere() -> None:
    mean = table(spec(total="mean"), ("A", 2.125, "group"))
    assert kept(claim("total", "A", "2.13", "A averages 2.13"), mean)
    assert not kept(claim("total", "A", "2.12", "A averages 2.12"), mean)
    assert show(2.125) == "2.13" and show(110) == "110" and show(64.7) == "64.70"


# --- the message for a dropped number ---


def test_a_number_from_another_row_says_which_row() -> None:
    checked = check_claim(claim("total", "France", "110", "France: 110, ahead of UK at 50"), BAR)
    assert not checked.kept
    assert "the number 50 is from another row (UK)" in checked.found


def test_a_number_from_no_row_says_it_matches_nothing() -> None:
    checked = check_claim(claim("total", "France", "110", "France: 110, up from 999"), BAR)
    assert not checked.kept
    assert "the number 999 in the text matches nothing code found" in checked.found


# --- review fixes (T10) ---


def test_an_infinite_value_is_shown_and_never_matches_a_written_number() -> None:
    inf = float("inf")
    assert show(inf) == "inf"
    assert show(-inf) == "-inf"
    assert not shown_matches("5", inf)
    t = table(spec(), ("A", inf, "group"), ("Total", inf, "total"))
    assert not kept(claim("total", "A", "5", "A: 5"), t)


def test_a_very_large_value_is_still_shown() -> None:
    assert show(1e30) == "1000000000000000000000000000000.00"


def test_a_wrong_number_that_equals_the_group_label_is_still_checked() -> None:
    t = table(spec(by="Store"), ("999", 100, "group"), ("Total", 100, "total"))
    assert kept(claim("total", "999", "100", "Store 999 sold 100 units."), t)
    assert not kept(claim("total", "999", "100", "Store 999 sold 999 units."), t)


# --- the Total is not the row's number; magnitude words are read (review-2axis) ---


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("France sold 160 units.", False),
        ("France sold 110 units. It sold 160 in March.", False),
        ("France sold 110 of 160 units.", True),
        ("France sold 110 of all 160 units.", True),
        ("France sold 110 out of the 160 units.", True),
        ("France sold 110 out of a total of 160 units.", True),
    ],
)
def test_the_total_is_accepted_only_as_what_the_row_is_out_of(text: str, ok: bool) -> None:
    assert kept(claim("total", "France", "110", text), BAR) is ok


def test_a_total_used_as_the_rows_number_says_so() -> None:
    checked = check_claim(claim("total", "France", "110", "France sold 160 units."), BAR)
    assert "160 is the Total, not the number for France" in checked.found


@pytest.mark.parametrize(
    "written",
    ["110 million", "110 Million", "110 billion", "110 thousand", "110k", "110K", "110M", "110bn"],
)
def test_a_magnitude_after_the_number_drops_the_claim(written: str) -> None:
    checked = check_claim(claim("total", "France", "110", f"France sold {written} units."), BAR)
    assert not checked.kept
    assert "multiplies 110" in checked.found


@pytest.mark.parametrize("text", ["France sold 110 mugs.", "France sold 110 kettles."])
def test_a_word_that_only_starts_like_a_magnitude_is_fine(text: str) -> None:
    assert kept(claim("total", "France", "110", text), BAR)
