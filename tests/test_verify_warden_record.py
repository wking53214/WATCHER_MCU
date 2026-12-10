"""A record written by the real Warden with a key (`warden tagteam --record-key-file`) verifies here.

`fixtures/warden_signed_record.json` is the unedited standard output of that command (Warden 1.0.0 plus the
`record_mac` change, a scratch project, a stub Drafter and Judge). The key is a throwaway test string, used by
no real run. This is the check that the writer's and the reader's canonical forms agree on a real record.
"""
from __future__ import annotations

import json
from pathlib import Path

from watcher import verify
from watcher.cli import main
from watcher.report import UNAUTHENTICATED, VERIFIED

FIXTURE = Path(__file__).parent / "fixtures" / "warden_signed_record.json"
KEY = "fixture-key-for-tests-only-0123456789"


def _keyfile(tmp_path, text=KEY):
    path = tmp_path / "key.txt"
    path.write_text(text + "\n", encoding="utf-8")
    return path


def test_the_fixture_carries_a_warden_written_mac():
    run = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert run[verify.FIELD].startswith("hmac-sha256:") and len(run[verify.FIELD]) == len(verify.PREFIX) + 64
    assert verify.check(run, KEY.encode()) is verify.Outcome.VALID
    assert verify.check(run, b"another key") is verify.Outcome.MISMATCH


def test_a_warden_signed_record_is_verified_by_the_cli(tmp_path, capsys):
    code = main(["narrate", str(FIXTURE), "--no-model", "--verify", "--key-file", str(_keyfile(tmp_path))])
    shown = capsys.readouterr().out
    assert code == 0 and shown.count(VERIFIED) == 1 and UNAUTHENTICATED not in shown


def test_the_same_record_with_a_changed_decision_is_refused(tmp_path, capsys):
    run = json.loads(FIXTURE.read_text(encoding="utf-8"))
    run["decision"] = "ACCEPT"
    forged = tmp_path / "forged.json"
    forged.write_text(json.dumps(run), encoding="utf-8")
    code = main(["narrate", str(forged), "--no-model", "--verify", "--key-file", str(_keyfile(tmp_path))])
    shown = capsys.readouterr()
    assert code == 5 and shown.out == ""


def test_without_verify_the_signed_record_is_narrated_as_unauthenticated(capsys):
    assert main(["narrate", str(FIXTURE), "--no-model"]) == 0
    assert capsys.readouterr().out.count(UNAUTHENTICATED) == 1
