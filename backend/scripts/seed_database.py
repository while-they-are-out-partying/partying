"""Idempotent database initialization and seeding script for Ghost Paper.

Creates:
- 1 Administrator demo account
- 1 Auditor demo account
- 5 Trustee accounts (each with an encrypted Ed25519 keypair and share index 1..5)
- 5 Examination Center accounts (including offline-capable centers)
- 40 Question Setter accounts (setter01..setter40)
- 3,000 Questions across 10 topics (75 questions per setter)
- Initial Audit Log genesis event & signed checkpoint

Usage:
    cd backend
    python -m scripts.seed_database
"""

import os
import sys

# Ensure backend root is on sys.path when invoked directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import Base, SessionLocal, engine
from app.models.question import Question
from app.models.user import ExaminationCenter, Trustee, User, UserRole
from app.services.audit_service import create_audit_checkpoint, record_audit_event
from app.services.cryptography_service import (
    encrypt_secret_at_rest,
    generate_ed25519_keypair,
    sha256_hex,
)
from app.utils.auth import hash_password
from app.utils.text_norm import normalized_question_hash
from scripts.generate_sample_questions import generate_synthetic_questions

# Development-only demonstration password — MUST be changed before production!
DEMO_PASSWORD = os.environ.get("SEED_DEMO_PASSWORD", "GhostPaper!Demo2026")


def _get_or_create_user(
    db, name: str, email: str, role: str, password_hash: str
) -> User:
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return existing
    user = User(
        name=name,
        email=email,
        password_hash=password_hash,
        role=role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def seed_all() -> dict:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing_q_count = db.query(Question).count()
        if existing_q_count >= 3000:
            print(
                f"Database already seeded ({existing_q_count} questions present). Skipping duplicate seed."
            )
            return {"status": "already_seeded", "questions": existing_q_count}

        pw_hash = hash_password(DEMO_PASSWORD)

        # 1. Administrator & Auditor
        admin = _get_or_create_user(
            db,
            "Dr. Elena Vance (Admin)",
            "admin@ghostpaper.local",
            UserRole.ADMINISTRATOR,
            pw_hash,
        )
        auditor = _get_or_create_user(
            db,
            "Marcus Sterling (Auditor)",
            "auditor@ghostpaper.local",
            UserRole.AUDITOR,
            pw_hash,
        )

        # 2. Five Trustees with Ed25519 keys
        trustee_names = [
            "Prof. Aarav Mehta",
            "Dr. Claire Moreau",
            "Justice Kenji Sato",
            "Dr. Nadia Okafor",
            "Prof. Henrik Lindqvist",
        ]
        for idx, t_name in enumerate(trustee_names, start=1):
            email = f"trustee{idx}@ghostpaper.local"
            t_user = _get_or_create_user(db, t_name, email, UserRole.TRUSTEE, pw_hash)
            if not db.query(Trustee).filter(Trustee.user_id == t_user.id).first():
                pub_b64, priv_raw = generate_ed25519_keypair()
                priv_enc = encrypt_secret_at_rest(
                    priv_raw, f"trustee-key:{t_user.id}".encode("utf-8")
                )
                db.add(
                    Trustee(
                        user_id=t_user.id,
                        share_index=idx,
                        public_key_b64=pub_b64,
                        private_key_enc=priv_enc,
                    )
                )

        # 3. Five Examination Centers
        centers_meta = [
            ("CTR-NORTH-01", "North Metro Exam Hub", "New Delhi, IN", True),
            ("CTR-WEST-02", "Western Regional Center", "Mumbai, IN", True),
            ("CTR-SOUTH-03", "Southern Tech Campus", "Bengaluru, IN", True),
            ("CTR-EAST-04", "Eastern Frontier Center (Offline-Prone)", "Guwahati, IN", True),
            ("CTR-CENT-05", "Central Highlands Center", "Bhopal, IN", True),
        ]
        for idx, (code, cname, loc, offline_cap) in enumerate(centers_meta, start=1):
            email = f"center{idx}@ghostpaper.local"
            c_user = _get_or_create_user(
                db, cname, email, UserRole.EXAMINATION_CENTER, pw_hash
            )
            if (
                not db.query(ExaminationCenter)
                .filter(ExaminationCenter.user_id == c_user.id)
                .first()
            ):
                pub_b64, priv_raw = generate_ed25519_keypair()
                cred_secret = os.urandom(32)
                db.add(
                    ExaminationCenter(
                        user_id=c_user.id,
                        center_code=code,
                        name=cname,
                        location=loc,
                        public_key_b64=pub_b64,
                        private_key_enc=encrypt_secret_at_rest(
                            priv_raw, f"center-key:{c_user.id}".encode("utf-8")
                        ),
                        credential_secret_hash=sha256_hex(cred_secret),
                        credential_secret_enc=encrypt_secret_at_rest(
                            cred_secret, f"center-cred:{c_user.id}".encode("utf-8")
                        ),
                        is_offline_capable=offline_cap,
                    )
                )

        # 4. 40 Question Setters
        setter_users = []
        for s_idx in range(1, 41):
            email = f"setter{s_idx:02d}@ghostpaper.local"
            s_user = _get_or_create_user(
                db, f"Question Setter {s_idx:02d}", email, UserRole.QUESTION_SETTER, pw_hash
            )
            setter_users.append(s_user)

        db.flush()

        # 5. 3,000 Questions (75 per setter across 10 topics)
        if existing_q_count == 0:
            raw_questions = generate_synthetic_questions(
                num_setters=40, questions_per_setter=75, seed=2026
            )
            q_objects = []
            for item in raw_questions:
                setter = setter_users[item["setter_index"]]
                q_objects.append(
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
            db.bulk_save_objects(q_objects)
            db.flush()

        # 6. Initial Audit Event + Signed Checkpoint
        record_audit_event(
            db,
            actor=admin,
            action="system_seed",
            entity_type="system",
            entity_id="initial_seed",
            metadata={
                "questions_seeded": 3000,
                "setters": 40,
                "trustees": 5,
                "centers": 5,
                "auditor_email": auditor.email,
            },
        )
        create_audit_checkpoint(db)
        db.commit()
        total_q = db.query(Question).count()
        print(f"Seed complete: {total_q} questions, 40 setters, 5 trustees, 5 centers.")
        return {"status": "seeded", "questions": total_q}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()
