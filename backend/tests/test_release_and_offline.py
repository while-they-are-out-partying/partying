"""Tests for Shamir 3-of-5, Ed25519 Trustee Approvals, Time-Release Gate, and Offline <=200B CBOR Token."""

from datetime import timedelta
from app.database import utcnow
from app.models.paper import Assignment
from app.services.cryptography_service import (
    aes_gcm_decrypt,
    derive_paper_key,
    generate_ed25519_keypair,
    sign_ed25519,
)
from app.services.offline_service import (
    CompactTokenError,
    verify_compact_release_token,
)
from app.services.shamir_service import reconstruct_secret, split_secret
from tests.conftest import auth_header


def test_shamir_3_of_5_reconstruction():
    secret = b"0123456789abcdef0123456789abcdef"
    shares = split_secret(secret, threshold=3, num_shares=5)
    assert len(shares) == 5
    # Any 3 reconstruct exact secret
    assert reconstruct_secret([shares[0], shares[2], shares[4]]) == secret
    assert reconstruct_secret([shares[1], shares[3], shares[4]]) == secret
    # 2 shares do not reconstruct secret
    assert reconstruct_secret([shares[0], shares[1]]) != secret


def test_release_workflow_trustees_time_gate_and_offline_token(client, db_session, seeded_env):
    admin_hdr = auth_header(seeded_env["tokens"]["admin"])
    center1_hdr = auth_header(seeded_env["tokens"]["centers"][0])
    center2_hdr = auth_header(seeded_env["tokens"]["centers"][1])
    center1_id = seeded_env["centers"][0][1].id
    trustee_hdrs = [auth_header(t) for t in seeded_env["tokens"]["trustees"]]

    # 1. Generate 1 paper
    gen_res = client.post(
        "/api/papers/generate",
        headers=admin_hdr,
        json={"count": 1, "title_prefix": "Secure Release Exam", "seed": 77},
    )
    assert gen_res.status_code == 201
    paper_id = gen_res.json()["papers"][0]["id"]

    # 2. Assign to Center 1 with future scheduled release (+1 hour)
    future_release = (utcnow() + timedelta(hours=1)).replace(microsecond=0).isoformat() + "Z"
    asn_res = client.post(
        f"/api/papers/{paper_id}/assign",
        headers=admin_hdr,
        json={"center_id": center1_id, "scheduled_release_at": future_release},
    )
    assert asn_res.status_code == 201
    rel_req_id = asn_res.json()["release_request_id"]
    asn_id = asn_res.json()["id"]

    # Center 1 can pre-position encrypted package BEFORE release, without plaintext
    prep_res = client.get(f"/api/centers/{center1_id}/assigned-paper", headers=center1_hdr)
    assert prep_res.status_code == 200
    pkg = prep_res.json()["assignments"][0]
    assert pkg["encrypted_payload_b64"] is not None
    assert pkg["compact_token_b64u"] is None
    assert "questions" not in pkg

    # Center 2 CANNOT access Center 1's assigned package
    unauth_prep = client.get(f"/api/centers/{center1_id}/assigned-paper", headers=center2_hdr)
    assert unauth_prep.status_code == 403

    # 3. Only 2 trustee approvals -> insufficient
    assert client.post(f"/api/trustees/approvals/{rel_req_id}/approve", headers=trustee_hdrs[0]).status_code == 200
    assert client.post(f"/api/trustees/approvals/{rel_req_id}/approve", headers=trustee_hdrs[1]).status_code == 200

    # Duplicate approval by Trustee 1 -> rejected
    dup_res = client.post(f"/api/trustees/approvals/{rel_req_id}/approve", headers=trustee_hdrs[0])
    assert dup_res.status_code == 400

    # Invalid Ed25519 signature by Trustee 3 -> rejected
    _, wrong_priv = generate_ed25519_keypair()
    bad_sig = sign_ed25519(wrong_priv, b"forged-message")
    bad_sig_res = client.post(
        f"/api/trustees/approvals/{rel_req_id}/approve",
        headers=trustee_hdrs[2],
        json={"custom_signature_b64": bad_sig},
    )
    assert bad_sig_res.status_code == 400

    # Authorization with only 2 approvals -> rejected
    auth_2 = client.post(
        f"/api/release/{paper_id}/authorize",
        headers=admin_hdr,
        json={"center_id": center1_id},
    )
    assert auth_2.status_code == 400

    # 4. 3rd valid trustee approval satisfies 3-of-5 Shamir threshold
    app3 = client.post(f"/api/trustees/approvals/{rel_req_id}/approve", headers=trustee_hdrs[2])
    assert app3.status_code == 200
    assert app3.json()["shamir_reconstructed"] is True

    # 5. Premature release BEFORE scheduled UTC time -> rejected (403)
    premature = client.post(
        f"/api/release/{paper_id}/authorize",
        headers=admin_hdr,
        json={"center_id": center1_id},
    )
    assert premature.status_code == 403
    assert "Premature release rejected" in premature.json()["detail"]

    # Premature retrieval by Center 1 -> rejected (403)
    prem_ret = client.post(
        f"/api/release/{paper_id}/retrieve",
        headers=center1_hdr,
        json={"center_id": center1_id},
    )
    assert prem_ret.status_code == 403

    # 6. Verify that unauthorized DB tampering of scheduled_release_at is caught by assignment integrity
    asn_obj = db_session.query(Assignment).filter(Assignment.id == asn_id).first()
    orig_dt = asn_obj.scheduled_release_at
    asn_obj.scheduled_release_at = utcnow() - timedelta(minutes=2)
    db_session.commit()

    tamper_check = client.post(
        f"/api/papers/assignments/{asn_id}/verify", headers=admin_hdr
    )
    assert tamper_check.status_code == 200
    assert tamper_check.json()["valid"] is False

    tamper_auth = client.post(
        f"/api/release/{paper_id}/authorize",
        headers=admin_hdr,
        json={"center_id": center1_id},
    )
    assert tamper_auth.status_code == 400
    assert "integrity" in tamper_auth.json()["detail"].lower()

    # Restore original signed timestamp on Assignment 1
    asn_obj.scheduled_release_at = orig_dt
    db_session.commit()

    # 7. Create a second assignment to Center 2 scheduled cleanly at release time (now - 5s)
    center2_id = seeded_env["centers"][1][1].id
    ready_release = (utcnow() - timedelta(seconds=5)).replace(microsecond=0).isoformat() + "Z"
    asn2_res = client.post(
        f"/api/papers/{paper_id}/assign",
        headers=admin_hdr,
        json={"center_id": center2_id, "scheduled_release_at": ready_release},
    )
    assert asn2_res.status_code == 201
    rel_req2_id = asn2_res.json()["release_request_id"]

    # Attempting to reuse Trustee 1's approval signature from Request 1 on Request 2 fails
    from app.models.paper import Approval

    app1_sig = (
        db_session.query(Approval)
        .filter(Approval.release_request_id == rel_req_id)
        .first()
        .signature_b64
    )
    reuse_res = client.post(
        f"/api/trustees/approvals/{rel_req2_id}/approve",
        headers=trustee_hdrs[0],
        json={"custom_signature_b64": app1_sig},
    )
    assert reuse_res.status_code == 400

    # Approve Request 2 cleanly with 3 distinct trustees
    for idx in range(3):
        assert (
            client.post(
                f"/api/trustees/approvals/{rel_req2_id}/approve",
                headers=trustee_hdrs[idx],
            ).status_code
            == 200
        )

    # Now authorization for Center 2 succeeds and issues <=200-byte CBOR compact token!
    auth_ok = client.post(
        f"/api/release/{paper_id}/authorize",
        headers=admin_hdr,
        json={"center_id": center2_id},
    )
    assert auth_ok.status_code == 200, auth_ok.text
    token_data = auth_ok.json()
    assert token_data["compact_token_bytes"] <= 200
    token_b64u = token_data["compact_token_b64u"]

    # Verify compact token via API and check exact byte measurement
    vt_res = client.post(
        "/api/offline/verify-token",
        headers=center2_hdr,
        json={
            "compact_token_b64u": token_b64u,
            "paper_id": paper_id,
            "center_id": center2_id,
            "release_request_id": rel_req2_id,
        },
    )
    assert vt_res.status_code == 200
    assert vt_res.json()["valid"] is True
    assert vt_res.json()["byte_size"] <= 200

    # Tampered token or wrong center ID is rejected
    tampered_token = token_b64u[:-3] + "AAA"
    assert (
        client.post(
            "/api/offline/verify-token",
            headers=center2_hdr,
            json={"compact_token_b64u": tampered_token},
        ).status_code
        == 400
    )

    try:
        verify_compact_release_token(token_b64u, expected_center_id=9999)
        assert False, "Expected CompactTokenError for mismatched center_id"
    except CompactTokenError:
        pass

    # Center 1 cannot retrieve Center 2's authorized release
    wrong_ret = client.post(
        f"/api/release/{paper_id}/retrieve",
        headers=center1_hdr,
        json={"center_id": center2_id},
    )
    assert wrong_ret.status_code == 403

    # Center 2 retrieves full 90-question decrypted paper
    ret_ok = client.post(
        f"/api/release/{paper_id}/retrieve",
        headers=center2_hdr,
        json={"center_id": center2_id, "compact_token_b64u": token_b64u},
    )
    assert ret_ok.status_code == 200
    paper_json = ret_ok.json()
    assert paper_json["question_count"] == 90
    assert len(paper_json["questions"]) == 90
