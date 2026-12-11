"""Flexible header-agnostic CSV question import service."""

import csv
import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.question import Question, QuestionImportBatch
from app.models.user import User, UserRole
from app.services.audit_service import record_audit_event
from app.utils.text_norm import normalize_question_text, normalized_question_hash

MAX_CSV_BYTES = 10 * 1024 * 1024  # 10 MB
MIN_QUESTIONS_PER_TOPIC = 10

APP_FIELDS = [
    {"key": "question_text", "label": "Question Text", "required": True},
    {"key": "option_a", "label": "Option A", "required": True},
    {"key": "option_b", "label": "Option B", "required": True},
    {"key": "option_c", "label": "Option C", "required": True},
    {"key": "option_d", "label": "Option D", "required": True},
    {"key": "correct_answers", "label": "Correct Answer(s)", "required": True},
    {"key": "question_type", "label": "Question Type (MCQ/MSQ)", "required": False},
    {"key": "topic", "label": "Subject / Topic", "required": True},
    {"key": "explanation", "label": "Explanation", "required": False},
    {"key": "difficulty", "label": "Difficulty (0.0 - 1.0)", "required": False},
    {"key": "external_id", "label": "External Question ID", "required": False},
    {"key": "setter_ref", "label": "Setter Email or ID", "required": False},
]

# Non-binding alias suggestions for UI convenience (always user-overridable)
HEADER_SUGGESTION_ALIASES: Dict[str, List[str]] = {
    "external_id": ["id", "qid", "question_id", "external_id", "ext_id"],
    "question_text": ["question", "question_text", "prompt", "stem", "text", "body"],
    "option_a": ["opa", "option_a", "opt_a", "a", "choice_a"],
    "option_b": ["opb", "option_b", "opt_b", "b", "choice_b"],
    "option_c": ["opc", "option_c", "opt_c", "c", "choice_c"],
    "option_d": ["opd", "option_d", "opt_d", "d", "choice_d"],
    "correct_answers": ["answer", "correct_answer", "correct_answers", "ans", "key"],
    "question_type": ["choice_type", "question_type", "type", "qtype", "format"],
    "topic": ["subject_name", "subject", "topic", "category", "domain"],
    "explanation": ["explanation", "rationale", "solution", "exp"],
    "difficulty": ["difficulty", "diff", "b_value", "level"],
    "setter_ref": ["setter", "setter_email", "setter_id", "author", "created_by"],
}


class CSVImportError(Exception):
    """Raised when CSV parsing or mapping configuration is invalid."""


def decode_csv_bytes(raw_bytes: bytes) -> Tuple[str, str]:
    if not raw_bytes:
        raise CSVImportError("Uploaded CSV file is empty.")
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise CSVImportError("CSV file exceeds maximum allowed size of 10 MB.")

    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise CSVImportError("Unable to decode CSV file using UTF-8 or Latin-1 encodings.")


def parse_csv_rows(raw_bytes: bytes) -> Dict[str, Any]:
    """Parse raw CSV bytes into detected headers and indexed non-empty rows."""
    text, encoding = decode_csv_bytes(raw_bytes)
    try:
        reader = csv.reader(io.StringIO(text))
        all_rows = list(reader)
    except csv.Error as exc:
        raise CSVImportError(f"Malformed CSV format: {exc}") from exc

    if not all_rows:
        raise CSVImportError("CSV file contains no rows.")

    raw_headers = [h.strip() for h in all_rows[0]]
    if not raw_headers or all(h == "" for h in raw_headers):
        raise CSVImportError("CSV header row is empty.")
    if len(set(raw_headers)) != len(raw_headers):
        raise CSVImportError(
            "CSV contains duplicate column headers. Please ensure every column header is unique."
        )

    parsed_rows: List[Dict[str, Any]] = []
    for idx, row_vals in enumerate(all_rows[1:], start=2):
        # Skip completely blank rows
        if not row_vals or all(str(v).strip() == "" for v in row_vals):
            continue
        row_dict: Dict[str, str] = {}
        for col_idx, header in enumerate(raw_headers):
            val = row_vals[col_idx].strip() if col_idx < len(row_vals) else ""
            row_dict[header] = val
        parsed_rows.append({"row_number": idx, "data": row_dict})

    if not parsed_rows:
        raise CSVImportError("CSV contains headers but zero non-empty data rows.")

    return {
        "headers": raw_headers,
        "rows": parsed_rows,
        "total_rows": len(parsed_rows),
        "preview_rows": [r["data"] for r in parsed_rows[:5]],
        "encoding": encoding,
        "suggested_mapping": suggest_column_mapping(raw_headers),
        "app_fields": APP_FIELDS,
    }


def suggest_column_mapping(headers: List[str]) -> Dict[str, Optional[str]]:
    """Produce non-binding header suggestions; user can override any mapping."""
    norm_to_header = {
        re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_"): h for h in headers
    }
    suggestions: Dict[str, Optional[str]] = {}
    used_headers = set()
    for field_key, aliases in HEADER_SUGGESTION_ALIASES.items():
        matched = None
        for alias in aliases:
            candidate = norm_to_header.get(alias)
            if candidate and candidate not in used_headers:
                matched = candidate
                used_headers.add(candidate)
                break
        suggestions[field_key] = matched
    return suggestions


def normalize_question_type(raw_val: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    if raw_val is None or not str(raw_val).strip():
        return None, "Question type is missing"
    val = str(raw_val).strip().lower()
    if val in ("mcq", "single", "single_choice", "multiple_choice", "scq"):
        return "MCQ", None
    if val in ("msq", "multi", "multiple_select", "multi_select"):
        return "MSQ", None
    return None, f"Invalid question type '{raw_val}'; expected MCQ or MSQ"


def parse_answer_tokens(
    raw_answer: Optional[str], answer_format: str = "auto_delimited"
) -> Tuple[List[str], Optional[str]]:
    """Parse and normalize answer representations to sorted ['A', 'B', 'C', 'D'] tokens.

    Rejects ambiguous inputs (e.g. 'AC' under auto_delimited) instead of guessing silently.
    """
    if raw_answer is None or not str(raw_answer).strip():
        return [], "Correct answer(s) cannot be empty"

    text = str(raw_answer).strip()
    valid_opts = {"A", "B", "C", "D"}
    tokens: List[str] = []

    # JSON array support e.g. ["A", "C"]
    if text.startswith("[") and text.endswith("]"):
        try:
            loaded = json.loads(text)
            if not isinstance(loaded, list):
                return [], f"Ambiguous JSON answer format '{text}'"
            tokens = [str(item).strip().upper() for item in loaded]
        except json.JSONDecodeError:
            return [], f"Malformed JSON array in answer '{text}'"
    elif answer_format == "concatenated_letters" and re.fullmatch(r"[A-Da-d]+", text):
        tokens = list(text.upper())
    elif answer_format == "numeric_1_to_4":
        num_map = {"1": "A", "2": "B", "3": "C", "4": "D"}
        parts = [p.strip() for p in re.split(r"[,;|/]+", text) if p.strip()]
        for p in parts:
            if p not in num_map:
                return [], f"Invalid numeric option '{p}' (expected 1-4)"
            tokens.append(num_map[p])
    else:
        # auto_delimited: accept single letter OR explicitly delimited A,C / A;C / A|C
        if re.fullmatch(r"[A-Za-z]", text):
            tokens = [text.upper()]
        elif any(sep in text for sep in (",", ";", "|")):
            tokens = [
                p.strip().upper()
                for p in re.split(r"[,;|]+", text)
                if p.strip()
            ]
        else:
            return [], (
                f"Ambiguous answer format '{text}'. Use single letter (A), delimited "
                "letters (A,C or A;C), JSON array ([\"A\",\"C\"]), or switch Answer Format rule."
            )

    if not tokens:
        return [], "No answer options extracted"

    invalid = [t for t in tokens if t not in valid_opts]
    if invalid:
        return [], f"Answer refers to nonexistent option(s): {', '.join(invalid)} (valid: A, B, C, D)"

    # Preserve deterministic order A..D without duplicates
    deduped = sorted(set(tokens))
    return deduped, None


def validate_mapping_configuration(
    headers: List[str],
    mapping: Dict[str, Optional[str]],
    config: Dict[str, Any],
) -> List[str]:
    errors: List[str] = []
    header_set = set(headers)

    required_fields = [
        "question_text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "correct_answers",
        "topic",
    ]
    for req in required_fields:
        col = mapping.get(req)
        if not col:
            errors.append(f"Required field '{req}' is not mapped to any CSV column.")
        elif col not in header_set:
            errors.append(f"Mapped column '{col}' for '{req}' does not exist in CSV headers.")

    if not mapping.get("question_type") and not config.get("default_question_type"):
        errors.append(
            "Field 'question_type' is not mapped and no default question type was selected."
        )

    # Ensure one CSV column is not mapped to two distinct application fields
    reverse_map: Dict[str, List[str]] = {}
    for app_field, csv_col in mapping.items():
        if csv_col:
            if csv_col not in header_set:
                errors.append(f"Mapped column '{csv_col}' does not exist in CSV headers.")
            reverse_map.setdefault(csv_col, []).append(app_field)

    for csv_col, fields in reverse_map.items():
        if len(fields) > 1:
            errors.append(
                f"CSV column '{csv_col}' cannot be mapped to multiple fields ({', '.join(fields)})."
            )

    return errors


def preview_csv_import(
    db: Session,
    raw_bytes: bytes,
    mapping: Dict[str, Optional[str]],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Validate and normalize all CSV rows without mutating MySQL."""
    parsed = parse_csv_rows(raw_bytes)
    headers = parsed["headers"]
    mapping_errors = validate_mapping_configuration(headers, mapping, config)
    if mapping_errors:
        raise CSVImportError(" ".join(mapping_errors))

    default_qtype = config.get("default_question_type")
    if default_qtype:
        norm_def, qtype_err = normalize_question_type(default_qtype)
        if qtype_err:
            raise CSVImportError(qtype_err)
        default_qtype = norm_def

    default_difficulty = float(config.get("default_difficulty", 0.5))
    if not (0.0 <= default_difficulty <= 1.0):
        raise CSVImportError("Default difficulty must be between 0.0 and 1.0.")

    default_setter_id = config.get("default_setter_id")
    answer_format = config.get("answer_format", "auto_delimited")

    # Preload setters and existing questions for fast duplicate & reference checking
    setters = db.query(User).filter(User.role == UserRole.QUESTION_SETTER).all()
    setter_by_email = {u.email.lower(): u for u in setters}
    setter_by_id = {str(u.id): u for u in setters}
    if default_setter_id is not None:
        if str(default_setter_id) not in setter_by_id:
            # Allow admin fallback only if explicitly passed an active user id, else validate
            fallback_user = db.query(User).filter(User.id == int(default_setter_id)).first()
            if not fallback_user:
                raise CSVImportError(f"Default setter ID {default_setter_id} does not exist.")
            setter_by_id[str(fallback_user.id)] = fallback_user

    existing_hashes = {
        row[0] for row in db.query(Question.normalized_hash).all()
    }
    existing_ext_ids = {
        row[0] for row in db.query(Question.external_id).filter(Question.external_id.isnot(None)).all()
    }

    batch_hashes = set()
    batch_ext_ids = set()

    preview_items: List[Dict[str, Any]] = []
    validation_errors: List[Dict[str, Any]] = []
    valid_count = 0
    invalid_count = 0
    duplicate_count = 0

    def get_val(row_data: Dict[str, str], field: str) -> str:
        col = mapping.get(field)
        return row_data.get(col, "").strip() if col else ""

    for row_obj in parsed["rows"]:
        row_num = row_obj["row_number"]
        data = row_obj["data"]
        row_errors: List[str] = []

        q_text = get_val(data, "question_text")
        opt_a = get_val(data, "option_a")
        opt_b = get_val(data, "option_b")
        opt_c = get_val(data, "option_c")
        opt_d = get_val(data, "option_d")
        raw_ans = get_val(data, "correct_answers")
        topic = get_val(data, "topic")
        explanation = get_val(data, "explanation") or None
        external_id = get_val(data, "external_id") or None

        if not q_text:
            row_errors.append("Question text is empty")
        if not opt_a or not opt_b or not opt_c or not opt_d:
            row_errors.append("All four options (A, B, C, D) must be non-empty")
        if not topic:
            row_errors.append("Subject/topic is empty")

        # Question type
        raw_qtype = get_val(data, "question_type") if mapping.get("question_type") else None
        if raw_qtype:
            q_type, qtype_err = normalize_question_type(raw_qtype)
            if qtype_err:
                row_errors.append(qtype_err)
        elif default_qtype:
            q_type = default_qtype
        else:
            q_type = None
            row_errors.append("Question type missing and no default configured")

        # Correct answers
        answers, ans_err = parse_answer_tokens(raw_ans, answer_format=answer_format)
        if ans_err:
            row_errors.append(ans_err)
        elif q_type == "MCQ" and len(answers) != 1:
            row_errors.append(
                f"MCQ must have exactly 1 correct answer, got {len(answers)} ({','.join(answers)})"
            )
        elif q_type == "MSQ" and len(answers) < 1:
            row_errors.append("MSQ must have at least 1 correct answer")

        # Difficulty
        raw_diff = get_val(data, "difficulty") if mapping.get("difficulty") else ""
        if raw_diff:
            try:
                difficulty = float(raw_diff)
                if not (0.0 <= difficulty <= 1.0):
                    row_errors.append(f"Difficulty {difficulty} must be between 0 and 1")
            except ValueError:
                difficulty = default_difficulty
                row_errors.append(f"Difficulty '{raw_diff}' is not a valid number")
        else:
            difficulty = default_difficulty

        # Setter resolution
        setter_user: Optional[User] = None
        raw_setter = get_val(data, "setter_ref") if mapping.get("setter_ref") else ""
        if raw_setter:
            setter_user = setter_by_email.get(raw_setter.lower()) or setter_by_id.get(raw_setter)
            if not setter_user:
                row_errors.append(f"Mapped setter '{raw_setter}' was not found")
        elif default_setter_id is not None:
            setter_user = setter_by_id.get(str(default_setter_id))
        else:
            row_errors.append("Setter is not mapped and no default setter was selected")

        # Duplicate checks
        is_duplicate = False
        dup_reasons: List[str] = []
        norm_hash = normalized_question_hash(q_text) if q_text else ""
        if norm_hash:
            if norm_hash in existing_hashes:
                is_duplicate = True
                dup_reasons.append("Question text matches an existing question in MySQL")
            elif norm_hash in batch_hashes:
                is_duplicate = True
                dup_reasons.append("Duplicate question text within this CSV upload")

        if external_id:
            if external_id in existing_ext_ids:
                is_duplicate = True
                dup_reasons.append(f"External ID '{external_id}' already exists in MySQL")
            elif external_id in batch_ext_ids:
                is_duplicate = True
                dup_reasons.append(f"Duplicate external ID '{external_id}' within CSV upload")

        if row_errors:
            status = "invalid"
            invalid_count += 1
            validation_errors.append(
                {
                    "row_number": row_num,
                    "status": "invalid",
                    "errors": row_errors,
                    "question_preview": q_text[:100],
                    "topic": topic,
                }
            )
        elif is_duplicate:
            status = "duplicate"
            duplicate_count += 1
            validation_errors.append(
                {
                    "row_number": row_num,
                    "status": "duplicate",
                    "errors": dup_reasons,
                    "question_preview": q_text[:100],
                    "topic": topic,
                }
            )
        else:
            status = "valid"
            valid_count += 1
            if norm_hash:
                batch_hashes.add(norm_hash)
            if external_id:
                batch_ext_ids.add(external_id)

        preview_items.append(
            {
                "row_number": row_num,
                "status": status,
                "errors": row_errors + dup_reasons,
                "normalized": {
                    "external_id": external_id,
                    "question_text": q_text,
                    "option_a": opt_a,
                    "option_b": opt_b,
                    "option_c": opt_c,
                    "option_d": opt_d,
                    "question_type": q_type,
                    "correct_answers": answers,
                    "explanation": explanation,
                    "topic": topic,
                    "difficulty": round(difficulty, 4),
                    "setter_id": setter_user.id if setter_user else None,
                    "setter_name": setter_user.name if setter_user else None,
                    "normalized_hash": norm_hash,
                },
            }
        )

    # Enforce minimum questions per topic across candidate valid rows in this CSV
    topic_valid_counts: Dict[str, int] = {}
    for item in preview_items:
        if item["status"] == "valid":
            topic_name = item["normalized"]["topic"]
            topic_valid_counts[topic_name] = topic_valid_counts.get(topic_name, 0) + 1

    rejected_topics = {
        topic_name: cnt
        for topic_name, cnt in topic_valid_counts.items()
        if cnt < MIN_QUESTIONS_PER_TOPIC
    }

    if rejected_topics:
        for item in preview_items:
            if item["status"] == "valid":
                topic_name = item["normalized"]["topic"]
                if topic_name in rejected_topics:
                    cnt = rejected_topics[topic_name]
                    msg = (
                        f"Topic '{topic_name}' has only {cnt} valid question(s) in this CSV "
                        f"(minimum {MIN_QUESTIONS_PER_TOPIC} required); no questions from this topic were imported."
                    )
                    item["status"] = "invalid"
                    item["errors"].append(msg)
                    valid_count -= 1
                    invalid_count += 1

        validation_errors = [
            {
                "row_number": item["row_number"],
                "status": item["status"],
                "errors": item["errors"],
                "question_preview": item["normalized"]["question_text"][:100],
                "topic": item["normalized"]["topic"],
            }
            for item in preview_items
            if item["status"] in ("invalid", "duplicate")
        ]

    rejected_topics_summary = [
        {
            "topic": topic_name,
            "valid_count": cnt,
            "required_count": MIN_QUESTIONS_PER_TOPIC,
        }
        for topic_name, cnt in sorted(rejected_topics.items())
    ]

    return {
        "total_rows": len(parsed["rows"]),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "duplicate_count": duplicate_count,
        "min_questions_per_topic": MIN_QUESTIONS_PER_TOPIC,
        "rejected_topics": rejected_topics_summary,
        "rows": preview_items,
        "validation_errors": validation_errors,
    }


def commit_csv_import(
    db: Session,
    actor: User,
    filename: str,
    raw_bytes: bytes,
    mapping: Dict[str, Optional[str]],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Transactionally insert validated non-duplicate questions and store import history."""
    preview = preview_csv_import(db, raw_bytes, mapping, config)

    valid_rows = [r for r in preview["rows"] if r["status"] == "valid"]
    batch_status = "completed" if valid_rows else "rejected"
    stored_config = dict(config)
    if preview["rejected_topics"]:
        stored_config["rejected_topics"] = preview["rejected_topics"]

    try:
        batch = QuestionImportBatch(
            uploaded_by_id=actor.id,
            filename=filename,
            column_mapping=mapping,
            import_config=stored_config,
            total_rows=preview["total_rows"],
            imported_count=len(valid_rows),
            failed_count=preview["invalid_count"],
            duplicate_count=preview["duplicate_count"],
            errors_json=preview["validation_errors"],
            status=batch_status,
        )
        db.add(batch)
        db.flush()

        for item in valid_rows:
            norm = item["normalized"]
            q = Question(
                external_id=norm["external_id"],
                question_text=norm["question_text"],
                normalized_hash=norm["normalized_hash"],
                option_a=norm["option_a"],
                option_b=norm["option_b"],
                option_c=norm["option_c"],
                option_d=norm["option_d"],
                question_type=norm["question_type"],
                correct_answers=norm["correct_answers"],
                explanation=norm["explanation"],
                topic=norm["topic"],
                difficulty=norm["difficulty"],
                setter_id=norm["setter_id"],
                import_batch_id=batch.id,
                is_active=True,
            )
            db.add(q)

        record_audit_event(
            db,
            actor=actor,
            action="csv_import_commit",
            entity_type="question_import_batch",
            entity_id=batch.id,
            metadata={
                "filename": filename,
                "total_rows": preview["total_rows"],
                "imported": len(valid_rows),
                "failed": preview["invalid_count"],
                "duplicates": preview["duplicate_count"],
                "rejected_topics": preview["rejected_topics"],
            },
        )
        db.commit()
        db.refresh(batch)
    except Exception as exc:
        db.rollback()
        raise CSVImportError(f"Database transaction rolled back during CSV import: {exc}") from exc

    return {
        "batch_id": batch.id,
        "filename": batch.filename,
        "total_rows": batch.total_rows,
        "imported_count": batch.imported_count,
        "failed_count": batch.failed_count,
        "duplicate_count": batch.duplicate_count,
        "rejected_topics": preview["rejected_topics"],
        "validation_errors": batch.errors_json,
        "status": batch.status,
        "created_at": batch.created_at,
    }


def generate_sample_csv() -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "external_id",
            "question_text",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "correct_answer",
            "question_type",
            "topic",
            "difficulty",
            "explanation",
        ]
    )
    writer.writerow(
        [
            "SAMPLE-101",
            "What is the time complexity of binary search on a sorted array of n elements?",
            "O(1)",
            "O(log n)",
            "O(n)",
            "O(n log n)",
            "B",
            "MCQ",
            "Algorithms & Complexity",
            "0.35",
            "Binary search halves the search interval on each comparison.",
        ]
    )
    writer.writerow(
        [
            "SAMPLE-102",
            "Which of the following cryptographic primitives provide authenticated encryption?",
            "AES-256-GCM",
            "ECB mode AES",
            "ChaCha20-Poly1305",
            "Plain SHA-256",
            "A,C",
            "MSQ",
            "Applied Cryptography",
            "0.62",
            "AES-GCM and ChaCha20-Poly1305 provide both confidentiality and integrity.",
        ]
    )
    return output.getvalue()


def generate_error_report_csv(errors: List[Dict[str, Any]]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["row_number", "status", "topic", "errors", "question_preview"])
    for err in errors:
        writer.writerow(
            [
                err.get("row_number"),
                err.get("status"),
                err.get("topic", ""),
                " | ".join(err.get("errors", [])),
                err.get("question_preview", ""),
            ]
        )
    return output.getvalue()
