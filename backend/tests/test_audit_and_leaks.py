"""Tests for Audit Hash Chain, Signed Checkpoints, Offline Event Sync, and Leak Detection."""

from app.database import utcnow
from app.models.audit import AuditCheckpoint, AuditLog
from app.models.paper import Paper
from app.models.question import Question
from app.services.cryptography_service import decrypt_secret_at_rest, sign_ed25519
from tests.conftest import auth_header


def test_audit_verification_and_tamper_detection(client, db_session, seeded_env):
    auditor_hdr = auth_header(seeded_env["tokens"]["auditor"])

    # Clean chain passes verification
    res_ok = client.post("/api/audit/verify", headers=auditor_hdr)
    assert res_ok.status_code == 200
    assert res_ok.json()["valid"] is True
    assert res_ok.json()["first_failure_log_id"] is None

    # Simulate tampering on earliest audit log
    tamper_res = client.post("/api/audit/simulate-tampering", headers=auditor_hdr, json={})
    assert tamper_res.status_code == 200
    tampered_id = tamper_res.json()["tampered_log_id"]

    res_fail = client.post("/api/audit/verify", headers=auditor_hdr)
    assert res_fail.status_code == 200
    body = res_fail.json()
    assert body["valid"] is False
    assert body["first_failure_log_id"] == tampered_id
    assert len(body["affected_events"]) >= 1

    # Corrupt checkpoint signature via simulate-tampering and verify detection
    cp = db_session.query(AuditCheckpoint).first()
    res_cp_tamper = client.post(
        "/api/audit/simulate-tampering",
        headers=auditor_hdr,
        json={"target_type": "checkpoint", "checkpoint_id": cp.id},
    )
    assert res_cp_tamper.status_code == 200
    assert res_cp_tamper.json()["tampered_checkpoint_id"] == cp.id

    res_cp = client.post("/api/audit/verify", headers=auditor_hdr)
    assert len(res_cp.json()["checkpoint_failures"]) >= 1


def test_simulate_tampering_targets_non_seed_and_specific_spots(client, db_session, seeded_env):
    auditor_hdr = auth_header(seeded_env["tokens"]["auditor"])

    # Create additional audit log entries so the chain has multiple events after system_seed
    client.post("/api/audit/verify", headers=auditor_hdr)
    client.post("/api/audit/checkpoints", headers=auditor_hdr)

    logs = db_session.query(AuditLog).order_by(AuditLog.id.asc()).all()
    assert len(logs) >= 3
    seed_id = logs[0].id
    middle_id = logs[len(logs) // 2].id

    # Default random strategy prefers non-seeding entries
    rand_res = client.post("/api/audit/simulate-tampering", headers=auditor_hdr, json={})
    assert rand_res.status_code == 200
    assert rand_res.json()["tampered_log_id"] != seed_id

    # Specific log ID + tamper_field='action'
    spec_res = client.post(
        "/api/audit/simulate-tampering",
        headers=auditor_hdr,
        json={"log_id": middle_id, "tamper_field": "action"},
    )
    assert spec_res.status_code == 200
    assert spec_res.json()["tampered_log_id"] == middle_id
    assert spec_res.json()["tamper_field"] == "action"

    verify_res = client.post("/api/audit/verify", headers=auditor_hdr)
    assert verify_res.status_code == 200
    assert verify_res.json()["valid"] is False

    # Also corrupt checkpoint and check tamper-status
    cp_res = client.post(
        "/api/audit/simulate-tampering",
        headers=auditor_hdr,
        json={"target_type": "checkpoint"},
    )
    assert cp_res.status_code == 200

    status_res = client.get("/api/audit/tamper-status", headers=auditor_hdr)
    assert status_res.status_code == 200
    assert status_res.json()["has_active_tampering"] is True
    assert status_res.json()["active_count"] >= 2

    # Revert all simulated tampering and verify chain is intact again
    revert_res = client.post("/api/audit/revert-tampering", headers=auditor_hdr)
    assert revert_res.status_code == 200
    assert revert_res.json()["reverted_count"] >= 2

    status_after = client.get("/api/audit/tamper-status", headers=auditor_hdr)
    assert status_after.status_code == 200
    assert status_after.json()["has_active_tampering"] is False

    verify_restored = client.post("/api/audit/verify", headers=auditor_hdr)
    assert verify_restored.status_code == 200
    assert verify_restored.json()["valid"] is True
    assert verify_restored.json()["first_failure_log_id"] is None
    assert verify_restored.json()["checkpoint_failures"] == []

    # Missing log ID returns 404
    missing_res = client.post(
        "/api/audit/simulate-tampering",
        headers=auditor_hdr,
        json={"log_id": 999999},
    )
    assert missing_res.status_code == 404


def test_offline_event_sync_and_duplicate_detection(client, db_session, seeded_env):
    admin_hdr = auth_header(seeded_env["tokens"]["admin"])
    center_user, center_obj = seeded_env["centers"][0]
    center_hdr = auth_header(seeded_env["tokens"]["centers"][0])

    # Generate & assign paper
    gen_res = client.post(
        "/api/papers/generate",
        headers=admin_hdr,
        json={"count": 1, "title_prefix": "Offline Sync Exam", "seed": 99},
    )
    paper_id = gen_res.json()["papers"][0]["id"]
    client.post(
        f"/api/papers/{paper_id}/assign",
        headers=admin_hdr,
        json={
            "center_id": center_obj.id,
            "scheduled_release_at": utcnow().isoformat() + "Z",
        },
    )

    priv_raw = decrypt_secret_at_rest(
        center_obj.private_key_enc, f"center-key:{center_user.id}".encode("utf-8")
    )
    ts_iso = utcnow().replace(microsecond=0).isoformat() + "Z"
    ev_uuid = "offline-ev-001"
    msg = f"{ev_uuid}|{center_obj.id}|{paper_id}|offline_unlocked|{ts_iso}".encode("utf-8")
    sig_b64 = sign_ed25519(priv_raw, msg)

    payload = {
        "center_id": center_obj.id,
        "events": [
            {
                "event_uuid": ev_uuid,
                "paper_id": paper_id,
                "event_type": "offline_unlocked",
                "client_timestamp": ts_iso,
                "signature_b64": sig_b64,
                "metadata": {"token_bytes": 120},
            },
            {
                "event_uuid": "offline-ev-bad-sig",
                "paper_id": paper_id,
                "event_type": "offline_unlocked",
                "client_timestamp": ts_iso,
                "signature_b64": "invalidbase64sig==",
                "metadata": {},
            },
        ],
    }

    sync1 = client.post("/api/offline/sync-events", headers=center_hdr, json=payload)
    assert sync1.status_code == 200
    assert sync1.json()["accepted"] == 1
    assert sync1.json()["rejected"] == 1

    # Re-sending valid event must detect duplicate cleanly
    sync2 = client.post(
        "/api/offline/sync-events",
        headers=center_hdr,
        json={"center_id": center_obj.id, "events": [payload["events"][0]]},
    )
    assert sync2.status_code == 200
    assert sync2.json()["duplicates"] == 1


def test_leak_detection_mixed_source_modified_decoy_and_setter_memory(
    client, db_session, seeded_env
):
    admin_hdr = auth_header(seeded_env["tokens"]["admin"])
    auditor_hdr = auth_header(seeded_env["tokens"]["auditor"])

    # Generate 2 distinct papers
    gen = client.post(
        "/api/papers/generate",
        headers=admin_hdr,
        json={"count": 2, "title_prefix": "Leak Test Paper", "seed": 202},
    )
    assert gen.status_code == 201
    p1_id = gen.json()["papers"][0]["id"]
    p2_id = gen.json()["papers"][1]["id"]

    p1 = db_session.query(Paper).filter(Paper.id == p1_id).first()
    p2 = db_session.query(Paper).filter(Paper.id == p2_id).first()
    p1_qs = [pq.question for pq in p1.paper_questions]
    p2_qs = [pq.question for pq in p2.paper_questions]

    used_q_ids = {q.id for q in p1_qs} | {q.id for q in p2_qs}
    unpublished_q = (
        db_session.query(Question).filter(~Question.id.in_(used_q_ids)).first()
    )

    # Craft a mixed-source leak:
    # - 3 exact from Paper 1
    # - 2 slightly modified (~10% word edit) from Paper 2
    # - 1 unpublished bank question (setter-memory candidate)
    # - 1 completely fabricated unmatched question
    def tweak_10pct(text: str) -> str:
        words = text.split()
        if len(words) >= 6:
            words[2] = "revised"
            words[-2] = "variant"
        return " ".join(words)

    mod1 = tweak_10pct(p2_qs[0].question_text)
    mod2 = tweak_10pct(p2_qs[1].question_text)
    assert mod1 != p2_qs[0].question_text
    assert mod2 != p2_qs[1].question_text

    leaked_lines = [
        f"1. {p1_qs[0].question_text}",
        f"2. {p1_qs[1].question_text}",
        f"3. {p1_qs[2].question_text}",
        f"4. {mod1}",
        f"5. {mod2}",
        f"6. {unpublished_q.question_text}",
        "7. What is the boiling point of liquid nitrogen on Mars in Kelvin during summer?",
    ]

    res = client.post(
        "/api/leaks/upload/analyze",
        headers=auditor_hdr,
        data={"title": "Mixed Leak Test", "raw_text": "\n\n".join(leaked_lines)},
    )
    assert res.status_code == 201, res.text
    report = res.json()
    assert report["total_leaked_questions"] == 7
    assert report["exact_matches"] == 3
    assert report["modified_matches"] >= 2
    assert report["summary"]["is_mixed_source"] is True

    suspected_pids = {sp["paper_id"] for sp in report["summary"]["suspected_papers"]}
    assert p1_id in suspected_pids and p2_id in suspected_pids

    classifications = [m["classification"] for m in report["matches"]]
    assert "setter_memory_candidate" in classifications
    assert classifications[-1] in ("unmatched", "decoy_candidate")
    # Every match has structured evidence
    for m in report["matches"]:
        assert "alternative_explanations" in m["evidence"]
