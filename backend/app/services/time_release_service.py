"""Simulated independent Time-Release Service enforcing scheduled UTC release gates.

Security Note / Trust Assumptions:
- In this hackathon prototype, the Time-Release Service runs as a logically isolated
  authority module deriving its sealing key independently from `TIME_RELEASE_KEY_SEED_B64`
  (or HKDF context `ghostpaper-time-release-authority`).
- It strictly checks the authoritative server UTC clock (`utcnow()`), never trusting any
  client/browser clock.
- Limitation: A single-server simulation is NOT trustless time-lock cryptography (such as
  VDFs, threshold drand witness encryption, or an external HSM/MPC time oracle). A root
  compromise of the backend host could access the sealing key before the scheduled time.
"""

import hashlib
import os
from datetime import datetime
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings
from app.database import utcnow
from app.services.cryptography_service import b64d, b64e, hkdf_derive


class PrematureReleaseError(Exception):
    """Raised when release is attempted before the scheduled UTC release time."""


class TimeReleaseError(Exception):
    """Raised when time-release sealing or unsealing fails."""


def _time_release_key() -> bytes:
    settings = get_settings()
    if settings.TIME_RELEASE_KEY_SEED_B64:
        raw = b64d(settings.TIME_RELEASE_KEY_SEED_B64)
        if len(raw) == 32:
            return raw
        return hashlib.sha256(raw).digest()
    master = hashlib.sha256(settings.SERVER_MASTER_KEY.encode("utf-8")).digest()
    return hkdf_derive(
        ikm=master,
        salt=b"ghostpaper-time-release-salt-v1",
        info=b"ghostpaper-time-release-authority",
        length=32,
    )


def seal_time_secret(paper_id: int, time_secret: bytes) -> str:
    """Encrypt the paper's time-release secret under the Time-Release Service key."""
    key = _time_release_key()
    nonce = os.urandom(12)
    aad = f"time-release:paper:{paper_id}".encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, time_secret, aad)
    return f"{b64e(nonce)}:{b64e(ct)}"


def release_time_secret(
    paper_id: int,
    scheduled_release_at: datetime,
    sealed_secret: str,
    authoritative_now: datetime | None = None,
) -> bytes:
    """Release the time-release secret ONLY if authoritative server UTC >= scheduled_release_at."""
    now = authoritative_now if authoritative_now is not None else utcnow()
    # Normalize timezone awareness if an aware UTC datetime was passed in tests
    if now.tzinfo is not None:
        now = now.replace(tzinfo=None)
    if scheduled_release_at.tzinfo is not None:
        scheduled_release_at = scheduled_release_at.replace(tzinfo=None)

    if now < scheduled_release_at:
        remaining = int((scheduled_release_at - now).total_seconds())
        raise PrematureReleaseError(
            f"Premature release rejected: scheduled release is at "
            f"{scheduled_release_at.isoformat()}Z ({remaining}s remaining on server UTC clock)."
        )

    try:
        nonce_b64, ct_b64 = sealed_secret.split(":", 1)
        key = _time_release_key()
        aad = f"time-release:paper:{paper_id}".encode("utf-8")
        return AESGCM(key).decrypt(b64d(nonce_b64), b64d(ct_b64), aad)
    except Exception as exc:
        raise TimeReleaseError(f"Failed to unseal time-release secret: {exc}") from exc


def get_trust_assumptions() -> dict:
    return {
        "mode": "simulated_independent_time_authority",
        "authoritative_clock": "server_utc",
        "browser_clock_trusted": False,
        "limitations": [
            "Simulated single-server time-release service is not trustless time-lock cryptography.",
            "Does not defend against a privileged host/root attacker who controls the server master key.",
            "Offline PWA devices rely on a short-lived signed release token issued only at/after server release time; completely disconnected devices without hardware TPM clocks cannot independently enforce real-time clocks.",
        ],
    }
