"""API key format and constant-time hash compare."""

from vcl.domain.keys import hash_secret, hashes_match, issue_key, parse_key


def test_issue_key_matches_contract_format() -> None:
    issued = issue_key()
    parsed = parse_key(issued.plaintext)
    assert parsed is not None
    assert issued.plaintext.startswith("vcl_")
    assert parsed.prefix == issued.prefix
    assert len(issued.prefix) == 8
    assert hashes_match(issued.secret_hash, hash_secret(issued.plaintext))
    assert not hashes_match(issued.secret_hash, hash_secret(issued.plaintext + "x"))


def test_parse_rejects_malformed_keys() -> None:
    assert parse_key("not-a-key") is None
    assert parse_key("vcl_short_secret") is None
    assert parse_key("Bearer vcl_abcd1234_secret") is None
