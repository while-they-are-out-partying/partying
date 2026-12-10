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

    # Arbitrary header names and reordered columns
    csv_content = (
        "subject_name,choice_type,opd,opc,opb,opa,answer,question,id,diff\n"
        'Algorithms & Complexity,MCQ,O(n^2),O(n),O(log n),O(1),C,"Unique linear scan complexity question?",CSV-901,0.3\n'
        'Applied Cryptography,MSQ,Plain SHA,ChaCha20-Poly1305,ECB,AES-GCM,"A;C","Unique AEAD ciphers question?",CSV-902,0.7\n'
        'Network Security,MCQ,D4,C3,B2,A1,"A,B","Invalid multi-answer MCQ row?",CSV-903,0.4\n'
        'Network Security,MCQ,D4,C3,B2,A1,Z,"Nonexistent option Z row?",CSV-904,0.4\n'
        'Network Security,MCQ,D4,C3,B2,A1,AC,"Ambiguous concatenated answer row?",CSV-905,0.4\n'
        'Algorithms & Complexity,MCQ,O(n^2),O(n),O(log n),O(1),C,"Unique linear scan complexity question?",CSV-906,0.3\n'
    )

    # Step 1: Parse headers dynamically
    parse_res = client.post(
        "/api/questions/import/parse",
        headers=hdr,
        files={"file": ("arbitrary_schema.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert parse_res.status_code == 200
    parsed = parse_res.json()
    assert parsed["total_rows"] == 6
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
    assert prev["valid_count"] == 2
    assert prev["invalid_count"] == 3  # rows 4, 5, 6 (CSV-903, 904, 905)
    assert prev["duplicate_count"] == 1  # CSV-906 duplicates CSV-901 text

    # Check row-level error reporting includes original CSV row numbers
    err_rows = {e["row_number"]: e for e in prev["validation_errors"]}
    assert 4 in err_rows and 5 in err_rows and 6 in err_rows and 7 in err_rows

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
    assert summary["imported_count"] == 2
    assert summary["failed_count"] == 3
    assert summary["duplicate_count"] == 1
    assert db_session.query(Question).count() == before_count + 2

    # Ensure MSQ preserved
    msq = db_session.query(Question).filter(Question.external_id == "CSV-902").first()
    assert msq is not None
    assert msq.question_type == "MSQ"
    assert msq.correct_answers == ["A", "C"]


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
