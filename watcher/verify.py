"""Opt-in check of the run record's message authentication code (MAC), for `watcher narrate --verify`.

Warden can write a `record_mac` field when it is given a key (WARDEN `warden/record_mac.py`, `--record-key-file` or
`--record-key-env`). The Watcher imports nothing of the circuit, so the rule is written here again and a shared test
vector in both repositories keeps the two the same.

WHAT IS SIGNED: the whole record except `record_mac`, as `json.dumps(body, sort_keys=True, separators=(",", ":"),
ensure_ascii=True)` encoded as UTF-8. THE MAC: HMAC-SHA256 under the key, the whole digest, written
`hmac-sha256:` and 64 lower-case hex digits. THE KEY: read from a file or an environment variable the caller names,
never from command-line text, and never shown, logged or put in a message. There is no default key.

THE ANSWER has three values. VALID: the MAC is the MAC of the rest of the record under the key. MISMATCH: a MAC is
there and it is not (the record was changed after it was signed, or it was signed with another key; the two cannot be
told apart, and neither is narrated). MISSING: there is no MAC, so nothing about the record was verified.
"""

from __future__ import annotations

import enum
import hashlib
import hmac
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

#: The record field that holds the MAC. It is left out of what is signed.
FIELD = "record_mac"
#: What every MAC value starts with.
PREFIX = "hmac-sha256:"


class KeyUnavailable(ValueError):
    """The key could not be had. The message names the file or variable, never a key."""


class Outcome(enum.Enum):
    VALID = "valid"
    MISMATCH = "mismatch"
    MISSING = "missing"


def read_key(file: Path | None = None, env: str | None = None) -> bytes:
    """The key from a file (surrounding whitespace removed) or from the environment variable named `env`.

    Exactly one source is given. A source that is missing, unreadable or empty raises `KeyUnavailable`."""
    if (file is None) == (env is None):
        raise KeyUnavailable("give the key by exactly one of --key-file or --key-env")
    if file is not None:
        try:
            raw = Path(file).expanduser().read_bytes()
        except FileNotFoundError:
            raise KeyUnavailable(f"the key file {str(file)!r} does not exist") from None
        except OSError as err:
            raise KeyUnavailable(f"the key file {str(file)!r} cannot be read ({type(err).__name__})") from None
        where = f"the key file {str(file)!r}"
    else:
        value = os.environ.get(str(env))
        if value is None:
            raise KeyUnavailable(f"the environment variable {env!r} is not set")
        raw = value.encode("utf-8", "surrogateescape")
        where = f"the environment variable {env!r}"
    key = raw.strip()
    if not key:
        raise KeyUnavailable(f"{where} is empty, so there is no key")
    return key


def canonical(record: Mapping[str, Any]) -> bytes:
    """The bytes that are signed: the record without its `record_mac`, as canonical JSON."""
    body = {k: v for k, v in record.items() if k != FIELD}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def expected(record: Mapping[str, Any], key: bytes) -> str:
    """The MAC the record should carry under `key`."""
    return PREFIX + hmac.new(key, canonical(record), hashlib.sha256).hexdigest()


def check(record: Mapping[str, Any], key: bytes) -> Outcome:
    """VALID, MISMATCH or MISSING for `record` under `key`. The comparison takes the same time wherever it differs."""
    given = record.get(FIELD)
    if given is None:
        return Outcome.MISSING
    if not isinstance(given, str):
        return Outcome.MISMATCH
    same = hmac.compare_digest(given.encode("utf-8"), expected(record, key).encode("utf-8"))
    return Outcome.VALID if same else Outcome.MISMATCH


__all__ = ["FIELD", "PREFIX", "KeyUnavailable", "Outcome", "canonical", "check", "expected", "read_key"]
