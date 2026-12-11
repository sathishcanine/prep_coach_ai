# Individual Technical Ownership & Contribution Matrix (P08)

**Project:** P08 — Technical Interview Practice Coach  
**Repository Tag:** `assignment-1`  
**Demonstration Video:** https://wilpbitspilaniacin0-my.sharepoint.com/:v:/g/personal/2025aa05083_wilp_bits-pilani_ac_in/IQCRQkow843IQ6oXmlzcS_rxAVlld6GMZe_CyCYRJuMzZ-4?e=MpGeGa

## 1. Contribution Matrix

| Member | Registration No. | Technical Contribution | Owned Source Files & Tests | Experimental & Cross-Module Artifacts | Repository Evidence (Commit ID) | Video Timestamp |
|---|---|---|---|---|---|---|
| SathishKumar R | `2025AA05083` | L1–L3 dialogue orchestrator, intent router, guardrails & controlled renderer | `src/orchestrator.py`, `src/llm_client.py`, `tests/test_orchestrator.py` | `docs/experiments/orchestrator_latency_and_prompt_notes.md`; Review: `docs/reviews/review_memory_store.md` | `81ac92b` | `[00:00–06:21]` |
| Sridhar S | `2025AA05040` | L5 SQLite memory store, answer history persistence & Pydantic models | `src/memory_store.py`, `src/models.py`, `tests/test_memory_store.py` | `docs/experiments/memory_retention_check.md`; Review: `docs/reviews/review_rubric_tool.md` | `cd5ab3f` | `[06:22–11:16]` |
| Akshat Jain | `2025AA05010` | FastAPI REST service, Web UI, CLI runner & end-to-end/negative test suite | `src/app.py`, `src/cli.py`, `src/static/index.html`, `tests/test_api_and_e2e.py`, `tests/generate_evidence.py` | `docs/experiments/e2e_negative_edge_testing.md`; Review: `docs/reviews/review_orchestrator.md` | `e2e5e73` `7db7215` `ce7f0e2` | `[11:17–17:00]` |
| Amit Kumar | `2023AC05224` | L4 allowlisted rubric-scoring tool, injection guard & 16-item question bank | `src/rubric_tool.py`, `data/question_bank.json`, `tests/test_rubric_tool.py` | `docs/experiments/rubric_calibration_study.md`; Review: `docs/reviews/review_api_and_ui.md` | `4181859` | `[17:01–22:51]` |

## 2. Technical Challenges Resolved per Member
- **SathishKumar R (`2025AA05083`):** Loose keyword checks on `"compare"` and `"hint"` risked misrouting technical answers into history recall or hint mode; replaced them with word-boundary regexes and length bounds, verified by `test_technical_answer_with_compare_or_hint_word_not_misrouted`.
- **Sridhar S (`2025AA05040`):** Needed session state, raw turn audit logs, and structured rubric history to stay transactionally consistent across restarts; implemented relational SQLite tables with foreign-key cascading and verified reload behavior in `test_session_and_answer_history_persist_across_restart`.
- **Akshat Jain (`2025AA05010`):** Needed deterministic test isolation so pytest and evidence generation never pollute the runtime `data/interview_memory.db`; built `create_app(db_path, question_bank_path)` factory supporting temporary SQLite instances and HTTP `404`/`400` error mapping.
- **Amit Kumar (`2023AC05224`):** Hyphenated technical terms (`Idempotency-Key`) missed space-separated concept entries (`idempotency key`) during initial transcript testing; implemented separator normalization (`[-_/]+`) in `_phrase_in_answer()` and added `test_hyphenated_concept_phrases_match_cleanly`.

## 3. Individual AI-Use Declarations
Each group member used generative AI tools only as a coding/review aid and independently ran, tested, and verified their owned modules:
- **SathishKumar R (`2025AA05083`):** Used AI assistance to refine regex intent patterns and FastAPI/orchestrator edge-case tests; verified all 6 orchestrator tests locally and adjusted boundary rules after checking real logs.
- **Sridhar S (`2025AA05040`):** Used AI assistance for SQLite DDL syntax review and Pydantic v2 schema migration checks; independently wrote and ran restart persistence and 404 error tests.
- **Akshat Jain (`2025AA05010`):** Used AI assistance for HTML/CSS layout of `src/static/index.html`; integrated REST endpoints, built `tests/generate_evidence.py`, and executed the full pytest and negative test suite.
- **Amit Kumar (`2023AC05224`):** Used AI assistance to brainstorm synthetic interview questions and edge-case keywords; calibrated rubric weights, discovered/fixed the hyphen normalization bug, and ran the 5-tier calibration benchmark.
