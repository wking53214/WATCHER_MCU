"""Every account says, once, that the run record is unauthenticated, on standard output and in the `--out` file."""
from __future__ import annotations

from pathlib import Path

from tests.governed import GOVERNED
from watcher.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "swizzle_joined_run.json"
LINE = "The run record is unauthenticated; its decision and digest were not verified."


def test_every_account_carries_the_unauthenticated_line_exactly_once(tmp_path, capsys):
    out = tmp_path / "account.md"
    assert main(["narrate", str(FIXTURE), "--no-model", "--target", str(GOVERNED), "--out", str(out)]) == 0
    capsys.readouterr()
    assert main(["narrate", str(FIXTURE), "--no-model"]) == 0
    shown = capsys.readouterr().out
    for text in (out.read_text(encoding="utf-8"), shown):
        assert text.count(LINE) == 1
        assert text.index(LINE) < text.index("## Dropped by the oath")
