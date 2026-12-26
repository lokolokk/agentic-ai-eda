"""The version folders of the improvement step: one model each, one call and token count for all."""

import json
import shutil
from pathlib import Path

import pytest
from fakes import config
from test_eval_full import SMALL, Qwen, _box

from eda_agent.config import Config, ConfigError
from eval import full

# A fake call is 100 tokens in and 20 out. A full pass over SMALL is 6 calls.


@pytest.fixture
def qwen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Qwen:
    fake = Qwen()
    monkeypatch.setattr(full, "HOME", tmp_path / "eval-full")
    monkeypatch.setattr(full, "load_config", config)
    monkeypatch.setattr(full, "real_sender", lambda _: fake.send)
    monkeypatch.setattr(full, "check_ready", lambda: None)
    monkeypatch.setattr(full, "run_box", _box)
    return fake


def _run(version: str, *more: str) -> int:
    return full.main(["run", *SMALL, "--version", version, *more])


def _base() -> Path:
    return full.HOME.parent / "eval-deepseek"


def _calls() -> int:
    path = _base() / "calls.jsonl"
    return len(path.read_text(encoding="utf-8").splitlines()) if path.is_file() else 0


def _other_model() -> Config:
    return config().model_copy(update={"model": "other-model"})


def _no_settings() -> Config:
    raise ConfigError("missing setting: QWEN_MODEL")


def _copy_replies(source: str, target: str) -> None:
    """What the later steps do: the saved replies and the model's name, nothing else."""
    for replies in (_base() / source).glob("*/*/replies"):
        shutil.copytree(replies, _base() / target / replies.relative_to(_base() / source))
    shutil.copy(_base() / source / "model.txt", _base() / target / "model.txt")


def test_a_version_has_its_own_folder_and_names_itself(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert _run("old") == 0

    out = capsys.readouterr().out
    assert "Version old, model qwen-test" in out
    assert "Calls so far: 6 of 130. Tokens so far: 720 of 500,000" in out
    assert (_base() / "old" / "model.txt").read_text(encoding="utf-8") == "qwen-test"
    assert (_base() / "old" / "seattle-weather" / "seed-11" / "yes" / "messy.sha256").is_file()
    assert not full.HOME.exists()


def test_a_mistyped_version_is_refused(qwen: Qwen) -> None:
    with pytest.raises(SystemExit):
        _run("odl")

    assert qwen.calls == [] and not _base().exists()


def test_another_model_is_refused_and_nothing_is_sent(
    qwen: Qwen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    assert _run("old") == 0
    capsys.readouterr()
    monkeypatch.setattr(full, "load_config", _other_model)

    assert _run("old", "--seeds", "99") == 1

    err = capsys.readouterr().err
    assert "qwen-test" in err and "other-model" in err and len(err.splitlines()) == 1
    assert len(qwen.calls) == _calls() == 6
    assert not (_base() / "old" / "seattle-weather" / "seed-99").exists()
    assert (_base() / "old" / "model.txt").read_text(encoding="utf-8") == "qwen-test"


def test_saved_replies_without_a_model_file_are_refused_for_a_paid_run(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert _run("old") == 0
    (_base() / "old" / "model.txt").unlink()
    capsys.readouterr()

    assert _run("old") == 1

    assert "model.txt" in capsys.readouterr().err
    assert len(qwen.calls) == 6 and not (_base() / "old" / "model.txt").exists()


def test_the_count_goes_on_over_two_versions(qwen: Qwen, capsys: pytest.CaptureFixture) -> None:
    assert _run("old") == 0
    capsys.readouterr()

    assert _run("a") == 0

    assert len(qwen.calls) == _calls() == 12  # also the ones asked the same way as in `old`
    assert "Calls so far: 12 of 130. Tokens so far: 1,440 of" in capsys.readouterr().out


def test_the_call_limit_stops_before_the_call_and_saved_replies_still_play(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert _run("old") == 0
    capsys.readouterr()

    assert _run("a", "--limit", "8") == 1

    captured = capsys.readouterr()
    assert "limit of 8 Qwen calls" in captured.err and "8 of 8" in captured.out
    assert len(qwen.calls) == _calls() == 8

    (_base() / "old" / "seattle-weather" / "seed-11" / "yes" / "messy.sha256").unlink()
    assert _run("old", "--limit", "8") == 0
    assert len(qwen.calls) == 8


def test_the_version_limit_is_130_and_cannot_be_raised(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    _base().mkdir(parents=True)
    (_base() / "calls.jsonl").write_text("{}\n" * 130, encoding="utf-8")

    assert _run("old", "--limit", "900") == 1

    assert "limit of 130 Qwen calls" in capsys.readouterr().err
    assert qwen.calls == [] and not (_base() / "old" / "model.txt").exists()


def test_the_token_limit_stops_before_the_call_and_saved_replies_still_play(
    qwen: Qwen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    assert full.TOKEN_LIMIT == 500_000
    monkeypatch.setattr(full, "TOKEN_LIMIT", 800)
    assert _run("old") == 0  # 720 tokens
    capsys.readouterr()

    assert _run("a") == 1  # one more call makes 840, then the next is not sent

    assert "limit of 800 tokens" in capsys.readouterr().err
    assert len(qwen.calls) == _calls() == 7

    (_base() / "old" / "seattle-weather" / "seed-11" / "yes" / "messy.sha256").unlink()
    assert _run("old") == 0
    assert len(qwen.calls) == 7


def test_copied_replies_add_no_calls_and_no_tokens(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert _run("old") == 0
    assert _run("a") == 0  # the same answers as `old`, and paid too
    _copy_replies("a", "ab")
    capsys.readouterr()

    assert _run("ab", "--saved-only") == 0

    assert len(qwen.calls) == _calls() == 12
    out = capsys.readouterr().out
    assert "Version ab, model qwen-test" in out
    assert "Calls so far: 12 of 130. Tokens so far: 1,440 of" in out


@pytest.mark.parametrize("free", [["--saved-only"], ["--cleaners", "rules"]])
def test_a_run_without_calls_neither_writes_nor_checks_the_model_file(
    qwen: Qwen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, free: list[str]
) -> None:
    monkeypatch.setattr(full, "load_config", _no_settings)

    _run("old", *free)

    captured = capsys.readouterr()
    assert "model not recorded" in captured.out and "setting" not in captured.err
    assert not (_base() / "old" / "model.txt").exists()

    (_base() / "old" / "model.txt").write_text("other-model", encoding="utf-8")
    _run("old", *free)
    assert "model other-model" in capsys.readouterr().out
    assert (_base() / "old" / "model.txt").read_text(encoding="utf-8") == "other-model"
    assert qwen.calls == []


def test_the_summary_of_a_version_names_it_and_needs_no_settings(
    qwen: Qwen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    assert _run("old") == 0
    monkeypatch.setattr(full, "load_config", _no_settings)
    capsys.readouterr()

    assert full.main(["summary", "--tables", "seattle-weather", "--version", "old"]) == 0

    text = capsys.readouterr().out
    assert text.startswith("Version old, model qwen-test\n")
    assert (_base() / "old" / "summary.txt").read_text(encoding="utf-8") == text


def test_the_model_command_prints_only_the_name(qwen: Qwen, capsys: pytest.CaptureFixture) -> None:
    assert full.main(["model"]) == 0

    captured = capsys.readouterr()
    assert captured.out == "qwen-test\n" and captured.err == ""
    assert qwen.calls == [] and not _base().exists()


def test_without_a_version_everything_is_as_before(
    qwen: Qwen, capsys: pytest.CaptureFixture
) -> None:
    assert full.main(["run", *SMALL, "--limit", "900"]) == 0

    out = capsys.readouterr().out
    assert "Qwen calls so far: 6 of 60." in out and "Version" not in out
    assert not _base().exists() and not (full.HOME / "model.txt").exists()
    saved = full.HOME / "seattle-weather" / "seed-11" / "replies" / "code" / "coder.1.json"
    assert set(json.loads(saved.read_text(encoding="utf-8"))) == {
        "fingerprint",
        "text",
        "input_tokens",
        "output_tokens",
        "finish_reason",
    }


def test_a_reply_without_a_number_adds_no_tokens(qwen: Qwen, capsys: pytest.CaptureFixture) -> None:
    assert _run("old") == 0
    saved = _base() / "old" / "seattle-weather" / "seed-11" / "replies" / "code" / "coder.1.json"
    reply = json.loads(saved.read_text(encoding="utf-8"))
    del reply["call"]  # as a reply saved without --version is
    saved.write_text(json.dumps(reply), encoding="utf-8")
    capsys.readouterr()

    assert _run("old", "--saved-only") == 0

    assert "Tokens so far: 600 of" in capsys.readouterr().out


def test_a_new_version_is_held_to_the_model_of_the_others(
    qwen: Qwen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    assert _run("old") == 0
    capsys.readouterr()
    monkeypatch.setattr(full, "load_config", _other_model)

    assert _run("a") == 1

    err = capsys.readouterr().err
    assert "eval-deepseek/old" in err and "qwen-test" in err and "other-model" in err
    assert len(err.splitlines()) == 1
    assert len(qwen.calls) == _calls() == 6 and not (_base() / "a").exists()

    assert _run("a", "--cleaners", "rules") == 0  # no calls, so nothing to check
    assert not (_base() / "a" / "model.txt").exists()
