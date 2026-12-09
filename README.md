# P08 — Technical Interview Practice Coach

**Course:** Conversational AI (`S1-26_AIMLCZG521`) — BITS Pilani WILP  
**Phase:** Assignment 1 — Phase I (Core Implementation, L1–L5)

## 1. Project Allotment Formula
- SathishKumar R (`2025AA05083`) -> `A = 5083` *(Group Coordinator)*
- Sridhar S (`2025AA05040`) -> `B = 5040`
- Akshat Jain (`2025AA05010`) -> `C = 5010`
- Amit Kumar (`2023AC05224`) -> `D = 5224`
- `P = ((5083 + 5040 + 5010 + 5224) mod 50) + 1 = (20357 mod 50) + 1 = 7 + 1 = 8` -> **P08: Technical Interview Practice Coach**

## 2. Purpose & Scope
A stateful multi-turn mock technical interview coach supporting four tracks (`Backend Python`, `System Design`, `Machine Learning`, `SQL & Data Engineering`). The system asks sequenced questions, retains turn-by-turn answer history in SQLite, invokes a schema-validated rubric-scoring tool (`score_interview_answer`), supports zero-penalty hints and cross-turn progress recall, and resists prompt-injection or malformed inputs.

- **L1–L3 Core:** Dialogue state machine (`src/orchestrator.py`), input/output guardrails, controlled renderer (`src/llm_client.py`), FastAPI + Web UI + CLI (`src/app.py`, `src/cli.py`).
- **L4 Selected Capability (Tools / Function Calling):** Allowlisted `RubricToolDispatcher` (`src/rubric_tool.py`) with Pydantic schema validation and 4-criterion weighted scoring (`Technical Accuracy 35%`, `Depth & Trade-offs 25%`, `Clarity & Structure 20%`, `Practical Examples & Edge Cases 20%`).
- **L5 Selected Capability (Memory & State Persistence):** `MemoryStore` (`src/memory_store.py`) persisting `sessions`, `turns`, and `answer_history` in SQLite (`data/interview_memory.db`) across turns and restarts.
- **Planned Phase II Enhancement (Not Implemented in Phase I):** Adaptive question difficulty calibration and longitudinal analytics across sessions.

## 3. Architecture
Diagrams are located in `docs/diagrams/architecture_overall.png` and `docs/diagrams/component_state_flow.png`.

```
User (Web UI / CLI / REST)
  └─> InterviewOrchestrator (L1–L3 guards, intent router, phase state)
        ├─> MemoryStore (L5 SQLite: read session/history, write turns & evaluations)
        ├─> RubricToolDispatcher (L4 allowlisted tools: score_interview_answer, get_session_summary)
        └─> CoachingResponseRenderer (local deterministic default or optional LLM polish)
```

## 4. Prerequisites & Installation
- Python 3.9+
- Dependencies listed in `requirements.txt`

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Default `LLM_MODE=local` runs offline with zero external API keys or local model daemons required. To use Ollama or an OpenAI-compatible API for phrasing polish, update `.env` (`LLM_MODE=ollama` or `LLM_MODE=openai_compatible`); numeric rubric scores always come deterministically from the L4 tool.

## 5. Run Commands

### Web UI & REST API (FastAPI)
```bash
uvicorn src.app:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in a browser (interactive API docs at `/docs`).

### Interactive CLI
```bash
python3 -m src.cli --name "Candidate" --track "Backend Python"
```

### Run Automated Tests & Regenerate Evidence
```bash
python3 -m pytest -v
python3 tests/generate_evidence.py
```

## 6. Expected Input & Output
- **Track Selection:** `"Backend Python"`, `"System Design"`, `"Machine Learning"`, or `"SQL & Data Engineering"`.
- **Technical Answer:** Evaluated via `score_interview_answer`; returns `overall_score` (`/10`), `performance_band`, criterion breakdown, strengths, improvements, cross-turn score delta, and the next uncovered question.
- **Special Commands:** `"hint"` (gives scaffolded hint with no score penalty), `"how did I do?"` / `"compare my answers"` (recalls L5 answer history), `"end interview"` (generates `get_session_summary`).
- **Guarded Inputs:** Empty/gibberish inputs, unsupported tracks/out-of-scope tasks, unknown `session_id` (`HTTP 404`), malformed tool payloads (`ToolValidationError`), and prompt-override attempts are safely handled without corrupting state.

## 7. Known Limitations (Phase I)
1. In `LLM_MODE=local`, concept coverage uses curated synonym groups in `data/question_bank.json`; valid paraphrases outside those synonyms can under-score `Technical Accuracy` (observed in `LIM-1`: `4.42/10` on `SD-01`).
2. Static 16-question synthetic bank (`4` questions per track); adaptive difficulty progression is deferred to Phase II.
3. Single-user SQLite file without authentication or concurrent multi-worker locking.

## 8. Team Ownership
| Member | BITS ID | Owned Modules & Tests |
|---|---|---|
| SathishKumar R | `2025AA05083` | `src/orchestrator.py`, `src/llm_client.py`, `tests/test_orchestrator.py` |
| Sridhar S | `2025AA05040` | `src/memory_store.py`, `src/models.py`, `tests/test_memory_store.py` |
| Akshat Jain | `2025AA05010` | `src/app.py`, `src/cli.py`, `src/static/index.html`, `tests/test_api_and_e2e.py` |
| Amit Kumar | `2023AC05224` | `src/rubric_tool.py`, `data/question_bank.json`, `tests/test_rubric_tool.py` |
