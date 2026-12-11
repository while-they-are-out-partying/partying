# Ghost Paper

**Secure, Resilient and Traceable Examination Ecosystem for Fair Assessment, Controlled Information Disclosure and Intelligent Leak Attribution.**

---

## 1. Project Overview

Ghost Paper is an end-to-end examination management and cryptographic release platform built for high-stakes assessments. It combines difficulty-balanced examination paper generation, flexible header-agnostic CSV question ingestion, 3-of-5 Shamir Secret Sharing multi-authority approvals, time-bound key release, offline PWA decryption via compact CBOR tokens, tamper-evident SHA-256 audit hash chains, and NLP-assisted forensic leak attribution.

## 2. Problem Statement

Conventional examination workflows suffer from centralized plaintext paper exposure prior to exam start, difficulty variance across paper variants, fragile single-authority approvals, unverified offline delivery in connectivity-constrained centers, and coarse post-leak attribution that fails to handle paraphrased or mixed-source leaks. Ghost Paper enforces cryptographic separation of duties from authoring through retrieval and provides evidence-backed leak investigation.

## 3. Core Features

- **Role-Based Access Control (RBAC):** Five distinct roles (`administrator`, `question_setter`, `trustee`, `examination_center`, `auditor`) enforced independently on every FastAPI endpoint via JWT + bcrypt.
- **MCQ & MSQ Question Bank:** MySQL-backed question bank supporting single-choice MCQ and multi-select MSQ items with JSON answer storage.
- **Flexible CSV Import:** 5-step header-agnostic CSV workflow supporting arbitrary column schemas, configurable answer parsing rules, row-level validation, duplicate checks, and transactional MySQL commits.
- **Adaptive Difficulty-Balanced Paper Generation:** Generates 90-question papers (9 questions per 10 topics, max 6 per setter) balanced across $\theta \in \{-1, 0, +1\}$ within a $\le 0.5$ expected-score spread.
- **Multi-Authority Approval & Time-Bound Release:** Ed25519-signed trustee approvals bound to paper, center, and release request; 3-of-5 Shamir Secret Sharing over $GF(2^8)$; HKDF-SHA256 key derivation combining Shamir + Time-Release secrets; AES-256-GCM payload encryption.
- **Offline PWA Retrieval:** Service Worker + IndexedDB pre-positioning of encrypted payloads, client-side verification of $\le 200$-byte CBOR compact release tokens (`cbor-x` + `tweetnacl` + WebCrypto AES-256-GCM), and Ed25519-signed deferred audit event sync.
- **Tamper-Evident Audit Chain:** SHA-256 hash-chained audit logs, Ed25519 signed checkpoints, and interactive tampering demonstration.
- **Intelligent Leak Detection & Attribution:** Text normalization, exact matching, RapidFuzz fuzzy scoring, and scikit-learn word+char TF-IDF cosine similarity for mixed-source leaks, modified items, decoy filtering, and setter-memory leads with explicit uncertainty reporting.

## 4. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Vue 3 (Composition API), Vite, Vuetify 3, Pinia, Vue Router, Axios, Chart.js (`vue-chartjs`), `@mdi/font` |
| Offline PWA | Service Workers, IndexedDB, `cbor-x`, `tweetnacl`, WebCrypto (`AES-GCM`, `HKDF`, `SHA-256`) |
| Backend | FastAPI, Python 3.12, SQLAlchemy 2.x, Pydantic v2 |
| Database | MySQL 8.0 (`pymysql`) |
| Auth & Crypto | `PyJWT`, `bcrypt`, `cryptography` (Ed25519, AES-256-GCM, HKDF), custom $GF(2^8)$ Shamir Secret Sharing, `cbor2` |
| Leak Detection | `scikit-learn` (TF-IDF + cosine similarity), `rapidfuzz`, `numpy` |
| Deployment | Docker, Docker Compose, Nginx |

## 5. System Architecture

```text

+--------------------+        HTTPS/JSON + JWT         +----------------------------------+
| Vue 3 + Vuetify 3  | <-----------------------------> | FastAPI Backend (app/main.py)    |
| PWA + IndexedDB +  |                                 |  - Routers (auth, questions,     |
| Service Worker     |   <= 200B CBOR Release Token    |    csv_import, papers, trustees, |
+--------------------+ <------------------------------ |    release, offline, audit, leak)|
                                                       |  - Services (crypto, shamir,     |
                                                       |    time_release, paper_gen, etc.)|
                                                       +----------------+-----------------+
                                                                        | SQLAlchemy ORM
                                                                        v
                                                       +----------------------------------+
                                                       | MySQL 8.0 Database               |
                                                       +----------------------------------+
                                                       
```

## 6. Database Schema

Defined in `backend/app/models/`:
- `users`, `trustees`, `examination_centers`
- `questions`, `question_import_batches`
- `papers`, `paper_questions`, `trustee_shares`
- `assignments`, `release_requests`, `approvals`
- `audit_logs`, `audit_checkpoints`, `offline_retrieval_events`
- `leak_reports`, `leak_matches`

All timestamps are stored consistently in UTC.

## 7. Installation & Local Development Setup

### Prerequisites
- Python 3.12+
- Node.js 20+
- MySQL 8.0 (local or via Docker)

### Backend Setup
```bash
cp .env.example backend/.env
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.seed_database
uvicorn app.main:app --reload --port 8000
```

### Background Email Workers & Mailpit (Demo)
Ensure Redis and Mailpit are running (e.g. `docker compose up -d redis mailpit`), then start Celery worker & beat from `backend/`:
```bash
celery -A app.celery_app:celery_app worker --loglevel=info --pool=solo
celery -A app.celery_app:celery_app beat --loglevel=info
```
Mailpit captures all outgoing exam-start emails at `http://localhost:8025` (SMTP on port `1025`).

### Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api` requests to `http://localhost:8000`.

## 8. Environment Variables

See `.env.example` and `backend/.env.example`:
- `DATABASE_URL`: MySQL SQLAlchemy URL (`mysql+pymysql://...`)
- `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`
- `SERVER_MASTER_KEY`: Master secret used to derive wrapping keys for at-rest trustee keys and time-release sealing keys
- `AUTHORITY_SIGNING_SEED_B64`, `AUDIT_CHECKPOINT_SEED_B64`, `TIME_RELEASE_KEY_SEED_B64`: Optional 32-byte base64 Ed25519/AES seeds
- `CORS_ORIGINS`: Comma-separated allowed origins
- `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_BEAT_INTERVAL_SECONDS`: Redis broker/backend and Beat sweep interval
- `SMTP_HOST`, `SMTP_PORT`, `MAIL_FROM`: Outgoing SMTP settings (defaults to Mailpit on `localhost:1025`)

## 9. Docker Deployment

```bash
cp .env.example .env
docker compose up --build -d
```
Wait for MySQL healthcheck and backend startup, then seed the database:
```bash
docker compose exec backend python -m scripts.seed_database
```
Access the application at `http://localhost:8080` (API docs at `http://localhost:8000/docs`, Mailpit inbox at `http://localhost:8025`).

## 10. Database Initialization & Seeding

- Tables are created via SQLAlchemy `Base.metadata.create_all(bind=engine)`.
- `backend/scripts/seed_database.py` is idempotent and explicitly executed (never runs automatically on server startup).
- Seeds **3,000 synthetic questions** across **10 topics** (300/topic), **40 setters** (75 questions/setter), MCQ + MSQ mix, 5 trustees with Ed25519 keypairs, 5 examination centers, 1 administrator, 1 auditor, and an initial signed audit checkpoint.

## 11. Demo Accounts (Development Only)

All seeded demo accounts share the development password `GhostPaper!Demo2026` (override with `SEED_DEMO_PASSWORD` before seeding, and **always replace credentials before production**):

| Role | Email | Notes |
|---|---|---|
| Administrator | `admin@ghostpaper.local` | Full bank, CSV import, paper generation, assignment |
| Question Setter | `setter01@ghostpaper.local` .. `setter40@ghostpaper.local` | 75 seeded questions each |
| Trustee | `trustee1@ghostpaper.local` .. `trustee5@ghostpaper.local` | Share indices 1–5; any 3 satisfy quorum |
| Examination Center | `center1@ghostpaper.local` .. `center5@ghostpaper.local` | Center codes `CTR-NORTH-01` .. `CTR-CENT-05` |
| Auditor | `auditor@ghostpaper.local` | Audit chain verification & leak attribution |

## 12. Flexible CSV Import Workflow

1. **Upload CSV:** UTF-8/BOM/Latin-1 decoding, empty-row skipping, header detection, 5-row preview.
2. **Dynamic Column Mapping:** Dropdowns populated dynamically from detected CSV headers; non-binding alias suggestions; prevents conflicting duplicate mappings; supports optional fields and defaults (question type, difficulty, setter).
3. **Answer Interpretation:** Explicit parsing rules (`auto_delimited`, `concatenated_letters`, `numeric_1_to_4`). Ambiguous strings (e.g., `AC` in `auto_delimited`) are rejected rather than silently guessed.
4. **Preview & Validation:** Classifies every row (`valid`, `invalid`, `duplicate`) with original CSV row numbers.
5. **Transactional Commit:** Inserts valid rows atomically via SQLAlchemy transaction and records a `QuestionImportBatch` with downloadable error CSV.

## 13. MCQ / MSQ Data Representation

- Stored in `questions.question_type` (`"MCQ"` or `"MSQ"`) and `questions.correct_answers` (`JSON` list of sorted identifiers `["A"]` or `["A", "C"]`).
- Backend Pydantic schemas and service validators enforce `len == 1` for MCQ and `len >= 1` for MSQ.
- UI renders radio controls for MCQ and checkbox controls for MSQ.

## 14. Paper Generation Algorithm

Implemented in `backend/app/services/paper_generator.py`:
1. Queries active questions from MySQL and verifies 10 eligible topics ($\ge 9$ items each) and setter capacity.
2. Constructs initial feasible 90-question papers (9 per topic, $\le 6$ per setter, preferring cross-paper disjointness).
3. Optimizes each paper via constraint-preserving swaps + simulated annealing toward the batch mean (or reference papers') expected score curve.
4. Runs post-generation validation checking all constraints before encrypting and persisting.

## 15. Difficulty Balancing Methodology

Uses the 1PL IRT probability model:
$$P(\text{correct} \mid \theta, b) = \frac{1}{1 + \exp(-(\theta - b))}$$
for $\theta \in \{-1, 0, +1\}$. Expected score $S_i(\theta) = \sum_{q \in \text{Paper}_i} P(\theta, b_q)$. The validator enforces $\max_i S_i(\theta) - \min_i S_i(\theta) \le 0.5$ across all three ability levels.

## 16. Shamir Secret Sharing Workflow

Implemented in `backend/app/services/shamir_service.py` over $GF(2^8)$ (polynomial `0x11B`):
- A 32-byte random master secret $S_{\text{shamir}}$ is split into 5 shares with threshold 3.
- Shares are stored encrypted at rest with per-share SHA-256 commitments.
- When 3 distinct trustees submit valid Ed25519 approvals, Lagrange interpolation reconstructs $S_{\text{shamir}}$ and verifies its SHA-256 commitment.

## 17. Encryption and Digital Signatures

- **Paper Encryption:** AES-256-GCM with AAD `paper:<id>`, keyed by $K_{\text{paper}} = \text{HKDF-SHA256}(S_{\text{shamir}} \| S_{\text{time}})$.
- **Trustee Approvals:** Ed25519 signatures over `paper_id|center_id|release_request_id|trustee_id|decision|timestamp_iso`, preventing cross-paper or cross-request replay.
- **Assignments & Checkpoints:** Ed25519 signed canonical hashes.

## 18. Time-Release Architecture

Implemented in `backend/app/services/time_release_service.py`:
- $S_{\text{time}}$ is sealed under an isolated time-release key and released only when authoritative server UTC (`utcnow()`) $\ge$ `scheduled_release_at`.
- Browser clocks are never trusted for authorization; premature requests return HTTP `403`.

## 19. Offline PWA Architecture & Compact Release Token

- Centers pre-position encrypted AES-256-GCM payloads and public verification keys into **IndexedDB** (`frontend/src/services/offlineCrypto.js`), backed by a **Service Worker** (`frontend/public/service-worker.js`).
- **Compact Release Token ($\le 200$ bytes):** CBOR-encoded 8-element array `[version, paper_id, center_id, release_request_id, nbf_epoch, exp_epoch, wrapped_key_32b, ed25519_sig_64b]`. Measured serialized size is **~116–120 bytes** (verified in pytest and Node/Python interop).
- `wrapped_key_32b = K_paper XOR HKDF(center_credential_secret, salt="p:..|c:..|r:..")`.
- Offline queued audit events (`offline_prepared`, `offline_unlocked`) are Ed25519-signed locally via TweetNaCl and synchronized with deduplication when connectivity resumes.

## 20. Audit Integrity Verification

- `audit_logs` form a SHA-256 hash chain (`prev_hash` + canonical JSON event payload).
- `audit_checkpoints` periodically seal `(last_log_id, last_event_hash, event_count, created_at)` with an Ed25519 signature.
- `/api/audit/verify` locates the earliest broken link, lists downstream affected events, and validates all checkpoints.

## 21. Leak Detection Methodology

Implemented in `backend/app/services/leak_detection_service.py`:
- **Normalization:** Lowercasing, whitespace collapse, stripping numbering while retaining mathematical operators.
- **Exact + Fuzzy + Semantic:** Exact hash check, RapidFuzz (`ratio` + `token_set_ratio`), and scikit-learn TF-IDF (`word (1,2)` + `char_wb (3,5)`) cosine similarity.
- **Attribution & Uncertainty:** Classifies `exact_match`, `modified_match`, `possible_match`, `setter_memory_candidate` (matches unpublished bank questions), `decoy_candidate`, and `unmatched`. Computes mixed-source paper contribution percentages without turning single approximate matches into accusations.

## 22. Security Assumptions and Limitations

- **Simulated Time-Release Service:** `time_release_service.py` simulates an independent time oracle using server UTC within the single backend process. It is **not** trustless time-lock cryptography (e.g., VDFs, drand witness encryption, or external HSMs). A host-root attacker with access to `SERVER_MASTER_KEY` could unseal $S_{\text{time}}$ early.
- **Offline Device Clock Trust:** A browser-based PWA cannot enforce a hardware tamper-proof clock when completely offline; offline decryption verifies the server-signed `nbf`/`exp` bounds in the compact token (which is issued only after server release time).
- **Hash Chain Scope:** A database administrator with full write access and the audit signing key could rewrite the entire chain. Checkpoints should be exported/anchored externally in production.
- **Demo Key Custody:** For hackathon demonstration convenience, trustee/center Ed25519 keys are stored encrypted under `SERVER_MASTER_KEY`; production deployments should keep private keys on hardware tokens or client devices.

## 23. API Documentation

Interactive OpenAPI/Swagger documentation is available at `http://localhost:8000/docs` when the backend is running.

## 24. Testing Instructions

```bash
cd backend
source .venv/bin/activate
pytest tests -v
```
To run the test suite against a live MySQL instance instead of the default isolated pytest temp database:
```bash
TEST_DATABASE_URL="mysql+pymysql://ghostpaper:ghostpaper_dev_password@localhost:3306/ghostpaper_test" pytest tests -v
```
Frontend production build check:
```bash
cd frontend
npm run build
```
