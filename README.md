# ☁️ SkyBot — SAP Business One HANA Assistant

A local RAG (Retrieval-Augmented Generation) prototype that answers SAP B1,
HANA SQL, Crystal Reports, and Power BI questions from SkyTech's internal
documentation — with a "never empty-handed" fallback to standard SAP B1
knowledge, clearly labeled.

> **Status: working prototype.** Runs entirely on your own machine — no server,
> no company infrastructure. Windows only.

---

# 🚀 Setup

### 1. Install the prerequisites (once)

[Python 3.11+](https://www.python.org/downloads/) — **tick “Add Python to PATH”**
during installation — and [Git for Windows](https://git-scm.com/download/win).
Reopen PowerShell afterwards, then check both are ready:

```powershell
python --version
git --version
```

### 2. Clone the repository

```powershell
git clone https://github.com/YOUR-NAME/YOUR-REPO.git SkyBot
cd SkyBot
```

### 3. Install

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

**Allow about 5 minutes** and roughly 1 GB of free disk space. The step creates
the virtual environment, installs the dependencies, downloads the two search
models (~210 MB, once), and puts a **SkyBot** icon on your Desktop.

The documentation and the full SAP table schema are already in the repository —
neither is downloaded. Only the two search models come from the internet, and
if your network blocks them SkyBot still installs and runs, using keyword
search instead of meaning-based search.

### 4. Start it

**Double-click the SkyBot icon on your Desktop.**

### 5. Add your free AI key (first launch only)

A welcome box appears. Then:

1. Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with a Google account
2. Click **Create API key** and copy it
3. Paste it into the box and click **Verify & Save**

The key is saved on your machine and never asked for again. Each person uses
their own key, so nobody shares a rate limit.

> Without a key SkyBot still works in **quote-only mode** — it finds and quotes
> the right documentation, it just doesn’t compose the answer.

### Handy commands

```powershell
git pull                                                  # get the latest version
powershell -ExecutionPolicy Bypass -File .\SkyBotStop.ps1 # stop the background server
powershell -ExecutionPolicy Bypass -File .\run.ps1        # run in a terminal, with live logs
```

To index your own documents instead of the bundled ones, delete `data/index/`
and run `.\setup.ps1 -DocsDir "D:\YourDocs"`.

### If something goes wrong

| Symptom | Fix |
|---|---|
| `python : The term ... is not recognized` | Python is not on PATH. Reinstall it and tick **Add Python to PATH**, then reopen PowerShell. |
| `running scripts is disabled on this system` | Use the full command above, including `-ExecutionPolicy Bypass`. |
| Setup says *"semantic search: UNAVAILABLE"* | The model host is unreachable (often a corporate network). SkyBot works with keyword search; re-run `setup.ps1` on a different network to enable the rest. |
| Desktop icon does nothing | Check `launcher.log` in the SkyBot folder, then run `.\run.ps1` to see live errors. |
| Answers say *"quote-only mode"* | No AI key configured — click **⚙️** and add one. |

---

## Daily use

**Double-click the SkyBot icon on the Desktop.** It silently starts the server
if it isn't already running (cleaning up any crashed instance first) and opens
SkyBot in its own app window — no browser tabs or address bar.

| File | Purpose |
|---|---|
| `setup.ps1` | One-time install (venv, dependencies, index, shortcut) |
| `SkyBot.vbs` / `SkyBot.ps1` | The launcher behind the Desktop shortcut |
| `SkyBotStop.ps1` | Stops the background server |
| `run.ps1` | Runs the server in a terminal instead (for development) |
| `tools/make_icon.py` | Regenerates `skybot.ico` |

The app is served at **http://localhost:8977**.

## What it does

1. **Ingestion** (`app/ingest.py`) — scans the documentation folder (PDF, PPTX
   including speaker notes, DOCX), chunks the text, and builds a BM25 index in
   `data/index/`. The folder defaults to `X:\SkyTech` and is overridden with the
   `SKYBOT_DOCS_DIR` environment variable or `setup.ps1 -DocsDir`. Re-run it
   whenever documents change: `SkyBotVenv\Scripts\python.exe -m app.ingest`
2. **Chunking** (`app/chunking.py`) — splits on structure, not character count:
   headings, paragraphs and runs of numbered steps. A procedure is never cut in
   half, and every chunk keeps the heading it sits under.
3. **Retrieval** (`app/retriever.py`) — three stages:
   - **BM25** (pure Python) with SAP synonym and Arabic expansion — catches
     exact identifiers like `OINV`, `TB1200` or an error number.
   - **Semantic search** (`app/embeddings.py`, fastembed/bge-small on CPU) —
     catches meaning, so "stop my salespeople seeing each other's customers"
     finds the *Data Ownership* lesson even with no shared vocabulary.
   - **Reciprocal Rank Fusion** merges the two rankings, then
     **reranking** (`app/rerank.py`) re-scores ~24 candidates on term coverage,
     exact identifiers, heading match, phrase hits and proximity, keeping the
     best few for the model to read.

   Each stage degrades gracefully: with no embedding model installed, search
   falls back to BM25 only and still works.
4. **Schema grounding** (`app/sap_schema.py` + `app/webref.py`) — SQL-flavored
   questions get a curated quick-reference PLUS the **official schema fetched
   live** from the SAP B1 10.0 SDK Help (help.sap.com) and erpref.com (9.3 —
   adds FK relations and value meanings). Any of the ~2,800 standard tables
   mentioned in a question is fetched on demand and cached forever in
   `data/webref/`, so each table costs one download ever and works offline
   afterwards. The official B1 10.0 table index (name → description) is also
   in the search index, so "which table stores X?" gets official answers.
   *Production upgrade path:* add live `SYS.TABLE_COLUMNS` from the customer's
   HANA for UDFs/UDTs.
5. **Answering** (`app/llm.py`) — tiered "never empty-handed" prompt:
   grounded answer with `[n]` citations first; labeled general-SAP-knowledge
   fallback second; never a bare "I don't know".
6. **Expert Knowledge Base** (`app/knowledge.py`) — the "➕ Add Knowledge"
   button in the UI. Senior consultants write their experience (title, topic,
   author, content); each entry is saved as markdown in `data/knowledge/`,
   indexed **immediately** (no restart), ranked **above** the standard
   courseware (1.3× boost), listed/deletable via "📚 Knowledge", and preserved
   across re-ingestions.
6. **UI** (`static/index.html`) — streaming chat with a live sources panel
   showing which documents and schema tables informed each answer; RTL-aware
   for Arabic questions and answers.

## API key — per user, entered once

On first launch SkyBot shows a welcome box asking for an AI key, with
step-by-step instructions for getting a free Google Gemini one. The key is
**verified against the provider before it is accepted** (so a typo is caught
immediately, not on the first question), then saved to:

```
%APPDATA%\SkyBot\config.json
```

That location is deliberate: it is per-Windows-user and writable without admin
rights, so it works when the app itself is installed read-only in Program
Files, it is not shared between people on the same machine, and it **survives
app upgrades and reinstalls**. The user never re-enters the key.

The ⚙️ button in the header reopens the box to replace or remove the key.
Anthropic (`sk-ant-…`) and Groq (`gsk_…`) keys are accepted too — the provider
is detected from the key format.

Key resolution order: `config.json` → `.env` (developer convenience, not
shipped) → environment variables. With no key at all, SkyBot still runs in
extractive mode.

## LLM providers

SkyBot auto-detects the best available provider at startup (see `.env.example`):

| Priority | Provider | Needs | Notes |
|---|---|---|---|
| 1 | Anthropic Claude | `ANTHROPIC_API_KEY` | Best quality (default model: `claude-opus-4-8`) |
| 2 | Groq | `GROQ_API_KEY` | Free tier, Llama 3.3 70B |
| 3 | Gemini | `GEMINI_API_KEY` | Free tier |
| 4 | Ollama | local install | Fully offline |
| 5 | Extractive | nothing | No LLM: quotes the best passages with sources |

Copy `.env.example` → `.env`, add a key, restart. The header pill in the UI
shows which "brain" is active.

## Project layout

```
X:\SkyBot
├── SkyBotVenv\          # isolated Python venv (nothing installed globally)
├── app\
│   ├── extractors.py    # PDF/PPTX/DOCX text extraction (no heavy deps)
│   ├── ingest.py        # corpus scan + chunking + index build
│   ├── retriever.py     # BM25 index
│   ├── sap_schema.py    # curated SAP B1 schema + question routing
│   ├── llm.py           # provider chain + tiered prompt
│   └── server.py        # FastAPI + SSE streaming
├── static\index.html    # chat UI
├── data\index\          # built index (chunks.jsonl + bm25.pkl)
└── run.ps1              # one-command launcher
```

## What is NOT in this repository (deliberately)

- **`.env` / API keys** — each user enters their own key in the app; it is
  stored in their Windows profile, never in the project.
- **`data/index/bm25.pkl`** — the search cache is a pickle, and loading a
  pickle from a repository would be a code-execution risk. It is rebuilt from
  `chunks.jsonl` in under a second on first run.
- **`data/webref/`** — cached pages from help.sap.com / erpref.com, re-fetched
  on demand.

> ⚠️ **Keep this repository private.** `data/index/chunks.jsonl` *is* committed
> (so clones work out of the box) and it contains the extracted text of SAP's
> copyrighted TB1000/TB1100/TB1200 courseware and internal SkyTech material.
- **`data/knowledge/`** — knowledge-base entries are per-user runtime content.
- **`SkyBotVenv/`** — recreated by `setup.ps1`.

## Retrieval roadmap

Ordered by impact. The first three are implemented; see `tests/eval_retrieval.py`
for the measured effect of each.

| # | Item | Status |
|---|---|---|
| 1 | **Structure-aware chunking** — split on headers, sections and complete steps instead of a fixed character count, so SAP procedures are never sliced mid-step | ✅ done |
| 2 | **Hybrid search** — semantic embeddings fused with BM25, so exact identifiers (`OINV`, error codes, transaction names) still match precisely while meaning-based matches are also found | ✅ done |
| 3 | **Reranking** — retrieve ~20 candidates, re-score them jointly against the question, keep the best few | ✅ done |
| 4 | **Metadata filtering** — tag chunks by module, document type, version and date, and filter before searching, to stop cross-contamination between modules and handle SAP version differences | planned |
| 5 | **Evaluation** — a fixed set of real SAP questions with known-good sources, scored on every change so improvements are measured rather than guessed | ✅ harness in `tests/` |

Advanced, only if needed:

- **Query enhancement** (HyDE, query decomposition) — for when users phrase
  questions very differently from the documentation.
- **Agentic / Self-RAG** — the model decides when to retrieve, judges what it
  got back, and critiques its own answer.
- **Knowledge-graph layer** — for multi-hop questions; 3–5× the cost, likely
  overkill at this corpus size.

## Other limits & next steps

- **13 training videos (2.68 GB) are not indexed at all** — no text to extract.
  Next: Whisper transcription so they become searchable and citable.
- Schema reference is curated plus live web lookups, but not connected to a
  real database. Next: `hdbcli` + a read-only HANA user for customer-specific
  UDFs/UDTs and `EXPLAIN PLAN` SQL validation.
- Single-user, localhost only. Next: auth + a shared service for the expert
  knowledge base, so entries reach the whole team.
