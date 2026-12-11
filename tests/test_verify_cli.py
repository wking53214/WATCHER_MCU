"""`watcher narrate --verify`: valid, tampered, missing and wrong-key records, key problems, and the default path."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from watcher import verify
from watcher.cli import main
from watcher.report import UNAUTHENTICATED, VERIFIED

FIXTURE = Path(__file__).parent / "fixtures" / "swizzle_joined_run.json"
KEY = "unit-test-key-0123456789abcdef"


def _record(tmp_path, *, key=KEY, **changes):
    """The fixture record, signed with `key` (or unsigned when key is None), with `changes` applied after signing."""
    run = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if key is not None:
        run[verify.FIELD] = verify.expected(run, key.encode())
    run.update(changes)
    path = tmp_path / "record.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    return path


def _keyfile(tmp_path, text=KEY):
    path = tmp_path / "key.txt"
    path.write_text(text, encoding="utf-8")
    return path


def _run(capsys, *argv):
    code = main(["narrate", *map(str, argv), "--no-model"])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_a_valid_mac_is_verified_and_the_account_says_so_once(tmp_path, capsys):
    code, out, err = _run(capsys, _record(tmp_path), "--verify", "--key-file", _keyfile(tmp_path))
    assert code == 0 and err == ""
    assert out.count(VERIFIED) == 1 and UNAUTHENTICATED not in out
    assert "Run decision as recorded" in out


def test_a_valid_mac_with_the_key_in_the_environment(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("WATCHER_TEST_KEY", KEY)
    code, out, _ = _run(capsys, _record(tmp_path), "--verify", "--key-env", "WATCHER_TEST_KEY")
    assert code == 0 and out.count(VERIFIED) == 1


def test_a_tampered_field_is_exit_5_and_is_not_narrated(tmp_path, capsys):
    record = _record(tmp_path, decision="ACCEPT")
    code, out, err = _run(capsys, record, "--verify", "--key-file", _keyfile(tmp_path))
    assert code == 5 and out == ""
    assert "does not match" in err and "Traceback" not in err
    assert "Run decision as recorded" not in out and "Run decision as recorded" not in err


def test_a_tampered_mac_is_exit_5(tmp_path, capsys):
    mac = json.loads(_record(tmp_path).read_text(encoding="utf-8"))[verify.FIELD]
    record = _record(tmp_path, **{verify.FIELD: mac[:-1] + ("0" if mac[-1] != "0" else "1")})
    code, out, _ = _run(capsys, record, "--verify", "--key-file", _keyfile(tmp_path))
    assert code == 5 and out == ""


def test_the_wrong_key_is_exit_5(tmp_path, capsys):
    code, out, err = _run(capsys, _record(tmp_path), "--verify", "--key-file", _keyfile(tmp_path, "another-key-value"))
    assert code == 5 and out == "" and "another-key-value" not in err


def test_a_missing_mac_is_exit_6_and_reported_as_unauthenticated(tmp_path, capsys):
    code, out, err = _run(capsys, _record(tmp_path, key=None), "--verify", "--key-file", _keyfile(tmp_path))
    assert code == 6
    assert out.count(UNAUTHENTICATED) == 1 and VERIFIED not in out
    assert "no record_mac" in err and "unauthenticated" in err


def test_a_bad_mac_writes_no_file_even_with_out(tmp_path, capsys):
    out_file = tmp_path / "account.md"
    code, _, _ = _run(capsys, _record(tmp_path, decision="ACCEPT"), "--verify", "--key-file",
                      _keyfile(tmp_path), "--out", out_file, "--target", tmp_path)
    assert code == 5 and not out_file.exists()


def test_without_verify_the_output_and_exit_code_are_what_they_always_were(tmp_path, capsys):
    unsigned = _run(capsys, _record(tmp_path, key=None))
    signed = _run(capsys, _record(tmp_path))
    assert unsigned[0] == signed[0] == 0 and unsigned[1] == signed[1] and unsigned[2] == signed[2] == ""
    assert unsigned[1].count(UNAUTHENTICATED) == 1 and VERIFIED not in unsigned[1]


def test_without_verify_a_forged_record_still_narrates_as_before(tmp_path, capsys):
    code, out, _ = _run(capsys, _record(tmp_path, decision="ACCEPT"))
    assert code == 0 and "Run decision as recorded: **ACCEPT**" in out and UNAUTHENTICATED in out


@pytest.mark.parametrize("content", ["", " \n"])
def test_an_empty_key_file_is_exit_2_with_one_clear_line(tmp_path, capsys, content):
    code, out, err = _run(capsys, _record(tmp_path), "--verify", "--key-file", _keyfile(tmp_path, content))
    assert code == 2 and out == "" and "is empty" in err and "Traceback" not in err and len(err.splitlines()) == 1


def test_a_missing_key_file_is_exit_2_with_one_clear_line(tmp_path, capsys):
    code, out, err = _run(capsys, _record(tmp_path), "--verify", "--key-file", tmp_path / "absent")
    assert code == 2 and out == "" and "does not exist" in err and "Traceback" not in err
    assert len(err.splitlines()) == 1


def test_an_unset_key_variable_is_exit_2(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("WATCHER_TEST_KEY", raising=False)
    code, out, err = _run(capsys, _record(tmp_path), "--verify", "--key-env", "WATCHER_TEST_KEY")
    assert code == 2 and out == "" and "is not set" in err


def test_verify_without_a_key_source_is_exit_2_and_there_is_no_default_key(tmp_path, capsys):
    code, out, err = _run(capsys, _record(tmp_path), "--verify")
    assert code == 2 and out == "" and "exactly one" in err


def test_two_key_sources_are_exit_2(tmp_path, capsys):
    code, _, err = _run(capsys, _record(tmp_path), "--verify", "--key-file", _keyfile(tmp_path), "--key-env", "X")
    assert code == 2 and "exactly one" in err


def test_a_key_option_without_verify_is_exit_2(tmp_path, capsys):
    code, out, err = _run(capsys, _record(tmp_path), "--key-file", _keyfile(tmp_path))
    assert code == 2 and out == "" and "--verify" in err


def test_the_key_is_never_printed(tmp_path, capsys):
    records = (_record(tmp_path), _record(tmp_path, decision="ACCEPT"), _record(tmp_path, key=None))
    for record in records:
        _, out, err = _run(capsys, record, "--verify", "--key-file", _keyfile(tmp_path))
        assert KEY not in out + err
