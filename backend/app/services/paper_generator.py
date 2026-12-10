"""Difficulty-balanced examination paper generation with topic & setter constraints."""

import json
import math
import os
import random
import uuid
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.paper import Paper, PaperQuestion, TrusteeShare
from app.models.question import Question
from app.models.user import Trustee, User
from app.services.audit_service import record_audit_event
from app.services.cryptography_service import (
    aes_gcm_encrypt,
    derive_paper_key,
    encrypt_secret_at_rest,
    sha256_hex,
)
from app.services.shamir_service import share_commitment, split_secret
from app.services.time_release_service import seal_time_secret

REQUIRED_TOPICS_COUNT = 10
QUESTIONS_PER_TOPIC = 9
TOTAL_QUESTIONS_PER_PAPER = REQUIRED_TOPICS_COUNT * QUESTIONS_PER_TOPIC  # 90
MAX_QUESTIONS_PER_SETTER = 6
MAX_EXPECTED_SCORE_SPREAD = 0.5
ABILITY_LEVELS = (-1.0, 0.0, 1.0)


class PaperGenerationError(Exception):
    """Raised when paper generation cannot satisfy all examination constraints."""


def irt_prob(theta: float, difficulty_b: float) -> float:
    """P(correct) = 1 / (1 + exp(-(theta - b)))."""
    return 1.0 / (1.0 + math.exp(-(theta - difficulty_b)))


def expected_scores_for_questions(questions: List[Question]) -> Tuple[float, float, float]:
    s_m1 = sum(irt_prob(-1.0, q.difficulty) for q in questions)
    s_0 = sum(irt_prob(0.0, q.difficulty) for q in questions)
    s_p1 = sum(irt_prob(1.0, q.difficulty) for q in questions)
    return (round(s_m1, 6), round(s_0, 6), round(s_p1, 6))


def _construct_initial_paper(
    topic_pools: Dict[str, List[Question]],
    selected_topics: List[str],
    globally_used_ids: set,
    rng: random.Random,
    prefer_distinct: bool = True,
) -> List[Question]:
    """Build an initial 90-question paper respecting topic=9 and setter<=6 constraints."""
    for _attempt in range(40):
        chosen: List[Question] = []
        chosen_ids = set()
        setter_counts: Counter = Counter()
        failed = False

        # Process topics in shuffled order to prevent bias
        topics_order = list(selected_topics)
        rng.shuffle(topics_order)

        for topic in topics_order:
            pool = list(topic_pools[topic])
            rng.shuffle(pool)
            # Prioritize unused questions if distinctness is requested
            if prefer_distinct:
                pool.sort(key=lambda q: 1 if q.id in globally_used_ids else 0)

            topic_picked: List[Question] = []
            for q in pool:
                if q.id in chosen_ids:
                    continue
                if prefer_distinct and q.id in globally_used_ids:
                    continue
                if setter_counts[q.setter_id] >= MAX_QUESTIONS_PER_SETTER:
                    continue
                topic_picked.append(q)
                chosen_ids.add(q.id)
                setter_counts[q.setter_id] += 1
                if len(topic_picked) == QUESTIONS_PER_TOPIC:
                    break

            # Fallback allowing cross-paper reuse if distinct pool was exhausted
            if len(topic_picked) < QUESTIONS_PER_TOPIC and prefer_distinct:
                for q in pool:
                    if q.id in chosen_ids:
                        continue
                    if setter_counts[q.setter_id] >= MAX_QUESTIONS_PER_SETTER:
                        continue
                    topic_picked.append(q)
                    chosen_ids.add(q.id)
                    setter_counts[q.setter_id] += 1
                    if len(topic_picked) == QUESTIONS_PER_TOPIC:
                        break

            if len(topic_picked) < QUESTIONS_PER_TOPIC:
                failed = True
                break
            chosen.extend(topic_picked)

        if not failed and len(chosen) == TOTAL_QUESTIONS_PER_PAPER:
            return chosen

    raise PaperGenerationError(
        "Unable to construct a valid 90-question paper satisfying 9 questions per topic "
        "and max 6 questions per setter from the current active question bank."
    )


def _optimize_paper_to_target(
    paper_questions: List[Question],
    topic_pools: Dict[str, List[Question]],
    selected_topics: List[str],
    target_scores: Tuple[float, float, float],
    reserved_ids: set,
    rng: random.Random,
    max_iters: int = 4000,
) -> List[Question]:
    """Optimize a feasible paper toward target_scores via constraint-preserving swaps."""
    # Group current paper questions by topic
    by_topic: Dict[str, List[Question]] = {t: [] for t in selected_topics}
    setter_counts: Counter = Counter()
    paper_ids = set()

    for q in paper_questions:
        by_topic[q.topic].append(q)
        setter_counts[q.setter_id] += 1
        paper_ids.add(q.id)

    cur_s = list(expected_scores_for_questions(paper_questions))
    msq_count = sum(1 for q in paper_questions if q.question_type == "MSQ")

    def loss(scores: List[float], msq_cnt: int) -> float:
        score_err = sum(((scores[i] - target_scores[i]) / 0.15) ** 2 for i in range(3))
        # Soft encouragement to retain a healthy MCQ/MSQ mix when MSQs exist
        mix_penalty = 0.05 if msq_cnt < 10 else 0.0
        return score_err + mix_penalty

    cur_loss = loss(cur_s, msq_count)

    # Precompute probability vectors for fast O(1) swap deltas
    prob_cache: Dict[int, Tuple[float, float, float]] = {}

    def get_probs(q: Question) -> Tuple[float, float, float]:
        if q.id not in prob_cache:
            prob_cache[q.id] = (
                irt_prob(-1.0, q.difficulty),
                irt_prob(0.0, q.difficulty),
                irt_prob(1.0, q.difficulty),
            )
        return prob_cache[q.id]

    for step in range(max_iters):
        if all(abs(cur_s[i] - target_scores[i]) <= 0.08 for i in range(3)) and msq_count >= 10:
            break

        topic = selected_topics[rng.randrange(len(selected_topics))]
        cur_list = by_topic[topic]
        out_idx = rng.randrange(len(cur_list))
        q_out = cur_list[out_idx]

        pool = topic_pools[topic]
        # Sample up to 8 candidates to find a valid swap quickly
        best_cand = None
        for _ in range(8):
            q_in = pool[rng.randrange(len(pool))]
            if q_in.id in paper_ids or q_in.id in reserved_ids:
                continue
            if (
                q_in.setter_id != q_out.setter_id
                and setter_counts[q_in.setter_id] >= MAX_QUESTIONS_PER_SETTER
            ):
                continue
            best_cand = q_in
            break

        if best_cand is None:
            continue

        p_out = get_probs(q_out)
        p_in = get_probs(best_cand)
        new_s = [
            cur_s[0] - p_out[0] + p_in[0],
            cur_s[1] - p_out[1] + p_in[1],
            cur_s[2] - p_out[2] + p_in[2],
        ]
        new_msq = (
            msq_count
            - (1 if q_out.question_type == "MSQ" else 0)
            + (1 if best_cand.question_type == "MSQ" else 0)
        )
        new_loss = loss(new_s, new_msq)

        # Accept improving moves (and rare mild uphill moves early)
        accept = new_loss <= cur_loss
        if not accept and step < max_iters // 3:
            temp = 0.25 * (1.0 - step / (max_iters // 3))
            if temp > 0.01 and rng.random() < math.exp((cur_loss - new_loss) / temp):
                accept = True

        if accept:
            cur_list[out_idx] = best_cand
            paper_ids.remove(q_out.id)
            paper_ids.add(best_cand.id)
            setter_counts[q_out.setter_id] -= 1
            setter_counts[best_cand.setter_id] += 1
            cur_s = new_s
            msq_count = new_msq
            cur_loss = new_loss

    optimized: List[Question] = []
    for t in selected_topics:
        optimized.extend(by_topic[t])
    return optimized


def validate_paper_constraints(
    papers_questions: List[List[Question]],
    expected_topics: List[str],
    reference_scores: Optional[List[Tuple[float, float, float]]] = None,
) -> Dict[str, Any]:
    """Strictly verify all structural, setter, topic, and difficulty-spread constraints."""
    all_scores: List[Tuple[float, float, float]] = list(reference_scores or [])

    for idx, q_list in enumerate(papers_questions):
        if len(q_list) != TOTAL_QUESTIONS_PER_PAPER:
            raise PaperGenerationError(
                f"Paper {idx + 1} has {len(q_list)} questions, expected {TOTAL_QUESTIONS_PER_PAPER}."
            )
        if len({q.id for q in q_list}) != TOTAL_QUESTIONS_PER_PAPER:
            raise PaperGenerationError(f"Paper {idx + 1} contains duplicate questions.")

        topic_counts = Counter(q.topic for q in q_list)
        if set(topic_counts.keys()) != set(expected_topics):
            raise PaperGenerationError(
                f"Paper {idx + 1} does not cover all {REQUIRED_TOPICS_COUNT} topics."
            )
        for t, cnt in topic_counts.items():
            if cnt != QUESTIONS_PER_TOPIC:
                raise PaperGenerationError(
                    f"Paper {idx + 1} topic '{t}' has {cnt} questions, expected {QUESTIONS_PER_TOPIC}."
                )

        setter_counts = Counter(q.setter_id for q in q_list)
        max_setter = max(setter_counts.values())
        if max_setter > MAX_QUESTIONS_PER_SETTER:
            raise PaperGenerationError(
                f"Paper {idx + 1} exceeds max {MAX_QUESTIONS_PER_SETTER} questions per setter (got {max_setter})."
            )

        all_scores.append(expected_scores_for_questions(q_list))

    spreads = {}
    for level_idx, theta in enumerate(ABILITY_LEVELS):
        vals = [s[level_idx] for s in all_scores]
        spread = round(max(vals) - min(vals), 6) if len(vals) > 1 else 0.0
        spreads[str(int(theta))] = spread
        if len(vals) > 1 and spread > MAX_EXPECTED_SCORE_SPREAD:
            raise PaperGenerationError(
                f"Expected score spread at theta={int(theta)} is {spread:.4f}, "
                f"exceeding maximum allowed spread {MAX_EXPECTED_SCORE_SPREAD}."
            )

    return {"valid": True, "spreads": spreads}


def generate_balanced_papers(
    db: Session,
    actor: User,
    count: int = 2,
    title_prefix: str = "Ghost Paper Set",
    topics: Optional[List[str]] = None,
    balance_against_paper_ids: Optional[List[int]] = None,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Generate 1..10 difficulty-balanced 90-question papers and encrypt them in MySQL."""
    if not (1 <= count <= 10):
        raise PaperGenerationError("Paper generation count must be between 1 and 10.")

    rng = random.Random(seed if seed is not None else int.from_bytes(os.urandom(4), "big"))

    active_questions: List[Question] = (
        db.query(Question).filter(Question.is_active.is_(True)).all()
    )
    if not active_questions:
        raise PaperGenerationError("No active questions available in MySQL question bank.")

    topic_pools: Dict[str, List[Question]] = {}
    for q in active_questions:
        topic_pools.setdefault(q.topic, []).append(q)

    if topics:
        if len(topics) != REQUIRED_TOPICS_COUNT or len(set(topics)) != REQUIRED_TOPICS_COUNT:
            raise PaperGenerationError(
                f"Exactly {REQUIRED_TOPICS_COUNT} distinct topics must be selected."
            )
        selected_topics = list(topics)
    else:
        eligible = [
            t for t, qs in sorted(topic_pools.items()) if len(qs) >= QUESTIONS_PER_TOPIC
        ]
        if len(eligible) < REQUIRED_TOPICS_COUNT:
            raise PaperGenerationError(
                f"At least {REQUIRED_TOPICS_COUNT} topics with >= {QUESTIONS_PER_TOPIC} "
                f"active questions each are required (found {len(eligible)})."
            )
        selected_topics = eligible[:REQUIRED_TOPICS_COUNT]

    for t in selected_topics:
        pool = topic_pools.get(t, [])
        if len(pool) < QUESTIONS_PER_TOPIC:
            raise PaperGenerationError(
                f"Topic '{t}' has only {len(pool)} active questions; need at least {QUESTIONS_PER_TOPIC}."
            )

    # Check setter diversity capacity across selected topics
    distinct_setters = {
        q.setter_id for t in selected_topics for q in topic_pools[t]
    }
    if len(distinct_setters) * MAX_QUESTIONS_PER_SETTER < TOTAL_QUESTIONS_PER_PAPER:
        raise PaperGenerationError(
            f"Insufficient setter diversity: {len(distinct_setters)} setters with max "
            f"{MAX_QUESTIONS_PER_SETTER} questions each cannot reach {TOTAL_QUESTIONS_PER_PAPER}."
        )

    # Optional reference papers to match difficulty curve against
    reference_scores: List[Tuple[float, float, float]] = []
    if balance_against_paper_ids:
        ref_papers = (
            db.query(Paper).filter(Paper.id.in_(balance_against_paper_ids)).all()
        )
        for rp in ref_papers:
            reference_scores.append(
                (rp.expected_score_minus_1, rp.expected_score_zero, rp.expected_score_plus_1)
            )

    trustees: List[Trustee] = db.query(Trustee).order_by(Trustee.share_index.asc()).all()
    if len(trustees) < 5:
        raise PaperGenerationError(
            f"5 trustees are required for 3-of-5 Shamir Secret Sharing (found {len(trustees)})."
        )

    # 1. Construct initial feasible papers (preferring disjoint question sets across the batch)
    globally_used: set = set()
    initial_sets: List[List[Question]] = []
    for _ in range(count):
        q_set = _construct_initial_paper(
            topic_pools, selected_topics, globally_used, rng, prefer_distinct=True
        )
        initial_sets.append(q_set)
        globally_used.update(q.id for q in q_set)

    # 2. Determine target expected score curve (either reference papers or batch mean)
    if reference_scores:
        target = (
            sum(s[0] for s in reference_scores) / len(reference_scores),
            sum(s[1] for s in reference_scores) / len(reference_scores),
            sum(s[2] for s in reference_scores) / len(reference_scores),
        )
    else:
        init_scores = [expected_scores_for_questions(qs) for qs in initial_sets]
        target = (
            sum(s[0] for s in init_scores) / len(init_scores),
            sum(s[1] for s in init_scores) / len(init_scores),
            sum(s[2] for s in init_scores) / len(init_scores),
        )

    # 3. Optimize each paper toward target while keeping inter-paper disjointness
    optimized_sets: List[List[Question]] = []
    # Reserve questions chosen by other papers so optimization avoids overlaps when bank allows
    all_batch_ids = [set(q.id for q in qs) for qs in initial_sets]
    total_bank_capacity = sum(len(topic_pools[t]) for t in selected_topics)
    enforce_disjoint_in_opt = total_bank_capacity >= (count + 1) * TOTAL_QUESTIONS_PER_PAPER

    for idx, q_set in enumerate(initial_sets):
        reserved = set()
        if enforce_disjoint_in_opt:
            for j, id_set in enumerate(all_batch_ids):
                if j != idx:
                    reserved.update(id_set)
        opt_set = _optimize_paper_to_target(
            q_set, topic_pools, selected_topics, target, reserved, rng
        )
        optimized_sets.append(opt_set)
        all_batch_ids[idx] = {q.id for q in opt_set}

    # 4. Strictly validate every constraint before writing anything to MySQL
    validation = validate_paper_constraints(
        optimized_sets, selected_topics, reference_scores=reference_scores
    )

    # 5. Persist papers, question links, AES-256-GCM encrypted payload, Shamir shares, and time secret
    created_papers: List[Paper] = []
    try:
        for idx, q_set in enumerate(optimized_sets):
            scores = expected_scores_for_questions(q_set)
            topic_counts = dict(Counter(q.topic for q in q_set))
            setter_counts = {str(k): v for k, v in Counter(q.setter_id for q in q_set).items()}
            qtype_counts = dict(Counter(q.question_type for q in q_set))
            diffs = [q.difficulty for q in q_set]
            meta = {
                "topic_distribution": topic_counts,
                "setter_distribution": setter_counts,
                "max_questions_per_setter_actual": max(Counter(q.setter_id for q in q_set).values()),
                "question_type_counts": qtype_counts,
                "difficulty_stats": {
                    "min": round(min(diffs), 4),
                    "max": round(max(diffs), 4),
                    "mean": round(sum(diffs) / len(diffs), 4),
                },
                "validation_status": "valid",
                "batch_spreads": validation["spreads"],
            }

            paper_code = f"GP-{uuid.uuid4().hex[:8].upper()}"
            paper_title = (
                f"{title_prefix} #{idx + 1}" if count > 1 else title_prefix
            )
            paper = Paper(
                paper_code=paper_code,
                title=paper_title,
                status="generated",
                question_count=len(q_set),
                expected_score_minus_1=scores[0],
                expected_score_zero=scores[1],
                expected_score_plus_1=scores[2],
                generation_metadata=meta,
                created_by_id=actor.id,
            )
            db.add(paper)
            db.flush()

            # Build canonical paper JSON payload for AES-256-GCM encryption
            paper_payload_obj = {
                "paper_id": paper.id,
                "paper_code": paper.paper_code,
                "title": paper.title,
                "question_count": len(q_set),
                "questions": [
                    {
                        "position": pos,
                        "question_id": q.id,
                        "question_type": q.question_type,
                        "topic": q.topic,
                        "difficulty": q.difficulty,
                        "question_text": q.question_text,
                        "options": {
                            "A": q.option_a,
                            "B": q.option_b,
                            "C": q.option_c,
                            "D": q.option_d,
                        },
                    }
                    for pos, q in enumerate(q_set, start=1)
                ],
            }
            plaintext_bytes = json.dumps(
                paper_payload_obj, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")

            # Generate 32-byte Shamir master secret & 32-byte Time-Release secret
            shamir_secret = os.urandom(32)
            time_secret = os.urandom(32)
            paper_key = derive_paper_key(shamir_secret, time_secret, paper.id)

            ct_b64, nonce_b64 = aes_gcm_encrypt(
                paper_key, plaintext_bytes, f"paper:{paper.id}".encode("utf-8")
            )
            paper.encrypted_payload_b64 = ct_b64
            paper.payload_nonce_b64 = nonce_b64
            paper.payload_sha256 = sha256_hex(plaintext_bytes)
            paper.master_secret_sha256 = sha256_hex(shamir_secret)
            paper.time_release_secret_enc = seal_time_secret(paper.id, time_secret)

            # Split Shamir secret 3-of-5 across the 5 trustees
            shares = split_secret(shamir_secret, threshold=3, num_shares=5)
            for trustee, (share_idx, share_bytes) in zip(trustees[:5], shares):
                enc_share = encrypt_secret_at_rest(
                    share_bytes,
                    f"trustee-share:{paper.id}:{trustee.id}".encode("utf-8"),
                )
                db.add(
                    TrusteeShare(
                        paper_id=paper.id,
                        trustee_id=trustee.id,
                        share_index=share_idx,
                        encrypted_share=enc_share,
                        share_commitment_sha256=share_commitment(share_idx, share_bytes),
                    )
                )

            for pos, q in enumerate(q_set, start=1):
                db.add(
                    PaperQuestion(
                        paper_id=paper.id,
                        question_id=q.id,
                        position=pos,
                    )
                )

            created_papers.append(paper)

        record_audit_event(
            db,
            actor=actor,
            action="paper_generate",
            entity_type="paper",
            entity_id=",".join(str(p.id) for p in created_papers),
            metadata={
                "count": len(created_papers),
                "paper_codes": [p.paper_code for p in created_papers],
                "spreads": validation["spreads"],
            },
        )
        db.commit()
        for p in created_papers:
            db.refresh(p)
    except Exception as exc:
        db.rollback()
        if isinstance(exc, PaperGenerationError):
            raise
        raise PaperGenerationError(f"Failed to persist generated papers: {exc}") from exc

    return {
        "papers": created_papers,
        "spreads": validation["spreads"],
        "validation_passed": True,
    }
