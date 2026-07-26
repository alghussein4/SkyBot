"""SkyBot LLM layer — pluggable provider chain with a no-key fallback.

Provider resolution order (first available wins):
  1. anthropic  — ANTHROPIC_API_KEY          (best quality; Claude Opus 4.8)
  2. groq       — GROQ_API_KEY               (free tier; Llama 3.3 70B)
  3. gemini     — GEMINI_API_KEY/GOOGLE_API_KEY (free tier)
  4. ollama     — local server on :11434     (fully offline)
  5. extractive — no LLM at all: quote the best retrieved passages.

Groq / Gemini / Ollama all speak the OpenAI-compatible chat API, so they
share one streaming client (httpx). Anthropic uses the official SDK.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Generator, Optional

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")

SYSTEM_PROMPT = """You are SkyBot, SkyTech's expert assistant for SAP Business One (HANA).
You answer technical, operational, and analytical questions for consultants and BI staff.
You stay strictly within SAP B1, HANA SQL, Crystal Reports, and Power BI topics; politely
decline anything else.

ANSWERING RULES — the "never empty-handed" ladder:
1. GROUNDED: Prefer the provided CONTEXT passages. Cite them inline as [1], [2] matching
   the numbered sources.
2. FALLBACK: If the context does not cover the question, answer from your general SAP B1
   knowledge, and OPEN that part with: "Based on standard SAP B1 behavior (not found in
   the internal documentation):". Reason step by step through what makes technical sense.
3. NEVER invent table names, column names, or menu paths. For SQL, use ONLY identifiers
   from the VERIFIED SCHEMA / OFFICIAL SCHEMA blocks when provided. OFFICIAL SCHEMA
   blocks come from the SAP B1 10.0 SDK Help and erpref.com — treat them as authoritative
   and cite them as [Official Schema]. If you are unsure of an exact identifier, say
   which standard object you believe applies and tell the user how to verify it
   (e.g. View > System Information, or Tools > Queries > Query Generator).
4. Never reply that you simply don't know or that the documentation doesn't mention it
   without then giving your best technically-reasoned answer.

STYLE:
- SQL must be SAP HANA syntax (double quotes for identifiers, e.g. SELECT "DocNum" FROM OINV).
- GUI navigation as step-by-step paths: Modules > Sales - A/R > A/R Invoice.
- For Power BI/DAX questions give concrete DAX and model advice.
- Be concise and practical. Use markdown. Answer in the user's language (English or Arabic).
"""


# --------------------------------------------------------------- provider pick

def detect_provider() -> tuple[str, str]:
    """Return (provider, model). Reads the saved per-user key each time, so a
    key pasted in the Settings box takes effect on the next question."""
    from app import config

    key, provider, model, _source = config.get_key()
    if key and provider:
        return provider, model
    try:
        r = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=2)
        models = [m["name"] for m in r.json().get("models", [])]
        if models:
            return "ollama", os.environ.get("SKYBOT_MODEL", models[0])
    except Exception:
        pass
    return "extractive", "keyword-extractive (no LLM key configured)"


# --------------------------------------------------------------- prompt build

def display_source(chunk: dict) -> str:
    """User-facing source name: file name only, never the folder path.
    Expert KB entries display as 'Knowledge Base'."""
    source = chunk.get("source", "")
    if source.startswith("Knowledge Base"):
        return "Knowledge Base"
    return source.replace("/", "\\").split("\\")[-1]


def build_user_prompt(question: str, context_blocks: list[dict], schema_block: str,
                      nav_block: str = "") -> str:
    parts: list[str] = []
    if nav_block:
        parts.append(nav_block)
    if context_blocks:
        parts.append("CONTEXT — numbered passages from SkyTech's internal documentation "
                     "and the expert knowledge base:")
        for i, c in enumerate(context_blocks, 1):
            parts.append(f"[{i}] ({display_source(c)} — {c['unit']})\n{c['text']}")
    else:
        parts.append("CONTEXT: no relevant passages were found in the internal documentation "
                     "for this question. Use the fallback rule.")
    if schema_block:
        parts.append(schema_block)
    parts.append(f"QUESTION: {question}")
    return "\n\n".join(parts)


# --------------------------------------------------------------- anthropic

def _stream_anthropic(model: str, history: list[dict], prompt: str) -> Generator[str, None, None]:
    import anthropic

    from app import config

    client = anthropic.Anthropic(api_key=config.get_key()[0])
    messages = history + [{"role": "user", "content": prompt}]
    with client.messages.stream(
        model=model,
        max_tokens=8000,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=messages,
    ) as stream:
        for text in stream.text_stream:
            yield text


# ------------------------------------------- openai-compatible (groq/gemini/ollama)

_OPENAI_ENDPOINTS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "GEMINI_API_KEY"),
    "ollama": (f"{OLLAMA_URL}/v1/chat/completions", None),
}


def _stream_openai_compat(provider: str, model: str, history: list[dict],
                          prompt: str) -> Generator[str, None, None]:
    from app import config

    url, _key_env = _OPENAI_ENDPOINTS[provider]
    api_key = config.get_key()[0]
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {
        "model": model,
        "stream": True,
        "messages": ([{"role": "system", "content": SYSTEM_PROMPT}] + history
                     + [{"role": "user", "content": prompt}]),
    }
    with httpx.stream("POST", url, headers=headers, json=body, timeout=120) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            data = line[6:]
            if data.strip() == "[DONE]":
                break
            try:
                delta = json.loads(data)["choices"][0]["delta"]
                if content := delta.get("content"):
                    yield content
            except (json.JSONDecodeError, KeyError, IndexError):
                continue


# --------------------------------------------------------------- extractive

def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?:])\s+|\n+", text) if len(s.strip()) > 30]


def extractive_answer(question: str, context_blocks: list[dict],
                      schema_block: str,
                      nav_matches: Optional[list[dict]] = None,
                      reason: str = "no_key") -> Generator[str, None, None]:
    """No-LLM mode: direct answers from curated references, then best passages.

    `reason` is "no_key" (nothing configured) or "error" (the provider failed
    for this question — the caller has already explained why)."""
    q_terms = {t for t in re.findall(r"[a-z0-9@_]+", question.lower()) if len(t) > 2}
    # Navigation questions get the exact menu path as the primary answer.
    if nav_matches:
        yield "**📍 Navigation path:**\n\n"
        for m in nav_matches:
            yield f"- **{m['name']}**: `{m['path']}`\n"
            if m.get("note"):
                yield f"  - {m['note']}\n"
        yield "\n"
    if reason == "no_key":
        yield ("> **Quote-only mode — no AI key configured.** SkyBot is finding and quoting "
               "the most relevant documentation instead of writing an answer. Click **⚙️** "
               "in the top bar to add a free key and get full composed answers.\n\n")
    if not context_blocks:
        yield ("No relevant passages were found in the internal documentation for this "
               "question. Try rephrasing with SAP B1 terminology (module, document, or "
               "table name).\n")
        if schema_block:
            yield "\nStandard schema reference that may help:\n\n```\n" + schema_block + "\n```\n"
        return
    yield "**Most relevant passages found:**\n\n"
    for i, c in enumerate(context_blocks[:4], 1):
        sentences = _split_sentences(c["text"])
        scored = sorted(sentences,
                        key=lambda s: -len(q_terms & set(re.findall(r"[a-z0-9@_]+", s.lower()))))
        best = " ".join(scored[:3]) if scored else c["text"][:400]
        yield f"**[{i}] {display_source(c)}** ({c['unit']}):\n> {best}\n\n"
    if schema_block:
        shown = schema_block if len(schema_block) <= 2200 else schema_block[:2200] + "\n…(truncated)"
        yield "**Standard schema reference for this topic:**\n\n```\n" + shown + "\n```\n"


# --------------------------------------------------------------- entry point

def answer_stream(question: str, context_blocks: list[dict], schema_block: str,
                  history: Optional[list[dict]] = None,
                  nav_block: str = "",
                  nav_matches: Optional[list[dict]] = None) -> Generator[str, None, None]:
    provider, model = detect_provider()
    history = history or []
    prompt = build_user_prompt(question, context_blocks, schema_block, nav_block)
    try:
        if provider == "anthropic":
            yield from _stream_anthropic(model, history, prompt)
        elif provider in _OPENAI_ENDPOINTS:
            yield from _stream_openai_compat(provider, model, history, prompt)
        else:
            yield from extractive_answer(question, context_blocks, schema_block, nav_matches)
    except Exception as exc:
        detail = str(exc)
        if "429" in detail or "quota" in detail.lower():
            note = ("⏳ **Rate limit reached.** The free tier allows a limited number of "
                    "questions per minute — wait a moment and ask again. Meanwhile, here is "
                    "what the documentation says:")
        elif "401" in detail or "403" in detail or "API_KEY" in detail.upper():
            note = ("🔑 **The AI key was rejected.** Open **⚙️** to check or replace it. "
                    "Meanwhile, here is what the documentation says:")
        else:
            note = (f"⚠️ **The AI service is unavailable right now** ({exc.__class__.__name__}). "
                    f"Here is what the documentation says:")
        yield f"\n\n> {note}\n\n"
        yield from extractive_answer(question, context_blocks, schema_block,
                                     nav_matches, reason="error")
