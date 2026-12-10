"""The record MAC check: the rule, the key sources, and the three answers."""
from __future__ import annotations

import hashlib
import hmac
import json

import pytest

from watcher import verify

RECORD = {"schema": "cns.run/1", "decision": "ACCEPT", "reason": "ok é", "converged": True, "notes": ["a", "b"],
          "contract": "1", "finished": True, "put_back": False}
#: The test vector WARDEN's tests/test_record_mac.py holds too: a fixed key (not a secret, used by no real run) and the
#: MAC of RECORD under it. If either repository changes how a record is canonicalized, one of the two stops matching.
VECTOR_KEY = bytes(range(32))
VECTOR_MAC = "hmac-sha256:7eb67a44b784cd38789a8faab5e324ad8874a97c18fd8e443878a8a20408f05a"
KEY = b"k" * 32


def signed(record=RECORD, key=KEY):
    return {**record, verify.FIELD: verify.expected(record, key)}


def test_the_canonical_form_is_sorted_compact_ascii_json_without_the_mac_field():
    record = {"b": 1, "a": "é", verify.FIELD: "hmac-sha256:" + "0" * 64}
    assert verify.canonical(record) == b'{"a":"\\u00e9","b":1}'


def test_the_expected_mac_is_the_full_hmac_sha256_and_matches_the_shared_vector():
    plain = hmac.new(KEY, json.dumps(RECORD, sort_keys=True, separators=(",", ":")).encode(), hashlib.sha256)
    assert verify.expected(RECORD, KEY) == "hmac-sha256:" + plain.hexdigest()
    assert verify.expected(RECORD, VECTOR_KEY) == VECTOR_MAC


def test_a_valid_mac_is_valid():
    assert verify.check(signed(), KEY) is verify.Outcome.VALID


def test_a_tampered_field_is_a_mismatch():
    assert verify.check({**signed(), "decision": "REJECT"}, KEY) is verify.Outcome.MISMATCH
    assert verify.check({**signed(), "extra": 1}, KEY) is verify.Outcome.MISMATCH


def test_a_tampered_mac_is_a_mismatch():
    mac = signed()[verify.FIELD]
    flipped = mac[:-1] + ("0" if mac[-1] != "0" else "1")
    assert verify.check({**signed(), verify.FIELD: flipped}, KEY) is verify.Outcome.MISMATCH
    assert verify.check({**signed(), verify.FIELD: mac[:-2]}, KEY) is verify.Outcome.MISMATCH  # never a prefix match
    assert verify.check({**signed(), verify.FIELD: ""}, KEY) is verify.Outcome.MISMATCH
    assert verify.check({**signed(), verify.FIELD: 7}, KEY) is verify.Outcome.MISMATCH


def test_the_wrong_key_is_a_mismatch():
    assert verify.check(signed(), b"j" * 32) is verify.Outcome.MISMATCH


def test_no_mac_is_missing_never_valid():
    assert verify.check(dict(RECORD), KEY) is verify.Outcome.MISSING
    assert verify.check({**RECORD, verify.FIELD: None}, KEY) is verify.Outcome.MISSING


def test_a_key_file_is_read_and_its_whitespace_trimmed(tmp_path):
    path = tmp_path / "key"
    path.write_bytes(b"  secret-key-material \n")
    assert verify.read_key(file=path) == b"secret-key-material"


def test_a_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("WATCHER_TEST_RECORD_KEY", "from-env")
    assert verify.read_key(env="WATCHER_TEST_RECORD_KEY") == b"from-env"


@pytest.mark.parametrize("content", [b"", b" \n\t\n"])
def test_an_empty_key_file_is_refused(tmp_path, content):
    path = tmp_path / "key"
    path.write_bytes(content)
    with pytest.raises(verify.KeyUnavailable, match="is empty"):
        verify.read_key(file=path)


def test_a_missing_file_a_folder_and_an_unset_or_empty_variable_are_refused(tmp_path, monkeypatch):
    with pytest.raises(verify.KeyUnavailable, match="does not exist"):
        verify.read_key(file=tmp_path / "absent")
    with pytest.raises(verify.KeyUnavailable, match="cannot be read"):
        verify.read_key(file=tmp_path)
    monkeypatch.delenv("WATCHER_TEST_RECORD_KEY", raising=False)
    with pytest.raises(verify.KeyUnavailable, match="is not set"):
        verify.read_key(env="WATCHER_TEST_RECORD_KEY")
    monkeypatch.setenv("WATCHER_TEST_RECORD_KEY", "  ")
    with pytest.raises(verify.KeyUnavailable, match="is empty"):
        verify.read_key(env="WATCHER_TEST_RECORD_KEY")


def test_exactly_one_key_source_is_required(tmp_path):
    with pytest.raises(verify.KeyUnavailable):
        verify.read_key()
    with pytest.raises(verify.KeyUnavailable):
        verify.read_key(file=tmp_path / "k", env="X")
