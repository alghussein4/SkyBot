"""BM25 retrieval over the ingested chunk index.

Pure-Python BM25 (Okapi) with an inverted index — no native deps, fast
enough for a corpus of a few thousand chunks. Also applies a light
phrase/exact-term boost so SAP identifiers like "OINV" rank precisely.
"""

from __future__ import annotations

import json
import math
import pickle
import re
from collections import Counter
from pathlib import Path

_TOKEN_RE = re.compile(r"[a-z0-9@_؀-ۿ]+")

# Arabic → English SAP terms (docs are English; translate query tokens, full weight).
_AR_TERMS = {
    "فاتورة": ["invoice"], "فواتير": ["invoices", "invoice"],
    "مبيعات": ["sales"], "بيع": ["sales", "sell"],
    "شراء": ["purchasing", "purchase"], "مشتريات": ["purchasing", "purchase"],
    "عميل": ["customer"], "عملاء": ["customers", "customer"],
    "مورد": ["vendor", "supplier"], "موردين": ["vendors", "vendor"],
    "صنف": ["item"], "اصناف": ["items", "item"], "أصناف": ["items", "item"],
    "مادة": ["item"], "مخزون": ["inventory", "stock"],
    "مستودع": ["warehouse"], "مستودعات": ["warehouses", "warehouse"],
    "امر": ["order"], "أمر": ["order"], "طلب": ["order", "request"],
    "عرض": ["quotation", "offer"], "تسليم": ["delivery"],
    "دفعة": ["payment"], "دفعات": ["payments", "payment"], "دفع": ["payment"],
    "قيد": ["journal", "entry"], "قيود": ["journal", "entries"],
    "حساب": ["account"], "حسابات": ["accounts", "accounting"],
    "تقرير": ["report"], "تقارير": ["reports", "report"],
    "انشئ": ["create"], "إنشاء": ["create"], "انشاء": ["create"],
    "اضافة": ["add"], "إضافة": ["add"], "تعريف": ["define", "setup"],
    "استعلام": ["query"], "استعلامات": ["queries", "query"],
    "ضريبة": ["tax"], "خصم": ["discount"], "سعر": ["price"], "اسعار": ["prices", "pricing"],
    "ارتجاع": ["return"], "مرتجع": ["return", "returns"],
    "انتاج": ["production"], "إنتاج": ["production"], "تصنيع": ["production"],
    "موافقة": ["approval"], "موافقات": ["approval", "approvals"],
    "صلاحيات": ["authorizations", "authorization"],
    "مستخدم": ["user"], "مستخدمين": ["users", "user"],
    "حقل": ["field"], "حقول": ["fields", "field"], "جدول": ["table"],
    "شريك": ["business", "partner"], "شركاء": ["business", "partners", "partner"],
    "بيانات": ["data", "master"],
}

# Common SAP-domain synonyms folded at query time to improve recall.
_SYNONYMS = {
    "ar": ["receivable", "receivables"],
    "ap": ["payable", "payables"],
    "grpo": ["goods", "receipt", "po"],
    "bp": ["business", "partner"],
    "je": ["journal", "entry"],
    "invoice": ["oinv"],
    "customer": ["ocrd"],
    "vendor": ["ocrd", "supplier"],
    "item": ["oitm"],
    "warehouse": ["owhs"],
    "order": ["ordr"],
}


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class BM25Index:
    K1 = 1.5
    B = 0.75

    def __init__(self) -> None:
        self.postings: dict[str, list[tuple[int, int]]] = {}
        self.doc_len: list[int] = []
        self.avg_len: float = 0.0
        self.n_docs: int = 0

    def build(self, texts: list[str]) -> None:
        self.n_docs = len(texts)
        for doc_id, text in enumerate(texts):
            tokens = tokenize(text)
            self.doc_len.append(len(tokens))
            for term, tf in Counter(tokens).items():
                self.postings.setdefault(term, []).append((doc_id, tf))
        self.avg_len = (sum(self.doc_len) / self.n_docs) if self.n_docs else 1.0

    def _idf(self, term: str) -> float:
        df = len(self.postings.get(term, ()))
        if df == 0:
            return 0.0
        return math.log(1 + (self.n_docs - df + 0.5) / (df + 0.5))

    def search(self, query: str, k: int = 8) -> list[tuple[int, float]]:
        terms = tokenize(query)
        # Translate Arabic tokens to English doc vocabulary (full weight).
        primary = list(terms)
        for t in terms:
            primary.extend(_AR_TERMS.get(t, ()))
        expanded = list(primary)
        for t in primary:
            expanded.extend(_SYNONYMS.get(t, ()))
        scores: dict[int, float] = {}
        for term in set(expanded):
            idf = self._idf(term)
            if idf == 0.0:
                continue
            weight = 1.0 if term in primary else 0.4  # synonyms count less
            for doc_id, tf in self.postings[term]:
                denom = tf + self.K1 * (1 - self.B + self.B * self.doc_len[doc_id] / self.avg_len)
                scores[doc_id] = scores.get(doc_id, 0.0) + weight * idf * tf * (self.K1 + 1) / denom
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        return ranked[:k]


class Retriever:
    def __init__(self, index_dir: Path) -> None:
        self.index_dir = index_dir
        self.chunks: list[dict] = []
        self.bm25 = BM25Index()

    # ------------------------------------------------------------ persistence

    def save(self) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        with open(self.index_dir / "chunks.jsonl", "w", encoding="utf-8") as f:
            for chunk in self.chunks:
                f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
        with open(self.index_dir / "bm25.pkl", "wb") as f:
            pickle.dump(self.bm25, f)

    def load(self) -> bool:
        """Load the index. Only chunks.jsonl is required — the BM25 search
        cache is rebuilt from it (<1s) when missing, so the repository never
        has to ship a pickle file (which would execute code on load)."""
        chunks_path = self.index_dir / "chunks.jsonl"
        if not chunks_path.exists():
            return False
        with open(chunks_path, encoding="utf-8") as f:
            self.chunks = [json.loads(line) for line in f if line.strip()]

        bm25_path = self.index_dir / "bm25.pkl"
        if bm25_path.exists():
            try:
                with open(bm25_path, "rb") as f:
                    self.bm25 = pickle.load(f)
                return True
            except Exception:
                pass  # stale or corrupt cache — fall through and rebuild

        self.bm25 = BM25Index()
        self.bm25.build([c["text"] for c in self.chunks])
        try:
            with open(bm25_path, "wb") as f:
                pickle.dump(self.bm25, f)
        except OSError:
            pass  # read-only install folder: just rebuild on each start
        return True

    # ------------------------------------------------------------ build/query

    def build(self, chunks: list[dict]) -> None:
        self.chunks = chunks
        self.bm25 = BM25Index()
        self.bm25.build([c["text"] for c in chunks])

    KB_BOOST = 1.3  # senior expert notes outrank generic courseware

    def search(self, query: str, k: int = 8) -> list[dict]:
        hits = []
        for doc_id, score in self.bm25.search(query, k=k * 2):
            chunk = dict(self.chunks[doc_id])
            if chunk.get("category") == "Expert Knowledge":
                score *= self.KB_BOOST
            chunk["score"] = round(score, 3)
            hits.append(chunk)
        hits.sort(key=lambda c: c["score"], reverse=True)
        return hits[:k]

    def rebuild_from_chunks(self) -> None:
        """Re-index the current chunk list in place (after live KB changes)."""
        self.build(self.chunks)
        self.save()
