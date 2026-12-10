"""Pytest fixtures providing isolated DB sessions and FastAPI TestClient."""

import os
import sys
import tempfile
from typing import Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# In pytest, use TEST_DATABASE_URL if provided (e.g. a live MySQL test instance);
# otherwise isolate test runs to a temporary file-backed engine before importing app.main.
_DEFAULT_TEST_DB = os.path.join(tempfile.gettempdir(), "ghostpaper_pytest_init.db")
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", f"sqlite:///{_DEFAULT_TEST_DB}"
)
os.environ.setdefault("CELERY_ENABLED", "false")

from app.database import Base, get_db
from app.main import app
from app.models.question import Question
from app.models.user import ExaminationCenter, Trustee, User, UserRole
from app.services.audit_service import create_audit_checkpoint, record_audit_event
from app.services.cryptography_service import (
    encrypt_secret_at_rest,
    generate_ed25519_keypair,
    sha256_hex,
)
from app.utils.auth import create_access_token, hash_password
from app.utils.text_norm import normalized_question_hash
from scripts.generate_sample_questions import generate_synthetic_questions


@pytest.fixture()
def db_session(tmp_path):
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        db_file = tmp_path / "test_ghostpaper.db"
        test_db_url = f"sqlite:///{db_file}"

    connect_args = {"check_same_thread": False} if test_db_url.startswith("sqlite") else {}
    engine = create_engine(test_db_url, connect_args=connect_args)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_env(db_session) -> Dict[str, object]:
    """Seed an isolated test DB with 15 setters x 30 = 450 questions (fast for tests),
    5 trustees, 2 centers, 1 admin, and 1 auditor."""
    pw_hash = hash_password("TestPass!2026")

    admin = User(
        name="Admin Test",
        email="admin@ghostpaper.local",
        password_hash=pw_hash,
        role=UserRole.ADMINISTRATOR,
        is_active=True,
    )
    auditor = User(
        name="Auditor Test",
        email="auditor@ghostpaper.local",
        password_hash=pw_hash,
        role=UserRole.AUDITOR,
        is_active=True,
    )
    db_session.add_all([admin, auditor])
    db_session.flush()

    trustees = []
    for idx in range(1, 6):
        tu = User(
            name=f"Trustee {idx}",
            email=f"trustee{idx}@ghostpaper.local",
            password_hash=pw_hash,
            role=UserRole.TRUSTEE,
            is_active=True,
        )
        db_session.add(tu)
        db_session.flush()
        pub_b64, priv_raw = generate_ed25519_keypair()
        tr = Trustee(
            user_id=tu.id,
            share_index=idx,
            public_key_b64=pub_b64,
            private_key_enc=encrypt_secret_at_rest(
                priv_raw, f"trustee-key:{tu.id}".encode("utf-8")
            ),
        )
        db_session.add(tr)
        trustees.append((tu, tr))

    centers = []
    for idx in range(1, 3):
        cu = User(
            name=f"Center {idx}",
            email=f"center{idx}@ghostpaper.local",
            password_hash=pw_hash,
            role=UserRole.EXAMINATION_CENTER,
            is_active=True,
        )
        db_session.add(cu)
        db_session.flush()
        pub_b64, priv_raw = generate_ed25519_keypair()
        cred = os.urandom(32)
        ec = ExaminationCenter(
            user_id=cu.id,
            center_code=f"CTR-0{idx}",
            name=f"Exam Center {idx}",
            location="Test City",
            public_key_b64=pub_b64,
            private_key_enc=encrypt_secret_at_rest(
                priv_raw, f"center-key:{cu.id}".encode("utf-8")
            ),
            credential_secret_hash=sha256_hex(cred),
            credential_secret_enc=encrypt_secret_at_rest(
                cred, f"center-cred:{cu.id}".encode("utf-8")
            ),
            is_offline_capable=True,
        )
        db_session.add(ec)
        centers.append((cu, ec))

    # 20 setters x 30 questions = 600 questions (60 per topic across 10 topics)
    setters = []
    for s_idx in range(1, 21):
        su = User(
            name=f"Setter {s_idx:02d}",
            email=f"setter{s_idx:02d}@ghostpaper.local",
            password_hash=pw_hash,
            role=UserRole.QUESTION_SETTER,
            is_active=True,
        )
        db_session.add(su)
        setters.append(su)
    db_session.flush()

    raw_qs = generate_synthetic_questions(
        num_setters=20, questions_per_setter=30, seed=42
    )
    q_objs = []
    for item in raw_qs:
        setter = setters[item["setter_index"]]
        q_objs.append(
            Question(
                external_id=item["external_id"],
                question_text=item["question_text"],
                normalized_hash=normalized_question_hash(item["question_text"]),
                option_a=item["option_a"],
                option_b=item["option_b"],
                option_c=item["option_c"],
                option_d=item["option_d"],
                question_type=item["question_type"],
                correct_answers=item["correct_answers"],
                explanation=item["explanation"],
                topic=item["topic"],
                difficulty=item["difficulty"],
                setter_id=setter.id,
                is_active=True,
            )
        )
    db_session.bulk_save_objects(q_objs)
    db_session.flush()

    record_audit_event(
        db_session,
        actor=admin,
        action="test_seed",
        entity_type="system",
        entity_id="init",
    )
    create_audit_checkpoint(db_session)
    db_session.commit()

    return {
        "admin": admin,
        "auditor": auditor,
        "trustees": trustees,
        "centers": centers,
        "setters": setters,
        "tokens": {
            "admin": create_access_token(admin),
            "auditor": create_access_token(auditor),
            "setter1": create_access_token(setters[0]),
            "setter2": create_access_token(setters[1]),
            "trustees": [create_access_token(tu) for tu, _ in trustees],
            "centers": [create_access_token(cu) for cu, _ in centers],
        },
    }


def auth_header(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
