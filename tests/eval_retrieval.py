"""Retrieval quality benchmark.

    SkyBotVenv\\Scripts\\python.exe tests\\eval_retrieval.py
    SkyBotVenv\\Scripts\\python.exe tests\\eval_retrieval.py --save baseline
    SkyBotVenv\\Scripts\\python.exe tests\\eval_retrieval.py --compare baseline

A fixed set of realistic SAP questions, each with the source document that
should answer it. Scores how often the right document is retrieved and how
highly it ranks, so changes to chunking/search/ranking can be measured instead
of guessed at.

Metrics
  recall@k  fraction of questions with a correct source anywhere in the top k
  MRR       mean reciprocal rank of the first correct source (1.0 = always #1)
  P@1       fraction of questions whose very top hit is correct
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.retriever import Retriever  # noqa: E402

INDEX_DIR = Path(__file__).resolve().parent.parent / "data" / "index"
RESULTS_DIR = Path(__file__).resolve().parent / "results"

# (question, [substrings — a hit counts if any appears in the chunk's source])
#
# Expectations point at SPECIFIC lesson files, not the 500+ page course PDFs,
# so a lucky hit on a huge document does not count as success.
#
# Three deliberate groups:
#   DIRECT      wording close to the documentation  — the easy case
#   PARAPHRASE  business language, little vocabulary overlap — tests semantics
#   IDENTIFIER  exact SAP tokens — tests that keyword precision is not lost
CASES: list[tuple[str, list[str]]] = [
    # ---------------------------------------------------------- DIRECT
    ("What are User-Defined Fields and how do I add one?", ["UserDefinedFields"]),
    ("How do approval processes work in SAP Business One?", ["ApprovalProcesses"]),
    ("How do I write a query in the Query Generator?", ["Queries"]),
    ("How do I set up alerts?", ["Alerts"]),
    ("How does MRP work and how do I run it?", ["MRP"]),
    ("What inventory valuation methods are available?", ["Valuation", "ValMethods"]),
    ("How do I set up user authorizations and permissions?",
     ["Authorizations", "Users_Groups"]),
    ("How does internal reconciliation work?", ["InternalRecon"]),
    ("How do I update a price list?", ["Pricelist"]),
    ("What is data ownership and how is it configured?", ["DataOwnership"]),
    ("How do I set up document numbering series?", ["DocumentMasterDataNumbering"]),
    ("How do user-defined values work?", ["UserDefinedValues"]),
    ("What is the SAP Business One implementation methodology?",
     ["ImplementationMethodology"]),
    ("What are the key settings during implementation?", ["Key_Settings"]),
    ("How do I connect Crystal Reports to SAP Business One?", ["Crystal"]),
    ("How do I use Power BI with SAP Business One data?", ["Power BI"]),
    ("What financial reports does SAP Business One provide?", ["FinReports"]),
    ("How does the support process and tools work?", ["SupportProcTool"]),

    # ------------------------------------------------------ PARAPHRASE
    # Business phrasing a consultant would actually type. Little or no
    # vocabulary overlap with the slide titles.
    ("I need to stop my salespeople from seeing each other's customers",
     ["DataOwnership"]),
    ("a purchase order went through without the manager signing off on it",
     ["ApprovalProcesses"]),
    ("I want the system to email me automatically when stock runs low",
     ["Alerts"]),
    ("where do I store a customer's contract expiry date, there's no field for it",
     ["UserDefinedFields"]),
    ("our invoice numbers need to restart at 1 every January",
     ["DocumentMasterDataNumbering"]),
    ("how do I work out what the goods sitting in my warehouse are worth",
     ["Valuation", "ValMethods"]),
    ("a customer buys in bulk so they should automatically get a cheaper rate",
     ["DiscGrp", "Pricing"]),
    ("the system should work out what I need to manufacture and buy",
     ["MRP"]),
    ("I need to pull data out of the database myself for a custom report",
     ["Queries"]),
    ("two payments and an invoice need to be matched off against each other",
     ["InternalRecon"]),
    ("what steps should we follow when rolling this out for a new client",
     ["ImplementationMethodology"]),
    ("a new employee needs access but only to the sales screens",
     ["Authorizations", "Users_Groups"]),

    # ------------------------------------------------------ IDENTIFIER
    # Exact tokens: keyword precision must survive the semantic layer.
    ("What does the OINV table store?", ["SDK Help", "TB1000", "Queries"]),
    ("What is the OCRD table used for?", ["SDK Help", "TB1000", "Queries"]),
]

K_VALUES = (1, 3, 5, 8)


def evaluate(retriever: Retriever, k_max: int = 8, rerank: bool = True) -> dict:
    per_case, mrr_total = [], 0.0
    hits_at = {k: 0 for k in K_VALUES}
    t0 = time.time()

    for question, expected in CASES:
        results = retriever.search(question, k=k_max, rerank=rerank)
        rank = None
        for i, chunk in enumerate(results, 1):
            src = chunk.get("source", "")
            if any(e.lower() in src.lower() for e in expected):
                rank = i
                break
        if rank:
            mrr_total += 1.0 / rank
            for k in K_VALUES:
                if rank <= k:
                    hits_at[k] += 1
        per_case.append({
            "question": question, "expected": expected, "rank": rank,
            "top_source": Path(results[0]["source"]).name if results else None,
        })

    n = len(CASES)
    return {
        "n": n,
        "elapsed_s": round(time.time() - t0, 2),
        "MRR": round(mrr_total / n, 4),
        "recall": {f"@{k}": round(hits_at[k] / n, 4) for k in K_VALUES},
        "misses": [c["question"] for c in per_case if c["rank"] is None],
        "cases": per_case,
    }


def show(label: str, r: dict) -> None:
    print(f"\n{label}")
    print(f"  questions   {r['n']}    ({r['elapsed_s']}s)")
    print(f"  MRR         {r['MRR']:.3f}")
    for k in K_VALUES:
        print(f"  recall@{k}    {r['recall'][f'@{k}']:.3f}")
    if r["misses"]:
        print(f"  not found in top {K_VALUES[-1]} ({len(r['misses'])}):")
        for q in r["misses"]:
            print(f"    - {q}")


def compare(base: dict, new: dict) -> None:
    print("\n" + "=" * 62)
    print("COMPARISON  (baseline -> current)")
    print("=" * 62)

    def line(name, a, b, fmt="{:.3f}"):
        delta = b - a
        arrow = "+" if delta > 0.0005 else ("-" if delta < -0.0005 else "=")
        print(f"  {name:<12} {fmt.format(a)}  ->  {fmt.format(b)}   {arrow}{abs(delta):.3f}")
    line("MRR", base["MRR"], new["MRR"])
    for k in K_VALUES:
        line(f"recall@{k}", base["recall"][f"@{k}"], new["recall"][f"@{k}"])
    fixed = set(base["misses"]) - set(new["misses"])
    broke = set(new["misses"]) - set(base["misses"])
    if fixed:
        print(f"\n  newly found ({len(fixed)}):")
        for q in sorted(fixed):
            print(f"    + {q}")
    if broke:
        print(f"\n  newly missing ({len(broke)}):")
        for q in sorted(broke):
            print(f"    - {q}")
    if not fixed and not broke:
        print("\n  same questions answered; ranking may still have shifted")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", metavar="NAME", help="store this run for later comparison")
    ap.add_argument("--compare", metavar="NAME", help="compare against a stored run")
    ap.add_argument("--no-rerank", action="store_true", help="skip the reranking stage")
    ap.add_argument("--no-semantic", action="store_true", help="force BM25-only search")
    args = ap.parse_args()

    retriever = Retriever(INDEX_DIR)
    if not retriever.load():
        raise SystemExit(f"No index at {INDEX_DIR}. Run: python -m app.ingest")
    if args.no_semantic:
        retriever.vectors = None
    mode = ("BM25" if retriever.vectors is None else "hybrid")
    mode += "" if args.no_rerank else " + rerank"
    print(f"index: {len(retriever.chunks)} chunks   |   mode: {mode}")

    result = evaluate(retriever, rerank=not args.no_rerank)
    result["mode"] = mode
    show("CURRENT", result)

    if args.compare:
        path = RESULTS_DIR / f"{args.compare}.json"
        if not path.exists():
            raise SystemExit(f"no saved run named '{args.compare}' ({path})")
        compare(json.loads(path.read_text(encoding="utf-8")), result)

    if args.save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        path = RESULTS_DIR / f"{args.save}.json"
        path.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"\nsaved as '{args.save}' -> {path}")


if __name__ == "__main__":
    main()
