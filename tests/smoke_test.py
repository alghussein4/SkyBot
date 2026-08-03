"""End-to-end smoke test against a running SkyBot.

Start SkyBot first (Desktop shortcut or .\\run.ps1), then:
    SkyBotVenv\\Scripts\\python.exe tests\\smoke_test.py

Checks every feature: retrieval, hybrid search, reranking, navigation, schema
grounding, the live official-schema lookups, the knowledge base, settings, and
Arabic. Questions are paced to stay inside the Gemini free tier's rate limit.
"""

from __future__ import annotations

import json
import sys
import time

import httpx

BASE = "http://127.0.0.1:8977"
PACE_SECONDS = 7          # free tier allows ~10-15 requests/minute
C = httpx.Client(timeout=120.0, trust_env=False)
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def ask(message: str) -> tuple[str, dict]:
    text, meta, event = [], {}, None
    with C.stream("POST", f"{BASE}/api/chat",
                  json={"message": message, "history": []}) as r:
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:].strip()
            elif line.startswith("data: "):
                payload = line[6:]
                if event == "meta":
                    meta, event = json.loads(payload), None
                elif event == "done":
                    break
                else:
                    try:
                        text.append(json.loads(payload))
                    except ValueError:
                        pass
    time.sleep(PACE_SECONDS)
    return "".join(text), meta


def main() -> None:
    print("=" * 66, "\nSkyBot smoke test\n", "=" * 66, sep="")

    try:
        status = C.get(f"{BASE}/api/status").json()
    except Exception as exc:
        print(f"Cannot reach SkyBot at {BASE} — is it running?  ({exc})")
        sys.exit(1)

    check("server up, index loaded",
          status.get("index_loaded") and status.get("chunks", 0) > 3000,
          f"{status.get('documents')} docs / {status.get('chunks')} chunks")
    has_llm = status.get("provider") not in (None, "", "extractive")
    check("LLM provider configured", has_llm, str(status.get("provider")))

    page = C.get(f"{BASE}/").text
    check("UI serves with all controls",
          all(x in page for x in ["SkyBot", "kbAddBtn", "setBtn", "skytech-logo"]))

    settings = C.get(f"{BASE}/api/settings").json()
    check("key stored and masked", not settings["has_key"] or "•" in settings["masked"],
          settings.get("masked") or "no key")
    bad = C.post(f"{BASE}/api/settings", json={"api_key": "AIzaBogusKey1234567890"}).json()
    check("invalid key rejected", bad.get("ok") is False)
    check("rejected key did not overwrite the good one",
          C.get(f"{BASE}/api/settings").json()["has_key"] == settings["has_key"])

    # ---- retrieval quality (works with or without an LLM key)
    _, meta = ask("How do approval processes work in SAP Business One?")
    sources = [s["source"] for s in meta.get("sources", [])]
    check("approval question retrieves the approval material",
          any("Approval" in s for s in sources), sources[0] if sources else "none")

    _, meta = ask("I need to stop my salespeople from seeing each other's customers")
    sources = [s["source"] for s in meta.get("sources", [])]
    check("PARAPHRASE resolves via semantic search (Data Ownership)",
          any("DataOwnership" in s or "Ownership" in s for s in sources),
          sources[0] if sources else "none")

    answer, meta = ask("where can i find business partner master data")
    check("navigation path answered", "Modules > Business Partners" in answer)
    check("navigation shown in sources", bool(meta.get("nav")))

    answer, meta = ask("HANA SQL for open A/R invoices per customer with totals")
    check("SQL uses real tables", "OINV" in answer and "SELECT" in answer.upper())
    check("schema reference attached", bool(meta.get("schema_tables")))

    _, meta = ask("what columns does OACP have?")
    check("official schema fetched live",
          bool(meta.get("webrefs")),
          ", ".join(f"{w['table']}({w['cols']})" for w in meta.get("webrefs", [])))

    answer, _ = ask("وين بلاقي بيانات شريك الاعمال؟")
    check("Arabic question handled", len(answer) > 40)

    # ---- knowledge base round trip
    before = C.get(f"{BASE}/api/knowledge").json()["entries"]
    added = C.post(f"{BASE}/api/knowledge", json={
        "title": "smoke test entry", "content": "temporary entry from the smoke test",
        "topic": "General Tips", "author": "smoke test"}).json()
    mid = C.get(f"{BASE}/api/knowledge").json()["entries"]
    removed = C.delete(f"{BASE}/api/knowledge/{added['file']}").json()
    after = C.get(f"{BASE}/api/knowledge").json()["entries"]
    check("knowledge add / list / delete",
          added.get("ok") and len(mid) == len(before) + 1
          and removed.get("ok") and len(after) == len(before),
          f"{len(before)} entries")
    check("path traversal blocked",
          C.delete(f"{BASE}/api/knowledge/..%5C..%5Capp%5Cserver.py").json().get("ok") is False)

    print("=" * 66)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"{passed}/{len(results)} checks passed")
    for name, ok, detail in results:
        if not ok:
            print(f"  FAILED: {name} — {detail}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
