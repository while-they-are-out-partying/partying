"""Cryptographic primitives: Ed25519, AES-256-GCM, HKDF-SHA256, and key management."""

import base64
import hashlib
import os
from typing import Tuple

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.config import get_settings


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(data_b64: str) -> bytes:
    return base64.b64decode(data_b64.encode("ascii"))


def b64u_e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64u_d(data_b64u: str) -> bytes:
    pad = "=" * (-len(data_b64u) % 4)
    return base64.urlsafe_b64decode((data_b64u + pad).encode("ascii"))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hkdf_derive(ikm: bytes, salt: bytes, info: bytes, length: int = 32) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=salt,
        info=info,
    ).derive(ikm)


def _master_key_bytes() -> bytes:
    settings = get_settings()
    return hashlib.sha256(settings.SERVER_MASTER_KEY.encode("utf-8")).digest()


def derive_wrapping_key(context: bytes) -> bytes:
    return hkdf_derive(
        ikm=_master_key_bytes(),
        salt=b"ghostpaper-wrap-salt-v1",
        info=context,
        length=32,
    )


def encrypt_secret_at_rest(plaintext: bytes, context: bytes) -> str:
    key = derive_wrapping_key(context)
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext, context)
    return f"{b64e(nonce)}:{b64e(ct)}"


def decrypt_secret_at_rest(token: str, context: bytes) -> bytes:
    nonce_b64, ct_b64 = token.split(":", 1)
    key = derive_wrapping_key(context)
    return AESGCM(key).decrypt(b64d(nonce_b64), b64d(ct_b64), context)


def generate_ed25519_keypair() -> Tuple[str, bytes]:
    """Generate a random Ed25519 keypair. Returns (public_key_b64, private_raw_32bytes)."""
    priv = Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    priv_raw = priv.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return b64e(pub_raw), priv_raw


def _authority_keypair(seed_b64: str, context: bytes) -> Tuple[Ed25519PrivateKey, str]:
    if seed_b64:
        seed = b64d(seed_b64)
        if len(seed) != 32:
            seed = hashlib.sha256(seed).digest()
    else:
        seed = hkdf_derive(
            ikm=_master_key_bytes(),
            salt=b"ghostpaper-authority-seed-v1",
            info=context,
            length=32,
        )
    priv = Ed25519PrivateKey.from_private_bytes(seed)
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return priv, b64e(pub_raw)


def get_release_authority_keypair() -> Tuple[Ed25519PrivateKey, str]:
    settings = get_settings()
    return _authority_keypair(
        settings.AUTHORITY_SIGNING_SEED_B64, b"ghostpaper-release-authority"
    )


def get_audit_authority_keypair() -> Tuple[Ed25519PrivateKey, str]:
    settings = get_settings()
    return _authority_keypair(
        settings.AUDIT_CHECKPOINT_SEED_B64, b"ghostpaper-audit-checkpoint-authority"
    )


def sign_ed25519(private_key_raw: bytes, message: bytes) -> str:
    priv = Ed25519PrivateKey.from_private_bytes(private_key_raw)
    sig = priv.sign(message)
    return b64e(sig)


def sign_ed25519_key(priv: Ed25519PrivateKey, message: bytes) -> bytes:
    return priv.sign(message)


def verify_ed25519(public_key_b64: str, message: bytes, signature_b64: str) -> bool:
    try:
        pub = Ed25519PublicKey.from_public_bytes(b64d(public_key_b64))
        pub.verify(b64d(signature_b64), message)
        return True
    except Exception:
        return False


def verify_ed25519_raw(public_key_b64: str, message: bytes, signature_raw: bytes) -> bool:
    try:
        pub = Ed25519PublicKey.from_public_bytes(b64d(public_key_b64))
        pub.verify(signature_raw, message)
        return True
    except Exception:
        return False


def aes_gcm_encrypt(key: bytes, plaintext: bytes, aad: bytes) -> Tuple[str, str]:
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext, aad)
    return b64e(ct), b64e(nonce)


def aes_gcm_decrypt(key: bytes, ct_b64: str, nonce_b64: str, aad: bytes) -> bytes:
    return AESGCM(key).decrypt(b64d(nonce_b64), b64d(ct_b64), aad)


def derive_paper_key(shamir_secret: bytes, time_secret: bytes, paper_id: int) -> bytes:
    """Derive 256-bit AES-GCM paper key from both Shamir secret and Time-Release secret."""
    return hkdf_derive(
        ikm=shamir_secret + time_secret,
        salt=f"ghostpaper-paper-salt-{paper_id}".encode("utf-8"),
        info=b"ghostpaper-paper-aes256-gcm-v1",
        length=32,
    )


def derive_center_wrap_mask(
    center_credential_secret: bytes,
    paper_id: int,
    center_id: int,
    release_request_id: int,
) -> bytes:
    """Derive 32-byte key mask binding a compact release token to a specific center & request."""
    return hkdf_derive(
        ikm=center_credential_secret,
        salt=f"p:{paper_id}|c:{center_id}|r:{release_request_id}".encode("utf-8"),
        info=b"ghostpaper-center-wrap-v1",
        length=32,
    )


def xor_bytes(a: bytes, b: bytes) -> bytes:
    if len(a) != len(b):
        raise ValueError("Byte strings must have equal length for XOR")
    return bytes(x ^ y for x, y in zip(a, b))
