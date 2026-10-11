# Test Automation Agent (POC)

A web application that ingests requirement documents, explores your application, generates Playwright test cases, runs them, triages failures, and produces a coverage report — with a human in the loop at the clarification and review stages.

---

## Prerequisites

- macOS (M-series or Intel) / Linux
- Python 3.12+
- Node.js 18+ and npm
- [Homebrew](https://brew.sh) (macOS) — for installing the above if missing

```bash
brew install python@3.12 node
```

- An NVIDIA API key for the hosted LLM endpoint (see [NVIDIA NGC](https://integrate.api.nvidia.com))

---

## Quick Start

### 1. Clone and enter the project

```bash
git clone <repo-url>
cd ta-agent
```

### 2. Create Python virtual environment and install dependencies

```bash
python3.12 -m venv ../venv
source ../venv/bin/activate
pip install -r backend/requirements.txt
playwright install chromium
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in the required values:

```bash
# Generate a Fernet key for encrypting stored credentials:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Paste the output as APP_SECRET_KEY in .env
# Also set SESSION_SECRET to any random string
# Set NVIDIA_API_KEY to your NVIDIA API key
```

Key variables in `.env`:

| Variable | Required | Description |
|---|---|---|
| `APP_SECRET_KEY` | Yes | Fernet key (32 url-safe base64 bytes) — generate with command above |
| `SESSION_SECRET` | Yes | Any random string for signing session tokens |
| `NVIDIA_API_KEY` | Yes | Your NVIDIA API key |
| `LLM_MODEL` | No | Default: `nvidia/nemotron-3-super-120b-a12b` |
| `ALLOW_PRIVATE_TARGETS` | Dev only | Set `true` to allow `localhost` as a target URL |
| `FRONTEND_ORIGIN` | No | Default: `http://localhost:5173` |

---

## Running the Application

You need **three terminal windows**:

### Terminal 1 — API server

```bash
cd ta-agent/backend
source ../../venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Expected output:
```
INFO: Application starting. Initialising database.
INFO: Database tables created / verified.
INFO: Application ready.
INFO: Uvicorn running on http://0.0.0.0:8000
```

### Terminal 2 — Background worker

```bash
cd ta-agent/backend
source ../../venv/bin/activate
python -m app.worker
```

Expected output:
```
INFO: Worker starting. Initialising database.
INFO: Worker ready. Polling every 2.0s.
```

### Terminal 3 — Frontend dev server

```bash
cd ta-agent/frontend
npm install
npm run dev
```

Expected output:
```
VITE v6.0.3  ready in ~130 ms
➜  Local:   http://localhost:5173/
```

Open **http://localhost:5173** in your browser.

---

## Demo Application (for evaluation)

A small FastAPI app with deliberate bugs for testing the agent's detection ability.

```bash
cd ta-agent/demo_app
# Install FastAPI if not already available
pip install fastapi uvicorn jinja2
uvicorn app:app --port 9000
```

Open **http://localhost:9000** in your browser.

**Bug flags** (set as env vars to activate different defects):

| Variable | Behaviour change |
|---|---|
| `BUG=wrong_total` | Cart total calculation is wrong |
| `BUG=no_error_banner` | Error messages are suppressed |
| `BUG=submit_disabled` | Checkout submit button stays disabled |
| `BUG=login_accepts_any_password` | Login accepts any password |

Example:
```bash
BUG=wrong_total uvicorn app:app --port 9000
```

Use the SRS document at `demo_app/SRS_sample.md` when creating a project to test against this app.

---

## Running Tests

```bash
cd ta-agent/backend
source ../../venv/bin/activate
python -m pytest tests/ -v
```

Current coverage: **78 tests passing** across:
- `tests/test_security.py` — password hashing, session tokens
- `tests/test_crypto.py` — Fernet encrypt/decrypt
- `tests/test_url_safety.py` — URL validation, private address blocking
- `tests/test_triage_rules.py` — failure classification rules
- `tests/test_parsers.py` — PDF/DOCX/MD/TXT parsing
- `tests/test_chunker.py` — text chunking with overlap
- `tests/api/test_auth.py` — register, login, logout, /me endpoints
- `tests/api/test_projects.py` — project creation, listing, ownership scoping

### Frontend type-check and build

```bash
cd ta-agent/frontend
npm run type-check   # TypeScript strict-mode check
npm run build        # Production build
```

---

## Project Structure

```
ta-agent/
├── .env.example          Environment variable template
├── README.md             This file
├── docs/
│   ├── verification-log.md   V1–V9 verification results
│   ├── api-contract.md       API endpoint reference
│   ├── spike-report.md       Feasibility spike results
│   └── OPEN_QUESTIONS.md     Ambiguities and open items
├── data/                 Git-ignored: app.db, checkpoints.db, chroma/, uploads/
├── demo_app/             Evaluation target with BUG flags
│   ├── app.py
│   └── SRS_sample.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py           FastAPI app entry point
│   │   ├── config.py         Settings from environment
│   │   ├── worker.py         Background job processor
│   │   ├── api/              REST endpoints
│   │   ├── core/             Security, crypto, URL safety
│   │   ├── db/               SQLAlchemy models and session
│   │   ├── ingest/           Document parsers, chunker, indexer
│   │   ├── llm/              LLM client, cache, rate limiter, schemas
│   │   ├── prompts/          Prompt templates (Markdown)
│   │   ├── workflow/         LangGraph graph, state, nodes
│   │   ├── browser/          Playwright explorer, executor, emitter
│   │   ├── runner/           pytest runner, JUnit XML parser
│   │   └── triage/           Deterministic failure classification
│   ├── tests/                Unit and API integration tests
│   └── spikes/               Feasibility spike scripts
└── frontend/
    ├── src/
    │   ├── api/              API client and TypeScript types
    │   ├── pages/            React pages
    │   └── components/       Shared components (Nav, JobStatus)
    └── styles.css            Plain CSS, no UI library
```

---

## Workflow Overview

```
Register / Login
      ↓
Create Project (upload requirement docs + base URL)
      ↓
[Worker] Ingest documents → Extract requirements
      ↓
[Human] Answer clarification questions
      ↓
[Worker] Explore application (read-only, Playwright)
      ↓
[Worker] Design test cases (LLM, grounded in documents)
      ↓
[Human] Review / approve / reject test cases
      ↓
[Worker] Generate Playwright scripts
      ↓
[Worker] Verify scripts (3 runs each)
      ↓
[Worker] Execute verified scripts
      ↓
[Worker] Triage failures → Report
      ↓
[Human] Confirm bug candidates
```

---

## Known Limits

- **Expected results come from documents and are approved by a human.** The system cannot prove an assertion is correct on an unknown application — it can only check what the documents say should happen.
- **The hosted NVIDIA endpoint is for development and evaluation.** It has rate limits and a credits balance that NVIDIA does not guarantee. Check your dashboard after running spikes.
- **BLOCKED and FAILED_STABILITY outcomes are normal.** When the LLM cannot resolve a step after 3 attempts, the script is marked BLOCKED. When a script fails verification runs, it is marked FAILED_STABILITY. Both are shown in the report and are not hidden.
- **PDF text extraction quality varies.** Tables and complex layouts may lose structure. DOCX and Markdown are parsed with heading preservation. For best results, provide SRS/BRS documents as Markdown or DOCX.
- **Exploration is read-only.** The agent follows same-origin links and fills in the login form only. It will not submit other forms or click destructive actions.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ECONNREFUSED` in browser | Backend is not running — start `uvicorn` in Terminal 1 |
| `Fernet key must be 32 bytes` | `APP_SECRET_KEY` in `.env` is invalid — regenerate with the Python command above |
| Worker stops immediately | Check Terminal 2 for error — usually a missing `data/` directory or DB error |
| LLM calls fail with 401 | `NVIDIA_API_KEY` in `.env` is missing or wrong |
| `URL_NOT_ALLOWED` on localhost target | Set `ALLOW_PRIVATE_TARGETS=true` in `.env` (dev only) |
