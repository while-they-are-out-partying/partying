"""Tests for Question Bank CRUD, MCQ/MSQ rules, and Flexible CSV Import."""

import json
from app.models.question import Question
from tests.conftest import auth_header


def test_mcq_and_msq_validation(client, seeded_env):
    hdr = auth_header(seeded_env["tokens"]["setter1"])

    # Invalid MCQ with 2 answers -> rejected
    res = client.post(
        "/api/questions",
        headers=hdr,
        json={
            "question_text": "Invalid multi-answer MCQ test question prompt?",
            "option_a": "Opt 1",
            "option_b": "Opt 2",
            "option_c": "Opt 3",
            "option_d": "Opt 4",
            "question_type": "MCQ",
            "correct_answers": ["A", "B"],
            "topic": "Applied Cryptography",
            "difficulty": 0.5,
        },
    )
    assert res.status_code == 422

    # Valid MSQ with 2 answers -> accepted
    res = client.post(
        "/api/questions",
        headers=hdr,
        json={
            "question_text": "Which options are symmetric AEAD algorithms in TLS 1.3?",
            "option_a": "AES-256-GCM",
            "option_b": "RSA-2048",
            "option_c": "ChaCha20-Poly1305",
            "option_d": "MD5",
            "question_type": "MSQ",
            "correct_answers": ["A", "C"],
            "topic": "Applied Cryptography",
            "difficulty": 0.45,
        },
    )
    assert res.status_code == 201
    assert res.json()["question_type"] == "MSQ"
    assert res.json()["correct_answers"] == ["A", "C"]


def test_flexible_csv_import_arbitrary_headers_and_transaction(client, db_session, seeded_env):
    hdr = auth_header(seeded_env["tokens"]["admin"])
    setter_id = seeded_env["setters"][0].id

    # Arbitrary header names and reordered columns (10 valid per valid topic + 3 invalid + 1 duplicate)
    rows = [
        "subject_name,choice_type,opd,opc,opb,opa,answer,question,id,diff",
        'Algorithms & Complexity,MCQ,O(n^2),O(n),O(log n),O(1),C,"Unique linear scan complexity question?",CSV-901,0.3',
    ]
    for i in range(2, 11):
        rows.append(
            f'Algorithms & Complexity,MCQ,O(n^2),O(n),O(log n),O(1),C,"Unique algorithm complexity question variant {i}?",CSV-90{i}A,0.35'
        )
    rows.append(
        'Applied Cryptography,MSQ,Plain SHA,ChaCha20-Poly1305,ECB,AES-GCM,"A;C","Unique AEAD ciphers question?",CSV-902,0.7'
    )
    for i in range(2, 11):
        rows.append(
            f'Applied Cryptography,MCQ,MD5,SHA-1,DES,AES-256,D,"Unique cryptography cipher question variant {i}?",CSV-90{i}B,0.6'
        )
    rows.extend(
        [
            'Network Security,MCQ,D4,C3,B2,A1,"A,B","Invalid multi-answer MCQ row?",CSV-903,0.4',
            'Network Security,MCQ,D4,C3,B2,A1,Z,"Nonexistent option Z row?",CSV-904,0.4',
            'Network Security,MCQ,D4,C3,B2,A1,AC,"Ambiguous concatenated answer row?",CSV-905,0.4',
            'Algorithms & Complexity,MCQ,O(n^2),O(n),O(log n),O(1),C,"Unique linear scan complexity question?",CSV-906,0.3',
        ]
    )
    csv_content = "\n".join(rows) + "\n"

    # Step 1: Parse headers dynamically
    parse_res = client.post(
        "/api/questions/import/parse",
        headers=hdr,
        files={"file": ("arbitrary_schema.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert parse_res.status_code == 200
    parsed = parse_res.json()
    assert parsed["total_rows"] == 24
    assert "opa" in parsed["headers"]

    # Map explicitly using detected headers (custom mapping)
    mapping = {
        "external_id": "id",
        "question_text": "question",
        "option_a": "opa",
        "option_b": "opb",
        "option_c": "opc",
        "option_d": "opd",
        "correct_answers": "answer",
        "question_type": "choice_type",
        "topic": "subject_name",
        "difficulty": "diff",
        "explanation": None,
        "setter_ref": None,
    }
    config = {
        "default_difficulty": 0.5,
        "default_setter_id": setter_id,
        "answer_format": "auto_delimited",
    }

    # Step 4: Preview & Validation
    prev_res = client.post(
        "/api/questions/import/preview",
        headers=hdr,
        files={"file": ("arbitrary_schema.csv", csv_content.encode("utf-8"), "text/csv")},
        data={
            "mapping_json": json.dumps(mapping),
            "config_json": json.dumps(config),
        },
    )
    assert prev_res.status_code == 200
    prev = prev_res.json()
    assert prev["valid_count"] == 20
    assert prev["invalid_count"] == 3  # CSV-903, 904, 905
    assert prev["duplicate_count"] == 1  # CSV-906 duplicates CSV-901 text

    # Check row-level error reporting includes original CSV row numbers
    err_rows = {e["row_number"]: e for e in prev["validation_errors"]}
    assert {22, 23, 24, 25}.issubset(err_rows.keys())

    # Step 5: Commit valid rows transactionally
    before_count = db_session.query(Question).count()
    commit_res = client.post(
        "/api/questions/import/commit",
        headers=hdr,
        files={"file": ("arbitrary_schema.csv", csv_content.encode("utf-8"), "text/csv")},
        data={
            "mapping_json": json.dumps(mapping),
            "config_json": json.dumps(config),
        },
    )
    assert commit_res.status_code == 200
    summary = commit_res.json()
    assert summary["imported_count"] == 20
    assert summary["failed_count"] == 3
    assert summary["duplicate_count"] == 1
    assert db_session.query(Question).count() == before_count + 20

    # Ensure MSQ preserved
    msq = db_session.query(Question).filter(Question.external_id == "CSV-902").first()
    assert msq is not None
    assert msq.question_type == "MSQ"
    assert msq.correct_answers == ["A", "C"]


def test_csv_import_topic_minimum_ten_questions(client, db_session, seeded_env):
    hdr = auth_header(seeded_env["tokens"]["admin"])
    setter_id = seeded_env["setters"][0].id

    mapping = {
        "external_id": "id",
        "question_text": "question",
        "option_a": "opa",
        "option_b": "opb",
        "option_c": "opc",
        "option_d": "opd",
        "correct_answers": "answer",
        "question_type": "choice_type",
        "topic": "subject_name",
        "difficulty": "diff",
        "explanation": None,
        "setter_ref": None,
    }
    config = {
        "default_difficulty": 0.5,
        "default_setter_id": setter_id,
        "answer_format": "auto_delimited",
    }

    # Mixed CSV:
    # - Valid Topic Alpha: 10 valid rows -> imported
    # - Small Topic Beta: 9 valid rows -> 0 imported
    # - Almost Ten Gamma: 9 valid + 1 invalid row -> 0 imported
    rows = ["subject_name,choice_type,opa,opb,opc,opd,answer,question,id,diff"]
    for i in range(1, 11):
        rows.append(
            f'Valid Topic Alpha,MCQ,A1,B2,C3,D4,A,"Alpha topic valid question number {i}?",ALP-{i},0.4'
        )
    for i in range(1, 10):
        rows.append(
            f'Small Topic Beta,MCQ,A1,B2,C3,D4,B,"Beta topic valid question number {i}?",BET-{i},0.4'
        )
    for i in range(1, 10):
        rows.append(
            f'Almost Ten Gamma,MCQ,A1,B2,C3,D4,C,"Gamma topic valid question number {i}?",GAM-{i},0.4'
        )
    rows.append(
        'Almost Ten Gamma,MCQ,A1,B2,C3,D4,Z,"Gamma invalid option row 10?",GAM-10,0.4'
    )
    mixed_csv = "\n".join(rows) + "\n"

    prev_res = client.post(
        "/api/questions/import/preview",
        headers=hdr,
        files={"file": ("mixed_topics.csv", mixed_csv.encode("utf-8"), "text/csv")},
        data={"mapping_json": json.dumps(mapping), "config_json": json.dumps(config)},
    )
    assert prev_res.status_code == 200
    prev = prev_res.json()
    assert prev["valid_count"] == 10
    assert prev["invalid_count"] == 19
    assert [rt["topic"] for rt in prev["rejected_topics"]] == [
        "Almost Ten Gamma",
        "Small Topic Beta",
    ]

    before_count = db_session.query(Question).count()
    commit_res = client.post(
        "/api/questions/import/commit",
        headers=hdr,
        files={"file": ("mixed_topics.csv", mixed_csv.encode("utf-8"), "text/csv")},
        data={"mapping_json": json.dumps(mapping), "config_json": json.dumps(config)},
    )
    assert commit_res.status_code == 200
    committed = commit_res.json()
    assert committed["imported_count"] == 10
    assert committed["failed_count"] == 19
    assert db_session.query(Question).count() == before_count + 10
    assert (
        db_session.query(Question).filter(Question.topic == "Valid Topic Alpha").count()
        == 10
    )
    assert (
        db_session.query(Question).filter(Question.topic == "Small Topic Beta").count()
        == 0
    )
    assert (
        db_session.query(Question).filter(Question.topic == "Almost Ten Gamma").count()
        == 0
    )

    # Check import history detail & error CSV include topic rejection details
    hist_detail = client.get(
        f"/api/questions/import/history/{committed['batch_id']}", headers=hdr
    )
    assert hist_detail.status_code == 200
    detail = hist_detail.json()
    assert len(detail["rejected_topics"]) == 2
    assert len(detail["errors"]) == 19
    assert any(
        "minimum 10 required" in msg
        for err in detail["errors"]
        for msg in err["errors"]
    )

    err_csv = client.get(
        f"/api/questions/import/history/{committed['batch_id']}/errors-csv",
        headers=hdr,
    )
    assert err_csv.status_code == 200
    assert "Small Topic Beta" in err_csv.text
    assert "minimum 10 required" in err_csv.text

    # All-rejected CSV (< 10 in every topic) logs a rejected batch with 0 imported
    tiny_rows = ["subject_name,choice_type,opa,opb,opc,opd,answer,question,id,diff"]
    for i in range(1, 6):
        tiny_rows.append(
            f'Tiny Topic Delta,MCQ,A1,B2,C3,D4,A,"Delta tiny topic question {i}?",DEL-{i},0.5'
        )
    tiny_csv = "\n".join(tiny_rows) + "\n"

    tiny_commit = client.post(
        "/api/questions/import/commit",
        headers=hdr,
        files={"file": ("tiny_topic.csv", tiny_csv.encode("utf-8"), "text/csv")},
        data={"mapping_json": json.dumps(mapping), "config_json": json.dumps(config)},
    )
    assert tiny_commit.status_code == 200
    tiny_body = tiny_commit.json()
    assert tiny_body["status"] == "rejected"
    assert tiny_body["imported_count"] == 0
    assert tiny_body["failed_count"] == 5
    assert (
        db_session.query(Question).filter(Question.topic == "Tiny Topic Delta").count()
        == 0
    )

    hist_list = client.get("/api/questions/import/history", headers=hdr)
    assert hist_list.status_code == 200
    latest = hist_list.json()[0]
    assert latest["id"] == tiny_body["batch_id"]
    assert latest["status"] == "rejected"
    assert latest["rejected_topics"][0]["topic"] == "Tiny Topic Delta"


def test_csv_import_missing_required_mapping_rejected(client, db_session, seeded_env):
    hdr = auth_header(seeded_env["tokens"]["admin"])
    csv_content = "col1,col2\nHello,World\n"
    bad_mapping = {"question_text": "col1"}  # Missing options, answer, topic

    res = client.post(
        "/api/questions/import/commit",
        headers=hdr,
        files={"file": ("bad.csv", csv_content.encode("utf-8"), "text/csv")},
        data={"mapping_json": json.dumps(bad_mapping), "config_json": "{}"},
    )
    assert res.status_code == 422
