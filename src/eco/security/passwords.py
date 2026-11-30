"""Password hashing with scrypt (standard library, memory-hard).

Stored format: scrypt$<n>$<r>$<p>$<salt_hex>$<hash_hex>.
The verifier validates encoded parameters before invoking scrypt so a corrupt
or tampered database record cannot request unbounded CPU or memory.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

N, R, P = 2**15, 8, 1
MIN_N, MAX_N = 2**10, 2**15
MAX_R, MAX_P = 8, 4
SALT_BYTES, KEY_BYTES = 16, 32
MIN_LENGTH, MAX_LENGTH = 10, 256


class WeakPasswordError(ValueError):
    pass


def validate_password(password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise WeakPasswordError(f"Password must be at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        raise WeakPasswordError(f"Password must be at most {MAX_LENGTH} characters.")


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p,
                          dklen=KEY_BYTES, maxmem=128 * n * r * 2 + 2**20)


def _parse_hash(stored: str) -> tuple[int, int, int, bytes, bytes] | None:
    try:
        scheme, raw_n, raw_r, raw_p, salt_hex, hash_hex = stored.split("$")
        if scheme != "scrypt":
            return None
        n, r, p = int(raw_n), int(raw_r), int(raw_p)
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(hash_hex)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None

    if (n < MIN_N or n > MAX_N or n & (n - 1) != 0
            or r < 1 or r > MAX_R or p < 1 or p > MAX_P
            or len(salt) != SALT_BYTES or len(expected) != KEY_BYTES):
        return None
    return n, r, p, salt, expected


def hash_password(password: str) -> str:
    validate_password(password)
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _derive(password, salt, N, R, P)
    return f"scrypt${N}${R}${P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if not isinstance(password, str) or len(password) > MAX_LENGTH:
        return False
    parsed = _parse_hash(stored)
    if parsed is None:
        return False
    n, r, p, salt, expected = parsed
    try:
        actual = _derive(password, salt, n, r, p)
    except (ValueError, TypeError, OverflowError, OSError):
        return False
    return hmac.compare_digest(actual, expected)


def needs_rehash(stored: str) -> bool:
    parsed = _parse_hash(stored)
    if parsed is None:
        return True
    n, r, p, _, _ = parsed
    return (n, r, p) != (N, R, P)
