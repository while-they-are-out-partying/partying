"""Shared text normalization utilities for duplicate detection and leak matching."""

import re
import hashlib

_LEADING_NUM_RE = re.compile(r"^\s*(?:q(?:uestion)?\s*\d+|\(?\d+\)?)\s*[.:)\-]\s*", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
# Strip non-math punctuation while keeping + - * / = ^ < > % ( ) [ ] { } . inside numbers
_PUNCT_STRIP_RE = re.compile(r"[,;:!?\"'`~@#&_\\|]+")
_TRAILING_DOT_RE = re.compile(r"(?<!\d)\.(?!\d)")


def normalize_question_text(text: str, strip_leading_number: bool = False) -> str:
    """Normalize question text while preserving meaningful math/technical symbols."""
    if not text:
        return ""
    cleaned = text.strip()
    if strip_leading_number:
        cleaned = _LEADING_NUM_RE.sub("", cleaned)
    cleaned = cleaned.lower()
    cleaned = _PUNCT_STRIP_RE.sub(" ", cleaned)
    cleaned = _TRAILING_DOT_RE.sub(" ", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def normalized_question_hash(text: str) -> str:
    norm = normalize_question_text(text)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()
