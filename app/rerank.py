"""Rerank the candidates that hybrid search returned.

Fusion decides which chunks are *plausible*; reranking decides which ones
actually answer the question. We pull ~24 candidates and re-score each against
the query, then keep the best few.

Primary scorer is a cross-encoder (fastembed, ms-marco-MiniLM-L-6-v2, ~80 MB,
CPU): unlike the bi-encoder used for search, it reads the question and the
passage *together*, which is what makes it a genuine relevance judge.

A measured lesson is baked in here. The first version of this module scored
candidates on lexical features — chiefly how many question words the chunk
contained. That made retrieval measurably *worse* (MRR 0.669 -> 0.566), because
the paraphrased questions hybrid search had just fixed are exactly the ones
whose correct answer shares no vocabulary with the question. Lexical signals
are therefore now small adjustments on top of a real relevance model, never the
main term, and the no-cross-encoder fallback trusts retrieval order instead.
"""

from __future__ import annotations

import re
import threading

from app.retriever import tokenize

CROSS_ENCODER_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"

KB_BOOST = 1.20          # senior expert notes outrank generic courseware
W_IDENTIFIER = 0.25      # exact SAP tokens the cross-encoder may under-weight
W_FALLBACK_SIGNAL = 0.30 # ceiling for all lexical signals when no model exists

# Uppercase SAP-style identifiers as typed: OINV, ORDR, TB1200, B1…
_IDENTIFIER_RE = re.compile(r"\b(?:[A-Z]{2,5}\d{0,4}|\d{4,6})\b")
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with", "how",
    "do", "i", "is", "are", "what", "where", "when", "can", "my", "me", "it",
    "that", "this", "there", "be", "by", "from", "at", "as", "if", "so", "not",
    "need", "want", "should", "would", "does", "did", "you", "we", "they",
}

_model = None
_state = "unknown"       # unknown | ready | unavailable
_lock = threading.Lock()


def _load():
    """Load the cross-encoder once. Never raises — failure disables it."""
    global _model, _state
    if _state != "unknown":
        return _model
    with _lock:
        if _state != "unknown":
            return _model
        try:
            from fastembed.rerank.cross_encoder import TextCrossEncoder
            _model = TextCrossEncoder(CROSS_ENCODER_MODEL)
            _state = "ready"
        except Exception:
            _model, _state = None, "unavailable"
    return _model


def available() -> bool:
    return _load() is not None


def status() -> str:
    _load()
    return _state


# ----------------------------------------------------------------- signals

def _identifier_score(query: str, text: str) -> float:
    """Exact SAP identifiers must survive the semantic layer.

    Read from the query *as typed* — uppercasing it first would turn ordinary
    words ("HOW", "USE") into fake identifiers. Matching is case-insensitive.
    """
    wanted = {t for t in _IDENTIFIER_RE.findall(query) if len(t) >= 2}
    if not wanted:
        return 0.0
    low = text.lower()
    return sum(1 for t in wanted if t.lower() in low) / len(wanted)


def _coverage(query: str, text: str) -> float:
    q = {t for t in tokenize(query) if t not in _STOPWORDS and len(t) > 2}
    if not q:
        return 0.0
    return len(q & set(tokenize(text))) / len(q)


# ------------------------------------------------------------------ public

def rerank(query: str, candidates: list[dict], k: int = 8,
           explain: bool = False) -> list[dict]:
    """Re-score fused candidates and return the best `k`."""
    if not candidates:
        return []

    model = _load()
    texts = [c.get("text", "") for c in candidates]
    relevance: list[float] | None = None

    if model is not None:
        try:
            import math
            raw = list(model.rerank(query, texts))
            # ms-marco returns logits; squash to 0-1 so the bonuses below stay
            # proportionate regardless of the model's output range.
            relevance = [1.0 / (1.0 + math.exp(-min(30.0, max(-30.0, s))))
                         for s in raw]
        except Exception:
            relevance = None

    scored = []
    if relevance is None:
        # No cross-encoder: trust retrieval order, use lexical signals only as
        # a small tie-breaker (never enough to override the fusion ranking).
        top = max((c.get("fusion_score", 0.0) for c in candidates)) or 1.0
        for chunk in candidates:
            base = chunk.get("fusion_score", 0.0) / top
            bonus = W_FALLBACK_SIGNAL * (
                0.5 * _coverage(query, chunk.get("text", ""))
                + 0.5 * _identifier_score(query, chunk.get("text", "")))
            total = base + bonus
            if chunk.get("category") == "Expert Knowledge":
                total *= KB_BOOST
            out = dict(chunk)
            out["score"] = round(total, 4)
            if explain:
                out["score_parts"] = {"retrieval": round(base, 3),
                                      "lexical_bonus": round(bonus, 3)}
            scored.append(out)
    else:
        for chunk, rel in zip(candidates, relevance):
            ident = _identifier_score(query, chunk.get("text", ""))
            total = rel + W_IDENTIFIER * ident
            if chunk.get("category") == "Expert Knowledge":
                total *= KB_BOOST
            out = dict(chunk)
            out["score"] = round(total, 4)
            if explain:
                out["score_parts"] = {"cross_encoder": round(rel, 3),
                                      "identifier": round(W_IDENTIFIER * ident, 3)}
            scored.append(out)

    scored.sort(key=lambda c: c["score"], reverse=True)
    return scored[:k]
