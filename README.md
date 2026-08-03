# ☁️ SkyBot — SAP Business One HANA Assistant

A local RAG (Retrieval-Augmented Generation) prototype that answers SAP B1,
HANA SQL, Crystal Reports, and Power BI questions from SkyTech's internal
documentation — with a "never empty-handed" fallback to standard SAP B1
knowledge, clearly labeled.

> **Status: working prototype.** Runs entirely on your own machine — no server,
> no company infrastructure. Windows only.

---

# 🚀 Setup

Ten steps, start to finish. **Allow about 15 minutes** and roughly **1 GB of
free disk space** — about 0.3 GB for the project folder and ~0.5 GB for the
search models, which are stored once per user and shared by any reinstall.

> **In a hurry?** After step 4, `powershell -ExecutionPolicy Bypass -File .\setup.ps1`
> does steps 5 to 8 in one command. The steps below are what it runs.

---

### Step 1 — Install Python

Download **[Python 3.11 or newer](https://www.python.org/downloads/)** and run
the installer.

⚠️ On the first screen, **tick “Add python.exe to PATH”** before clicking
Install. Almost every setup problem traces back to this box being unticked.

### Step 2 — Install Git

Download **[Git for Windows](https://git-scm.com/download/win)** and install it
with the default options.

### Step 3 — Check both are ready

Close PowerShell, open a new window, and run:

```powershell
python --version
git --version
```

Both must print a version number. If `python` is "not recognized", redo step 1
and tick the PATH box.

### Step 4 — Download the project

First pick where it should live, then clone into it:

```powershell
mkdir C:\SkyTech
cd C:\SkyTech
git clone https://github.com/YOUR-NAME/YOUR-REPO.git SkyBot
cd SkyBot
```

You end up with everything under `C:\SkyTech\SkyBot`.

⚠️ **Do not put it in Desktop, Documents, or any OneDrive folder.** A finished
install is about 12,000 files (~0.3 GB), nearly all of them the virtual
environment. OneDrive will try to sync every one of them: it is slow, it eats
your cloud storage, and files locked mid-sync can make the install fail. Any
plain local folder is fine — `C:\SkyTech`, `C:\Tools`, `D:\Apps`.

> `git clone <url> SkyBot` **creates** the SkyBot folder for you. Don't make a
> folder called `SkyBot` first and clone inside it, or you get `SkyBot\SkyBot`.
> If you did already make the folder, `cd` into it and clone with a dot
> instead: `git clone <url> .`

Everything after this runs **inside the SkyBot folder** — don't close the
window or change directory.

### Step 5 — Create and activate the virtual environment

```powershell
python -m venv SkyBotVenv
```

This makes a private Python installation inside the project folder, so SkyBot's
packages never touch the rest of your machine. It creates a `SkyBotVenv` folder
and prints nothing when it succeeds.

Now **activate** it:

```powershell
.\SkyBotVenv\Scripts\Activate.ps1
```

Your prompt gains a `(SkyBotVenv)` prefix, which is how you know it worked.
While active, plain `python` and `pip` mean *this project's* Python, not the
one for the whole machine.

**If that is blocked** with *"running scripts is disabled on this system"*,
allow scripts for this window only, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\SkyBotVenv\Scripts\Activate.ps1
```

`-Scope Process` applies to this PowerShell window alone and disappears when
you close it, so nothing about your machine is permanently changed.

> Activation is a convenience, not a requirement. Every command below uses the
> full `SkyBotVenv\Scripts\python.exe` path, which works whether or not the
> environment is activated. If you did activate it, you can shorten those to
> just `python`.
>
> Activation lasts only for the current window. Open a new one and you either
> activate again or use the full path. To leave it, type `deactivate`.

### Step 6 — Install the dependencies

```powershell
SkyBotVenv\Scripts\python.exe -m pip install --upgrade pip
SkyBotVenv\Scripts\python.exe -m pip install -r requirements.txt
```

Installs everything listed in `requirements.txt`. Takes 2–5 minutes.

Note the path: always `SkyBotVenv\Scripts\python.exe`, never plain `python` —
that is what puts the packages in the project's own environment.

### Step 7 — Download the search models

```powershell
SkyBotVenv\Scripts\python.exe -c "from app import embeddings, rerank; print('semantic:', embeddings.status(), '| rerank:', rerank.status())"
```

Downloads the two models that let SkyBot search by meaning (~210 MB, once).
Both should print **ready**.

If either says `unavailable`, your network is blocking the download. SkyBot
still works — it falls back to keyword search — and you can re-run this line
later on another network.

### Step 8 — Put SkyBot on your Desktop

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

It re-checks steps 5–7 — finding them already done, so they finish in seconds —
and adds the **SkyBot** icon to your Desktop.

Prefer no shortcut? Skip this and start it with `.\run.ps1` instead.

### Step 9 — Start SkyBot

**Double-click the SkyBot icon on your Desktop.**

The first launch takes a few seconds while the search index loads. SkyBot opens
in its own window — no browser tabs.

### Step 10 — Add your free AI key

A welcome box appears on first launch:

1. Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with a Google account
2. Click **Create API key** and copy it
3. Paste it into the box and click **Verify & Save**

The key is checked immediately, saved on your machine, and never asked for
again. Everyone uses their own key, so nobody shares a rate limit.

> Without a key SkyBot still works in **quote-only mode** — it finds and quotes
> the right documentation, it just doesn't write the answer.

---

**That's it.** The documentation and the full SAP table schema are already
inside the repository, so there is nothing else to download or configure.

### Handy commands

```powershell
git pull                                                  # get the latest version
SkyBotVenv\Scripts\python.exe -m pip install -r requirements.txt   # after a git pull adds a dependency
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
