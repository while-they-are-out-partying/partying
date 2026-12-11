"""Tests for Celery + Redis + Mailpit exam-start center email notifications."""

from datetime import timedelta, timezone
from unittest.mock import MagicMock

from app.config import get_settings
from app.database import utcnow
from app.models.paper import ExamStartNotification
from app.services import email_service, notification_service
from app.services.offline_service import verify_compact_release_token
from app.tasks import notifications as notification_tasks
from tests.conftest import auth_header


def test_exam_start_notifications_authorized_unauthorized_and_dedup(
    client, db_session, seeded_env, monkeypatch
):
    sent_messages = []

    def fake_send_email(to_email: str, subject: str, body: str) -> None:
        sent_messages.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setattr(notification_service, "send_email", fake_send_email)

    admin_hdr = auth_header(seeded_env["tokens"]["admin"])
    trustee_hdrs = [auth_header(t) for t in seeded_env["tokens"]["trustees"]]
    center1_user, center1_obj = seeded_env["centers"][0]
    center2_user, center2_obj = seeded_env["centers"][1]

    # Generate 1 paper
    gen_res = client.post(
        "/api/papers/generate",
        headers=admin_hdr,
        json={"count": 1, "title_prefix": "Mail Notification Exam", "seed": 313},
    )
    assert gen_res.status_code == 201
    paper_id = gen_res.json()["papers"][0]["id"]

    # Assign Center 1 in the future (+30 mins) -> should NOT be due yet
    future_iso = (utcnow() + timedelta(minutes=30)).replace(microsecond=0).isoformat() + "Z"
    asn1 = client.post(
        f"/api/papers/{paper_id}/assign",
        headers=admin_hdr,
        json={"center_id": center1_obj.id, "scheduled_release_at": future_iso},
    )
    assert asn1.status_code == 201
    req1_id = asn1.json()["release_request_id"]

    not_due = notification_service.process_exam_start_notification(db_session, req1_id)
    assert not_due["status"] == "not_due"
    assert len(sent_messages) == 0

    # Simulate exam start time reached with only 1/3 trustee approvals -> unauthorized alert email
    assert (
        client.post(
            f"/api/trustees/approvals/{req1_id}/approve", headers=trustee_hdrs[0]
        ).status_code
        == 200
    )

    after_start = utcnow() + timedelta(minutes=35)
    unauth_res = notification_service.process_exam_start_notification(
        db_session, req1_id, authoritative_now=after_start
    )
    assert unauth_res["status"] == "sent"
    assert unauth_res["notification_type"] == "unauthorized"
    assert unauth_res["recipient_email"] == center1_user.email
    assert len(sent_messages) == 1
    assert "NOT authorized" in sent_messages[0]["body"]
    assert "1 / 3" in sent_messages[0]["body"]
    assert "Compact CBOR Release Token" not in sent_messages[0]["body"]

    # Re-running while still unauthorized does NOT duplicate email
    dup_unauth = notification_service.process_exam_start_notification(
        db_session, req1_id, authoritative_now=after_start + timedelta(seconds=15)
    )
    assert dup_unauth["status"] == "already_sent"
    assert len(sent_messages) == 1

    # Remaining 2 trustees approve -> sends authorized update email
    assert (
        client.post(
            f"/api/trustees/approvals/{req1_id}/approve", headers=trustee_hdrs[1]
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/trustees/approvals/{req1_id}/approve", headers=trustee_hdrs[2]
        ).status_code
        == 200
    )
    auth_followup = notification_service.process_exam_start_notification(
        db_session, req1_id, authoritative_now=after_start + timedelta(seconds=30)
    )
    assert auth_followup["status"] == "sent"
    assert auth_followup["notification_type"] == "authorized"
    assert auth_followup["compact_token_b64u"] is not None
    assert len(sent_messages) == 2
    assert "3 / 3" in sent_messages[1]["body"]
    assert "Compact CBOR Release Token" in sent_messages[1]["body"]
    assert auth_followup["compact_token_b64u"] in sent_messages[1]["body"]
    verified_payload = verify_compact_release_token(
        auth_followup["compact_token_b64u"],
        expected_paper_id=paper_id,
        expected_center_id=center1_obj.id,
        expected_release_request_id=req1_id,
        authoritative_now=after_start + timedelta(seconds=30),
    )
    assert verified_payload["paper_id"] == paper_id

    # Assign Center 2 with past release time and 3/3 approvals -> Beat sweep sends authorized mail once
    past_iso = (utcnow() - timedelta(seconds=10)).replace(microsecond=0).isoformat() + "Z"
    asn2 = client.post(
        f"/api/papers/{paper_id}/assign",
        headers=admin_hdr,
        json={"center_id": center2_obj.id, "scheduled_release_at": past_iso},
    )
    assert asn2.status_code == 201
    req2_id = asn2.json()["release_request_id"]
    for idx in range(3):
        assert (
            client.post(
                f"/api/trustees/approvals/{req2_id}/approve",
                headers=trustee_hdrs[idx],
            ).status_code
            == 200
        )

    sweep1 = notification_service.process_due_exam_notifications(
        db_session, authoritative_now=after_start + timedelta(seconds=45)
    )
    assert sweep1["sent"] == 1
    assert len(sent_messages) == 3
    assert sent_messages[2]["to"] == center2_user.email
    assert "Authorized" in sent_messages[2]["subject"]
    assert "Compact CBOR Release Token" in sent_messages[2]["body"]
    assert sweep1["results"][1]["compact_token_b64u"] in sent_messages[2]["body"]

    # Second sweep sends nothing
    sweep2 = notification_service.process_due_exam_notifications(
        db_session, authoritative_now=after_start + timedelta(seconds=60)
    )
    assert sweep2["sent"] == 0
    assert len(sent_messages) == 3

    assert db_session.query(ExamStartNotification).count() == 2


def test_celery_task_scheduling_and_smtp_mailpit_delivery(
    db_session, seeded_env, monkeypatch
):
    # Verify Celery schedule helper passes release_request_id and UTC ETA
    mock_apply = MagicMock()
    mock_apply.return_value.id = "celery-task-123"
    monkeypatch.setattr(
        notification_tasks.send_exam_start_notification, "apply_async", mock_apply
    )

    monkeypatch.setenv("CELERY_ENABLED", "true")
    get_settings.cache_clear()
    try:
        scheduled_dt = utcnow().replace(microsecond=0) + timedelta(minutes=5)
        task_id = notification_tasks.schedule_exam_start_notification(42, scheduled_dt)
        assert task_id == "celery-task-123"
        mock_apply.assert_called_once_with(
            args=[42],
            eta=scheduled_dt.replace(tzinfo=timezone.utc),
            retry=False,
        )
    finally:
        monkeypatch.setenv("CELERY_ENABLED", "false")
        get_settings.cache_clear()

    # Verify Celery task functions run using SessionLocal
    monkeypatch.setattr(notification_tasks, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)
    beat_res = notification_tasks.check_due_exam_notifications()
    assert beat_res["checked"] == 0
    assert beat_res["sent"] == 0

    # Verify SMTP helper targets configured Mailpit host/port and sends EmailMessage
    captured_smtp = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            captured_smtp["host"] = host
            captured_smtp["port"] = port
            captured_smtp["timeout"] = timeout

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def send_message(self, msg):
            captured_smtp["to"] = msg["To"]
            captured_smtp["from"] = msg["From"]
            captured_smtp["subject"] = msg["Subject"]
            captured_smtp["body"] = msg.get_content()

    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    email_service.send_email(
        "center1@ghostpaper.local",
        "Test Mailpit Subject",
        "Test Mailpit Body",
    )
    assert captured_smtp["host"] == "localhost"
    assert captured_smtp["port"] == 1025
    assert captured_smtp["to"] == "center1@ghostpaper.local"
    assert captured_smtp["subject"] == "Test Mailpit Subject"
    assert "Test Mailpit Body" in captured_smtp["body"]
