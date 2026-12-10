"""3-of-5 Shamir Secret Sharing over GF(256) with AES field polynomial."""

import hashlib
import os
from typing import List, Tuple

# Precomputed GF(2^8) log/exp tables for generator 3 with AES polynomial 0x11B
_EXP = [0] * 512
_LOG = [0] * 256

def _init_gf256() -> None:
    x = 1
    for i in range(255):
        _EXP[i] = x
        _LOG[x] = i
        # Multiply x by 3 (0x03) mod 0x11B in GF(2^8): (x << 1) ^ x
        x2 = x << 1
        if x2 & 0x100:
            x2 ^= 0x11B
        x = x2 ^ x
    for i in range(255, 512):
        _EXP[i] = _EXP[i - 255]

_init_gf256()


def gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def gf_inv(a: int) -> int:
    if a == 0:
        raise ZeroDivisionError("Zero has no multiplicative inverse in GF(256)")
    return _EXP[255 - _LOG[a]]


def gf_div(a: int, b: int) -> int:
    if b == 0:
        raise ZeroDivisionError("Division by zero in GF(256)")
    if a == 0:
        return 0
    return _EXP[(_LOG[a] - _LOG[b]) % 255]


def _eval_poly(coeffs: List[int], x: int) -> int:
    y = 0
    for coeff in reversed(coeffs):
        y = gf_mul(y, x) ^ coeff
    return y


def split_secret(
    secret: bytes, threshold: int = 3, num_shares: int = 5
) -> List[Tuple[int, bytes]]:
    """Split arbitrary byte secret into `num_shares` with `threshold`-of-`num_shares` recovery."""
    if not (2 <= threshold <= num_shares <= 255):
        raise ValueError("Invalid Shamir threshold or share count")
    if not secret:
        raise ValueError("Secret cannot be empty")

    shares = [bytearray(len(secret)) for _ in range(num_shares)]
    for byte_idx, secret_byte in enumerate(secret):
        # Random polynomial of degree (threshold - 1) with constant term secret_byte
        coeffs = [secret_byte] + list(os.urandom(threshold - 1))
        for share_pos in range(num_shares):
            x = share_pos + 1
            shares[share_pos][byte_idx] = _eval_poly(coeffs, x)

    return [(i + 1, bytes(shares[i])) for i in range(num_shares)]


def reconstruct_secret(shares: List[Tuple[int, bytes]]) -> bytes:
    """Reconstruct secret via Lagrange interpolation at x=0 over GF(256)."""
    if not shares:
        raise ValueError("No shares provided")
    xs = [s[0] for s in shares]
    if len(set(xs)) != len(xs):
        raise ValueError("Duplicate share indices cannot be used for reconstruction")
    if any(x <= 0 or x > 255 for x in xs):
        raise ValueError("Share indices must be in 1..255")

    length = len(shares[0][1])
    if any(len(s[1]) != length for s in shares):
        raise ValueError("All shares must have identical byte length")

    # Precompute Lagrange basis weights at x=0 for each share i
    weights = []
    for i, xi in enumerate(xs):
        num = 1
        den = 1
        for j, xj in enumerate(xs):
            if i == j:
                continue
            num = gf_mul(num, xj)
            den = gf_mul(den, xi ^ xj)
        weights.append(gf_div(num, den))

    result = bytearray(length)
    for byte_idx in range(length):
        val = 0
        for (_, share_bytes), w in zip(shares, weights):
            val ^= gf_mul(share_bytes[byte_idx], w)
        result[byte_idx] = val

    return bytes(result)


def share_commitment(share_index: int, share_bytes: bytes) -> str:
    """Compute SHA-256 commitment for share integrity verification."""
    return hashlib.sha256(f"{share_index}:".encode("utf-8") + share_bytes).hexdigest()


def verify_share_commitment(
    share_index: int, share_bytes: bytes, expected_commitment: str
) -> bool:
    return share_commitment(share_index, share_bytes) == expected_commitment
