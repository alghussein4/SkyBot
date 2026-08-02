"""Semantic embeddings for hybrid retrieval.

Uses fastembed (ONNX, CPU) with BAAI/bge-small-en-v1.5. Static embeddings were
tried first and were too weak for this corpus — they matched "salespeople" and
"customers" topically instead of finding the Data Ownership lesson that
actually answers "stop my salespeople seeing each other's customers".

Everything here degrades gracefully: if fastembed is not installed, or the
model cannot be downloaded (offline, or a corporate network blocking the model
host), `available()` returns False and SkyBot falls back to BM25-only search.
Search still works — it just loses the meaning-based half.
"""

from __future__ import annotations

import threading
from pathlib import Path

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIM = 384

# bge models are trained with an instruction prefix on the query side only.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

_model = None
_state = "unknown"          # unknown | ready | unavailable
_lock = threading.Lock()


def _load():
    """Load the encoder once. Never raises — failure just disables semantics."""
    global _model, _state
    if _state != "unknown":
        return _model
    with _lock:
        if _state != "unknown":
            return _model
        try:
            from fastembed import TextEmbedding
            _model = TextEmbedding(MODEL_NAME)
            _state = "ready"
        except Exception:
            _model, _state = None, "unavailable"
    return _model


def available() -> bool:
    return _load() is not None


def status() -> str:
    _load()
    return _state


def encode(texts: list[str]) -> "object | None":
    """Embed documents. Returns an (n, DIM) float32 array, or None."""
    model = _load()
    if model is None or not texts:
        return None
    import numpy as np

    vectors = np.asarray(list(model.embed(texts)), dtype="float32")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.clip(norms, 1e-9, None)


def encode_query(query: str) -> "object | None":
    """Embed one query (with the bge query prefix). Returns (DIM,) or None."""
    model = _load()
    if model is None:
        return None
    import numpy as np

    vector = np.asarray(list(model.query_embed(QUERY_PREFIX + query))[0],
                        dtype="float32")
    return vector / max(float(np.linalg.norm(vector)), 1e-9)


# --------------------------------------------------------------- persistence

def save_vectors(path: Path, vectors) -> None:
    """Store as float16 — halves the file with no measurable ranking loss."""
    import numpy as np

    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, vectors.astype("float16"))


def load_vectors(path: Path, expected_rows: int):
    """Load chunk vectors, or None if missing/stale/unreadable."""
    if not path.exists():
        return None
    try:
        import numpy as np

        vectors = np.load(path).astype("float32")
    except Exception:
        return None
    if vectors.ndim != 2 or vectors.shape[0] != expected_rows or vectors.shape[1] != DIM:
        return None                      # index rebuilt without re-embedding
    return vectors
