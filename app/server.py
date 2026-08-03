"""SkyBot API server — FastAPI + SSE streaming chat.

Run (from X:\\SkyBot):
    SkyBotVenv\\Scripts\\python.exe -m uvicorn app.server:app --port 8977
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import config, knowledge, llm, webref
from app.retriever import Retriever
from app.sap_nav import nav_context
from app.sap_schema import schema_context

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INDEX_DIR = PROJECT_ROOT / "data" / "index"
STATIC_DIR = PROJECT_ROOT / "static"

app = FastAPI(title="SkyBot — SAP B1 Assistant")

retriever = Retriever(INDEX_DIR)
INDEX_LOADED = retriever.load()


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []  # [{role: "user"|"assistant", content: str}]


class KnowledgeEntry(BaseModel):
    title: str
    content: str
    topic: str = "General Tips"
    author: str = ""


class ApiKeyIn(BaseModel):
    api_key: str
    model: str = ""


# Below this reranker score a chunk is treated as not really relevant, so the
# "not found in the internal documentation" fallback kicks in instead.
# Measured on the cross-encoder's scale: off-topic questions ("how do I bake a
# cake") score 0.000, a correctly-answered paraphrase can score as low as 0.17,
# and direct hits exceed 1.2. So the floor only has to clear zero — set higher
# and genuinely-answered paraphrases get thrown away.
MIN_HIT_SCORE = 0.02


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def status() -> dict:
    provider, model = llm.detect_provider()
    docs = {c["source"] for c in retriever.chunks}
    return {
        "provider": provider,
        "model": model,
        "index_loaded": INDEX_LOADED,
        "chunks": len(retriever.chunks),
        "documents": len(docs),
    }


@app.get("/api/settings")
def settings_get() -> dict:
    key, provider, model, source = config.get_key()
    return {"has_key": bool(key), "masked": config.masked(key) if key else "",
            "provider": provider, "model": model, "source": source,
            "config_path": str(config.CONFIG_FILE)}


@app.post("/api/settings")
def settings_set(body: ApiKeyIn) -> dict:
    ok, message = config.validate_key(body.api_key)
    if not ok:
        return {"ok": False, "error": message}
    cfg = config.set_key(body.api_key, body.model)
    return {"ok": True, "message": message,
            "provider": cfg["provider"], "model": cfg["model"]}


@app.delete("/api/settings")
def settings_clear() -> dict:
    config.clear_key()
    return {"ok": True}


@app.get("/api/knowledge")
def knowledge_list() -> dict:
    return {"topics": knowledge.CATEGORIES, "entries": knowledge.list_entries()}


@app.post("/api/knowledge")
def knowledge_add(entry: KnowledgeEntry) -> dict:
    title = entry.title.strip()
    content = entry.content.strip()
    if len(title) < 3 or len(content) < 20:
        return {"ok": False, "error": "Title (min 3 chars) and content (min 20 chars) required."}
    path = knowledge.save_entry(title, content, entry.topic, entry.author)
    new_chunks = knowledge.entry_chunks(path)
    retriever.chunks.extend(new_chunks)
    retriever.rebuild_from_chunks()  # searchable immediately, persisted to disk
    return {"ok": True, "file": path.name, "chunks_added": len(new_chunks),
            "total_chunks": len(retriever.chunks)}


@app.delete("/api/knowledge/{filename}")
def knowledge_delete(filename: str) -> dict:
    if not knowledge.delete_entry(filename):
        return {"ok": False, "error": "Entry not found."}
    source = f"Knowledge Base\\{filename}"
    retriever.chunks = [c for c in retriever.chunks if c["source"] != source]
    retriever.rebuild_from_chunks()
    return {"ok": True, "total_chunks": len(retriever.chunks)}


@app.post("/api/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    question = req.message.strip()
    hits = retriever.search(question, k=6) if INDEX_LOADED else []
    # Drop weak tail hits so the fallback rule actually triggers on misses.
    # Thresholds are on the reranker's scale (roughly 0-4, see app/rerank.py):
    # an absolute floor catches "nothing relevant exists", the relative one
    # trims the tail when there is a clear winner.
    if hits:
        top = hits[0]["score"]
        hits = [h for h in hits if h["score"] > max(MIN_HIT_SCORE, top * 0.35)]
    schema_block, schema_tables = schema_context(question)
    nav_block, nav_matches = nav_context(question)
    # Official web references (SAP SDK Help 10.0 + erpref 9.3), cached locally.
    # "Which table holds column X?" — needs the full schema, so it only works
    # once tools/fetch_all_tables.py has been run.
    col_block, col_hits = webref.column_lookup_context(question)
    if col_block:
        schema_block = (schema_block + "\n\n" + col_block).strip()

    # "What is object type 17?" / "object type for a sales order?"
    obj_block, _obj_hits = webref.object_type_context(question)
    if obj_block:
        schema_block = (schema_block + "\n\n" + obj_block).strip()

    tables = webref.detect_tables(question, extra_candidates=schema_tables)
    webrefs: list[dict] = []
    if tables:
        web_block, webrefs = webref.webref_context(question, tables)
        if web_block:
            schema_block = (schema_block + "\n\n" + web_block).strip()
            schema_tables = list(dict.fromkeys(schema_tables + [w["table"] for w in webrefs]))

    def event_stream():
        meta = {
            "sources": [
                {"n": i, "source": llm.display_source(h), "unit": h["unit"],
                 "category": h["category"], "score": h["score"]}
                for i, h in enumerate(hits, 1)
            ],
            "schema_tables": schema_tables,
            "nav": [{"name": m["name"], "path": m["path"]} for m in nav_matches],
            "webrefs": webrefs,
        }
        yield f"event: meta\ndata: {json.dumps(meta, ensure_ascii=False)}\n\n"
        # Keep only the last few turns of history, text-only.
        history = [
            {"role": m["role"], "content": str(m["content"])[:4000]}
            for m in req.history[-6:]
            if m.get("role") in ("user", "assistant") and m.get("content")
        ]
        for token in llm.answer_stream(question, hits, schema_block, history,
                                       nav_block=nav_block, nav_matches=nav_matches):
            yield f"data: {json.dumps(token, ensure_ascii=False)}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
