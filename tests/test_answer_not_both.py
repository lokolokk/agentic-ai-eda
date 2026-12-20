"""The approval prompt ends `y/n/note:`. Typing that hint itself is not an answer.

Like a form with "yes / no" printed on it: circling both is not a yes. A destructive fix (drop
rows, change values) is never approved by an answer that also says no.
"""

import pytest

from eda_agent.approval import parse_answer


@pytest.mark.parametrize(
    "typed",
    ["y/n", "Y/N", "yes/no", "y n", "y /n", "y-n", "y, n", "yes or no", "y: no", "y/n/note", "n/a"],
)
def test_an_answer_that_says_both_yes_and_no_is_asked_again(typed: str) -> None:
    assert parse_answer(typed) is None


@pytest.mark.parametrize(
    ("typed", "approved", "note"),
    [
        ("y: ok", True, "ok"),
        ("yes, no problem", True, "no problem"),
        ("n - not now", False, "not now"),
        ("y\nthen go", True, "then go"),
        ("n.", False, ""),
    ],
)
def test_a_note_may_hold_other_words_but_not_a_bare_yes_or_no(
    typed: str, approved: bool, note: str
) -> None:
    assert parse_answer(typed) == (approved, note)
