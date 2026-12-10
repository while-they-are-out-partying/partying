"""Intelligent leak detection and multi-source attribution using RapidFuzz and TF-IDF."""

import csv
import io
import re
import uuid
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from rapidfuzz import fuzz, process
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from app.models.leak import LeakMatch, LeakReport
from app.models.paper import Assignment, Paper, PaperQuestion
from app.models.question import Question
from app.models.user import ExaminationCenter, User
from app.services.audit_service import record_audit_event
from app.utils.text_norm import normalize_question_text

DEFAULT_THRESHOLDS = {
    "exact": 0.995,
    "modified": 0.75,
    "possible": 0.54,
    "decoy": 0.40,
}

_NUMBERED_LINE_RE = re.compile(r"^\s*(?:q(?:uestion)?\s*\d+|\(?\d+\)?)\s*[.:)\-]\s*", re.IGNORECASE)
_OPTION_LINE_RE = re.compile(r"^\s*(?:[A-Da-d]\s*[.):]|options?:)\s*", re.IGNORECASE)


def parse_leaked_text_items(raw_text: str) -> List[str]:
    """Extract individual question prompts from plain-text leak input."""
    if not raw_text or not raw_text.strip():
        return []

    lines = raw_text.strip().splitlines()
    blocks: List[str] = []
    current: List[str] = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            if current:
                blocks.append(" ".join(current))
                current = []
            continue
        # Skip option-only lines (A. ..., B) ...) if mixed into pasted text
        if _OPTION_LINE_RE.match(line) and current:
            continue
        # Start a new block on numbered questions like "1. ..." or "Q2: ..."
        if _NUMBERED_LINE_RE.match(line) and current:
            blocks.append(" ".join(current))
            current = [_NUMBERED_LINE_RE.sub("", line)]
        else:
            current.append(_NUMBERED_LINE_RE.sub("", line))

    if current:
        blocks.append(" ".join(current))

    # If user pasted one question per line without blank lines, blocks already splits on numbered lines;
    # if still 1 giant block with multiple lines, fall back to non-empty lines
    if len(blocks) == 1 and len(lines) > 1 and not any(not l.strip() for l in lines):
        cleaned_lines = [
            _NUMBERED_LINE_RE.sub("", l.strip())
            for l in lines
            if l.strip() and not _OPTION_LINE_RE.match(l.strip())
        ]
        if len(cleaned_lines) > 1:
            return cleaned_lines

    return [b.strip() for b in blocks if b.strip()]


def parse_leaked_csv_items(raw_bytes: bytes, question_column: Optional[str] = None) -> List[str]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return []

    col = question_column
    if not col or col not in reader.fieldnames:
        # Auto-pick likely question text column
        for candidate in reader.fieldnames:
            low = candidate.strip().lower()
            if any(k in low for k in ("question", "text", "prompt", "stem")):
                col = candidate
                break
        if not col:
            col = reader.fieldnames[0]

    items: List[str] = []
    for row in reader:
        val = (row.get(col) or "").strip()
        if val:
            items.append(_NUMBERED_LINE_RE.sub("", val))
    return items


def analyze_leak_content(
    db: Session,
    actor: User,
    title: str,
    leaked_questions: List[str],
    source_type: str = "text",
    thresholds: Optional[Dict[str, float]] = None,
) -> LeakReport:
    """Analyze leaked questions using exact, RapidFuzz, and TF-IDF similarity + attribution."""
    if not leaked_questions:
        raise ValueError("No leaked questions could be parsed from the provided input.")

    cfg = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        for k in ("exact", "modified", "possible", "decoy"):
            if k in thresholds and thresholds[k] is not None:
                cfg[k] = float(thresholds[k])

    bank_questions: List[Question] = db.query(Question).all()
    if not bank_questions:
        raise ValueError("Question bank is empty; cannot run leak attribution.")

    # Preload lookup maps for papers, assignments, centers, setters
    paper_links = db.query(PaperQuestion).all()
    q_to_paper_ids: Dict[int, List[int]] = defaultdict(list)
    for link in paper_links:
        q_to_paper_ids[link.question_id].append(link.paper_id)

    papers_by_id = {p.id: p for p in db.query(Paper).all()}
    assignments = db.query(Assignment).all()
    paper_to_center_ids: Dict[int, List[int]] = defaultdict(list)
    for asn in assignments:
        paper_to_center_ids[asn.paper_id].append(asn.center_id)

    centers_by_id = {c.id: c for c in db.query(ExaminationCenter).all()}
    setters_by_id = {u.id: u for u in db.query(User).all()}

    # Normalize bank corpus
    bank_norm_texts = [
        normalize_question_text(q.question_text, strip_leading_number=True)
        for q in bank_questions
    ]
    exact_lookup: Dict[str, List[int]] = defaultdict(list)
    for idx, nt in enumerate(bank_norm_texts):
        exact_lookup[nt].append(idx)

    # Fit word and char_wb TF-IDF vectorizers on bank corpus
    word_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1)
    char_vec = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1
    )
    bank_word_mat = word_vec.fit_transform(bank_norm_texts)
    bank_char_mat = char_vec.fit_transform(bank_norm_texts)

    leaked_norms = [
        normalize_question_text(txt, strip_leading_number=True) for txt in leaked_questions
    ]
    leak_word_mat = word_vec.transform(leaked_norms)
    leak_char_mat = char_vec.transform(leaked_norms)

    word_sims = cosine_similarity(leak_word_mat, bank_word_mat)
    char_sims = cosine_similarity(leak_char_mat, bank_char_mat)
    tfidf_combined_mat = 0.6 * word_sims + 0.4 * char_sims

    match_records: List[LeakMatch] = []
    exact_cnt = 0
    modified_cnt = 0
    possible_cnt = 0
    setter_mem_cnt = 0
    decoy_cnt = 0
    unmatched_cnt = 0

    # Aggregation structures for source attribution
    paper_direct_hits: Dict[int, float] = defaultdict(float)
    paper_exact_hits: Dict[int, int] = defaultdict(int)
    paper_modified_hits: Dict[int, int] = defaultdict(int)
    paper_possible_hits: Dict[int, int] = defaultdict(int)
    setter_hits: Dict[int, Dict[str, Any]] = defaultdict(
        lambda: {
            "attributed_matches": 0,
            "unpublished_setter_candidates": 0,
            "possible_matches": 0,
        }
    )

    for l_idx, (raw_q, norm_q) in enumerate(zip(leaked_questions, leaked_norms)):
        exact_indices = exact_lookup.get(norm_q, [])
        if exact_indices:
            # Prefer a question already placed in a paper if duplicates exist
            best_bank_idx = max(
                exact_indices, key=lambda bi: len(q_to_paper_ids.get(bank_questions[bi].id, []))
            )
            best_q = bank_questions[best_bank_idx]
            rf_score = 1.0
            tf_score = 1.0
            confidence = 1.0
            is_exact = True
        else:
            is_exact = False
            row_tf = tfidf_combined_mat[l_idx]
            top_k = min(15, len(bank_questions))
            cand_indices = np.argpartition(row_tf, -top_k)[-top_k:]

            # Also run RapidFuzz fast token_set extraction on top candidates if needed
            best_score = -1.0
            best_bank_idx = int(cand_indices[0])
            rf_score = 0.0
            tf_score = 0.0

            # Include top RapidFuzz hit if TF-IDF candidates were weak
            if float(np.max(row_tf)) < 0.45:
                rf_extra = process.extract(
                    norm_q, bank_norm_texts, scorer=fuzz.token_set_ratio, limit=5
                )
                extra_idxs = [m[2] for m in rf_extra]
                cand_pool = set(int(i) for i in cand_indices) | set(extra_idxs)
            else:
                cand_pool = set(int(i) for i in cand_indices)

            for bi in cand_pool:
                cand_norm = bank_norm_texts[bi]
                r_ratio = fuzz.ratio(norm_q, cand_norm) / 100.0
                r_token = fuzz.token_set_ratio(norm_q, cand_norm) / 100.0
                cur_rf = 0.55 * r_ratio + 0.45 * r_token
                cur_tf = float(row_tf[bi])
                cur_conf = 0.50 * cur_rf + 0.50 * cur_tf
                if cur_conf > best_score:
                    best_score = cur_conf
                    best_bank_idx = bi
                    rf_score = cur_rf
                    tf_score = cur_tf

            best_q = bank_questions[best_bank_idx]
            confidence = round(max(0.0, min(1.0, best_score)), 4)

        p_ids = list(q_to_paper_ids.get(best_q.id, []))
        c_ids = sorted({cid for pid in p_ids for cid in paper_to_center_ids.get(pid, [])})

        # Classification with uncertainty-aware setter-memory and decoy logic
        alternatives: List[str] = []
        if is_exact or confidence >= cfg["exact"]:
            if p_ids:
                classification = "exact_match"
                exact_cnt += 1
            else:
                classification = "setter_memory_candidate"
                setter_mem_cnt += 1
                alternatives.append(
                    "Exact match found in question bank, but question has NOT been placed in any generated paper — indicates pre-generation or setter-originated exposure."
                )
        elif confidence >= cfg["modified"]:
            if p_ids:
                classification = "modified_match"
                modified_cnt += 1
                alternatives.append(
                    "Minor wording edits detected (~10% modification band); could originate from post-release transcription or shared topic phrasing."
                )
            else:
                classification = "setter_memory_candidate"
                setter_mem_cnt += 1
                alternatives.append(
                    "High similarity to an unpublished bank question owned by this setter; not assigned to any examination paper."
                )
        elif confidence >= cfg["possible"]:
            if not p_ids:
                classification = "setter_memory_candidate"
                setter_mem_cnt += 1
                alternatives.append(
                    "Moderate similarity to an unpublished setter question; treat as weak lead requiring corroboration."
                )
            else:
                classification = "possible_match"
                possible_cnt += 1
                alternatives.append(
                    "Moderate lexical/character overlap; could be an independent question on the same subtopic or a heavy paraphrase."
                )
        elif confidence >= cfg["decoy"]:
            classification = "decoy_candidate"
            decoy_cnt += 1
            alternatives.append(
                "Near-threshold decoy similarity; NOT attributed to any paper or center without stronger evidence."
            )
        else:
            classification = "unmatched"
            unmatched_cnt += 1
            alternatives.append(
                "Insufficient similarity to any bank item; likely fabricated or sourced externally."
            )

        # Update source attribution aggregates
        if classification in ("exact_match", "modified_match"):
            weight = 1.0 if classification == "exact_match" else 0.85
            share = weight / max(1, len(p_ids))
            for pid in p_ids:
                paper_direct_hits[pid] += share
                if classification == "exact_match":
                    paper_exact_hits[pid] += 1
                else:
                    paper_modified_hits[pid] += 1
            setter_hits[best_q.setter_id]["attributed_matches"] += 1
        elif classification == "possible_match":
            for pid in p_ids:
                paper_possible_hits[pid] += 1
            setter_hits[best_q.setter_id]["possible_matches"] += 1
        elif classification == "setter_memory_candidate":
            setter_hits[best_q.setter_id]["unpublished_setter_candidates"] += 1

        # Compute word overlap tokens for human-inspectable evidence
        leak_words = set(norm_q.split())
        bank_words = set(bank_norm_texts[best_bank_idx].split())
        overlap_ratio = len(leak_words & bank_words) / max(1, len(leak_words | bank_words))

        should_link_match = classification not in ("unmatched",)
        matched_qid = best_q.id if should_link_match else None
        matched_setter_id = best_q.setter_id if should_link_match else None

        evidence = {
            "matched_question_preview": best_q.question_text[:220] if should_link_match else None,
            "matched_external_id": best_q.external_id if should_link_match else None,
            "word_jaccard_overlap": round(overlap_ratio, 4),
            "rapidfuzz_score": round(rf_score, 4),
            "tfidf_score": round(tf_score, 4),
            "threshold_band": classification,
            "alternative_explanations": alternatives,
            "paper_codes": [
                papers_by_id[pid].paper_code for pid in p_ids if pid in papers_by_id
            ]
            if should_link_match
            else [],
        }

        match_records.append(
            LeakMatch(
                leaked_index=l_idx + 1,
                leaked_text=raw_q,
                classification=classification,
                matched_question_id=matched_qid,
                setter_id=matched_setter_id,
                topic=best_q.topic if should_link_match else None,
                rapidfuzz_score=round(rf_score, 4),
                tfidf_score=round(tf_score, 4),
                combined_confidence=round(confidence, 4),
                paper_ids_json=p_ids if should_link_match else [],
                center_ids_json=c_ids if should_link_match else [],
                evidence_json=evidence,
            )
        )

    # Summarize suspected papers (for mixed-source leaks)
    total_paper_weight = sum(paper_direct_hits.values())
    suspected_papers = []
    for pid, weighted_score in sorted(
        paper_direct_hits.items(), key=lambda kv: kv[1], reverse=True
    ):
        paper_obj = papers_by_id.get(pid)
        if not paper_obj:
            continue
        assigned_centers = [
            {
                "center_id": cid,
                "center_code": centers_by_id[cid].center_code,
                "center_name": centers_by_id[cid].name,
            }
            for cid in paper_to_center_ids.get(pid, [])
            if cid in centers_by_id
        ]
        suspected_papers.append(
            {
                "paper_id": pid,
                "paper_code": paper_obj.paper_code,
                "title": paper_obj.title,
                "exact_matches": paper_exact_hits[pid],
                "modified_matches": paper_modified_hits[pid],
                "possible_matches": paper_possible_hits[pid],
                "contribution_pct": round(
                    100.0 * weighted_score / total_paper_weight, 1
                )
                if total_paper_weight > 0
                else 0.0,
                "assigned_centers": assigned_centers,
            }
        )

    # Summarize suspected setters (only surface if >=1 strong/setter-memory signal)
    suspected_setters = []
    for sid, stats in sorted(
        setter_hits.items(),
        key=lambda kv: (
            kv[1]["unpublished_setter_candidates"] * 2 + kv[1]["attributed_matches"]
        ),
        reverse=True,
    ):
        user_obj = setters_by_id.get(sid)
        if not user_obj:
            continue
        total_signals = (
            stats["attributed_matches"]
            + stats["unpublished_setter_candidates"]
            + stats["possible_matches"]
        )
        if total_signals == 0:
            continue
        suspected_setters.append(
            {
                "setter_id": sid,
                "name": user_obj.name,
                "email": user_obj.email,
                **stats,
                "caution": (
                    "Single approximate match is insufficient for accusation."
                    if total_signals == 1
                    else "Multiple matches warrant corroborating access audit."
                ),
            }
        )

    # Summarize potentially affected centers
    affected_centers_map: Dict[int, Dict[str, Any]] = {}
    for sp in suspected_papers:
        for c in sp["assigned_centers"]:
            cid = c["center_id"]
            if cid not in affected_centers_map:
                affected_centers_map[cid] = {
                    **c,
                    "linked_papers": [],
                    "total_attributed_matches": 0,
                }
            affected_centers_map[cid]["linked_papers"].append(sp["paper_code"])
            affected_centers_map[cid]["total_attributed_matches"] += (
                sp["exact_matches"] + sp["modified_matches"]
            )

    summary = {
        "suspected_papers": suspected_papers,
        "is_mixed_source": len(suspected_papers) > 1,
        "suspected_setters": suspected_setters[:15],
        "affected_centers": list(affected_centers_map.values()),
        "classification_breakdown": {
            "exact_match": exact_cnt,
            "modified_match": modified_cnt,
            "possible_match": possible_cnt,
            "setter_memory_candidate": setter_mem_cnt,
            "decoy_candidate": decoy_cnt,
            "unmatched": unmatched_cnt,
        },
        "uncertainty_notice": (
            "Text similarity and n-gram overlap provide statistical investigative leads, "
            "not conclusive proof of wrongdoing. Shared questions across papers, decoy items, "
            "or single approximate matches should never trigger automatic accusations."
        ),
    }

    report = LeakReport(
        report_code=f"LEAK-{uuid.uuid4().hex[:8].upper()}",
        title=title.strip() or "Leak Investigation Report",
        uploaded_by_id=actor.id,
        source_type=source_type,
        total_leaked_questions=len(leaked_questions),
        exact_matches=exact_cnt,
        modified_matches=modified_cnt,
        possible_matches=possible_cnt + setter_mem_cnt,
        unmatched_count=unmatched_cnt + decoy_cnt,
        summary_json=summary,
        thresholds_json=cfg,
    )
    db.add(report)
    db.flush()

    for m in match_records:
        m.report_id = report.id
        db.add(m)

    record_audit_event(
        db,
        actor=actor,
        action="leak_investigation",
        entity_type="leak_report",
        entity_id=report.id,
        metadata={
            "report_code": report.report_code,
            "total_leaked": len(leaked_questions),
            "exact": exact_cnt,
            "modified": modified_cnt,
            "suspected_papers_count": len(suspected_papers),
        },
    )
    db.commit()
    db.refresh(report)
    return report
