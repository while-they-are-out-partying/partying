"""Tests for Difficulty-Balanced Paper Generation & Constraint Enforcement."""

from collections import Counter
from app.models.paper import Paper
from app.models.question import Question
from tests.conftest import auth_header


def test_generate_balanced_papers_constraints(client, db_session, seeded_env):
    hdr = auth_header(seeded_env["tokens"]["admin"])
    res = client.post(
        "/api/papers/generate",
        headers=hdr,
        json={"count": 3, "title_prefix": "Balanced Batch", "seed": 12345},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["validation_passed"] is True
    assert len(data["papers"]) == 3

    # Verify spreads <= 0.5 at theta in {-1, 0, +1}
    for theta_key in ("-1", "0", "1"):
        assert data["spreads"][theta_key] <= 0.5

    # Inspect each persisted paper in DB
    for p_summary in data["papers"]:
        paper = db_session.query(Paper).filter(Paper.id == p_summary["id"]).first()
        assert paper is not None
        assert len(paper.paper_questions) == 90

        q_ids = [pq.question_id for pq in paper.paper_questions]
        assert len(set(q_ids)) == 90  # no duplicates

        questions = [pq.question for pq in paper.paper_questions]
        topic_counts = Counter(q.topic for q in questions)
        assert len(topic_counts) == 10
        assert all(cnt == 9 for cnt in topic_counts.values())

        setter_counts = Counter(q.setter_id for q in questions)
        assert max(setter_counts.values()) <= 6

        # Confirm both MCQ and MSQ exist
        qtypes = Counter(q.question_type for q in questions)
        assert qtypes["MCQ"] > 0 and qtypes["MSQ"] > 0

        # Confirm 5 Shamir trustee shares were stored
        assert len(paper.trustee_shares) == 5
        assert paper.encrypted_payload_b64 is not None


def test_generate_paper_fails_when_topics_insufficient(client, db_session, seeded_env):
    hdr = auth_header(seeded_env["tokens"]["admin"])
    # Deactivate all questions in one topic so only 9 topics remain eligible
    db_session.query(Question).filter(Question.topic == "Applied Cryptography").update(
        {"is_active": False}
    )
    db_session.commit()

    res = client.post(
        "/api/papers/generate",
        headers=hdr,
        json={"count": 1, "title_prefix": "Should Fail"},
    )
    assert res.status_code == 422
    assert "10 topics" in res.json()["detail"]
