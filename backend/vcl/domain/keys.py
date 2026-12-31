"""API key format, hashing, and constant-time verification."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

KEY_PATTERN = re.compile(r"^vcl_([A-Za-z0-9]{8})_([A-Za-z0-9_-]+)$")
PREFIX_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"


@dataclass(frozen=True, slots=True)
class IssuedKey:
    plaintext: str
    prefix: str
    secret_hash: str


@dataclass(frozen=True, slots=True)
class ParsedKey:
    plaintext: str
    prefix: str
    secret: str


def hash_secret(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def hashes_match(stored_hash: str, candidate_hash: str) -> bool:
    return hmac.compare_digest(stored_hash, candidate_hash)


def generate_prefix() -> str:
    return "".join(secrets.choice(PREFIX_ALPHABET) for _ in range(8))


def issue_key() -> IssuedKey:
    prefix = generate_prefix()
    secret = secrets.token_urlsafe(32)
    plaintext = f"vcl_{prefix}_{secret}"
    return IssuedKey(plaintext=plaintext, prefix=prefix, secret_hash=hash_secret(plaintext))


def parse_key(raw: str) -> ParsedKey | None:
    value = raw.strip()
    match = KEY_PATTERN.fullmatch(value)
    if match is None:
        return None
    prefix, secret = match.group(1), match.group(2)
    if not secret:
        return None
    return ParsedKey(plaintext=value, prefix=prefix, secret=secret)


def extract_bearer(authorization: str | None) -> str | None:
    if authorization is None:
        return None
    scheme, _, remainder = authorization.partition(" ")
    if scheme.lower() != "bearer" or not remainder.strip():
        return None
    return remainder.strip()
