"""The Upload screen (T24): the chosen file with its size, the first rows with numbers on the
right, and the fold to a "New file" row after Run. Expected values are counted by hand."""

from pathlib import Path

import pytest
import streamlit
from streamlit.testing.v1 import AppTest

from eda_agent.stages.preview import shape
from eda_agent.stages.report import TEMPLATES

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "app" / "main.py")
HIDE = ".st-key-upload_card"


def start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDA_AGENT_REPLIES", str(ROOT / "tests" / "replies" / "sample"))
    return AppTest.from_file(APP, default_timeout=120).run()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def labels(at: AppTest) -> list[str]:
    return [b.label for b in at.button]


def page(at: AppTest) -> str:
    return "\n".join(str(e.proto.body) for e in at.get("html"))


def folded(at: AppTest) -> bool:
    return any(HIDE in b and "display: none" in b for b in page(at).split("\n"))


def test_the_size_of_a_file_and_its_number_columns() -> None:
    # tiny.csv: 6 data rows and 6 columns. Quantity, UnitPrice and CustomerID hold numbers;
    # InvoiceNo has a "C536368", so it is text.
    assert shape(ROOT / "tests" / "fixtures" / "tiny.csv") == (6, 6, [2, 4, 5])


def test_only_the_number_columns_are_put_on_the_right() -> None:
    template = TEMPLATES.get_template("parts/preview.html.j2")
    html = template.render(columns=["a", "b"], rows=[("x", "1")], numeric=[1])
    plain = template.render(columns=["a", "b"], rows=[("x", "1")])

    assert '<th>a</th><th class="num">b</th>' in html
    assert '<td>x</td><td class="num">1</td>' in html
    assert 'class="num"' not in plain


def test_the_chosen_file_shows_its_size_and_first_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = start(tmp_path, monkeypatch)
    assert "rows, " not in page(at)

    at = button(at, "Use the sample file").click().run()

    assert "5,000 rows, 8 columns" in page(at)
    assert "First 10 rows" in page(at)
    assert "New file" not in labels(at) and not folded(at)


class Upload:
    name, file_id = "<i>one</i>.csv", "one"

    def getvalue(self) -> bytes:
        return b"a\n1\n"


def test_one_row_and_one_column_are_singular_and_the_name_is_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: Upload())

    at = start(tmp_path, monkeypatch)

    assert "1 row, 1 column<" in page(at) and "First 1 row<" in page(at)
    assert "&lt;i&gt;one&lt;/i&gt;.csv" in page(at) and "<i>" not in page(at)


def test_after_run_the_upload_folds_and_a_new_file_starts_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = button(start(tmp_path, monkeypatch), "Use the sample file").click().run()
    at.text_input[0].set_value("which countries buy the most?")
    at = button(at, "Run").click().run()

    assert folded(at) and "New file" in labels(at)  # waiting at Approve
    for r in at.radio:
        r.set_value("Yes")
    at = button(at, "Approve fixes").click().run()
    assert folded(at) and "New file" in labels(at)  # done

    at = button(at, "New file").click().run()

    assert not at.exception
    assert not folded(at) and "New file" not in labels(at)
    assert button(at, "Run").disabled and at.text_input[0].value == ""
    assert not at.radio and not at.get("download_button")
    assert 'class="file"' not in page(at) and "rows, " not in page(at)
    assert "First 10 rows" not in page(at) and "station done" not in page(at)


def test_a_run_that_stops_still_offers_a_new_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(streamlit, "file_uploader", lambda *a, **k: Upload())
    at = start(tmp_path, monkeypatch)  # the saved replies do not fit this file, so the run stops

    at = button(at, "Run").click().run()

    assert [e.value for e in at.error] == ["The run stopped."]
    assert "New file" in labels(at)
