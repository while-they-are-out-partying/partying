"""Tests for JWT Authentication, RBAC enforcement, 3,000-question seed distribution, and Time-Secret dependency."""

from collections import Counter
from app.services.cryptography_service import aes_gcm_decrypt, derive_paper_key
from app.services.paper_generator import PaperGenerationError
from scripts.generate_sample_questions import generate_synthetic_questions
from tests.conftest import auth_header


def test_auth_and_rbac_enforcement(client, seeded_env):
    # Unauthenticated request returns 401
    assert client.get("/api/questions").status_code == 401
    assert client.get("/api/audit/logs").status_code == 401

    # Login endpoint works with valid demo credentials
    login_res = client.post(
        "/api/auth/login",
        json={"email": "admin@ghostpaper.local", "password": "TestPass!2026"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

    # Setter cannot access admin-only paper generation or auditor-only leak analysis
    setter1_hdr = auth_header(seeded_env["tokens"]["setter1"])
    assert (
        client.post(
            "/api/papers/generate", headers=setter1_hdr, json={"count": 1}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/leaks/upload/analyze",
            headers=setter1_hdr,
            data={"title": "x", "raw_text": "1. hello"},
        ).status_code
        == 403
    )

    # Setter 1 cannot view or edit Setter 2's question
    setter2_hdr = auth_header(seeded_env["tokens"]["setter2"])
    s2_list = client.get("/api/questions", headers=setter2_hdr).json()["items"]
    assert len(s2_list) > 0
    s2_qid = s2_list[0]["id"]
    assert client.get(f"/api/questions/{s2_qid}", headers=setter1_hdr).status_code == 403
    assert (
        client.put(
            f"/api/questions/{s2_qid}",
            headers=setter1_hdr,
            json={"difficulty": 0.9},
        ).status_code
        == 403
    )


def test_3000_seed_dataset_distribution():
    items = generate_synthetic_questions(num_setters=40, questions_per_setter=75, seed=2026)
    assert len(items) == 3000
    topic_counts = Counter(q["topic"] for q in items)
    setter_counts = Counter(q["setter_index"] for q in items)
    qtype_counts = Counter(q["question_type"] for q in items)

    assert len(topic_counts) == 10
    assert all(c == 300 for c in topic_counts.values())
    assert len(setter_counts) == 40
    assert all(c == 75 for c in setter_counts.values())
    assert qtype_counts["MCQ"] > 0 and qtype_counts["MSQ"] > 0
    assert all(0.0 <= q["difficulty"] <= 1.0 for q in items)


def test_decryption_fails_without_time_release_secret():
    shamir_secret = b"A" * 32
    real_time_secret = b"B" * 32
    wrong_time_secret = b"C" * 32

    from app.services.cryptography_service import aes_gcm_encrypt

    real_key = derive_paper_key(shamir_secret, real_time_secret, paper_id=10)
    ct, nonce = aes_gcm_encrypt(real_key, b'{"paper":"secret"}', b"paper:10")

    wrong_key = derive_paper_key(shamir_secret, wrong_time_secret, paper_id=10)
    failed = False
    try:
        aes_gcm_decrypt(wrong_key, ct, nonce, b"paper:10")
    except Exception:
        failed = True
    assert failed is True
