# L5 Memory Retention & Persistence Check

**Owner:** Sridhar S (`2025AA05040`)  
**Scope:** `src/memory_store.py`, `src/models.py`

## 1. Objective
Verify that `MemoryStore` retains multi-turn conversation state, covered question IDs, and answer evaluations across both intra-session turns and full process/store re-instantiation.

## 2. Verification Summary
- **Cross-Turn Recall (`UC-3`):** After answering `PY-01` (`9.23/10`) and `PY-02` (`6.4/10`), querying `"How did I do compared to my first answer?"` triggered `build_session_summary()` and returned the exact per-turn scores, average (`7.82/10`), strongest criterion (`Technical Accuracy`), and priority gap (`Practical Examples & Edge Cases`), while keeping `PY-03` active.
- **Process Restart Persistence (`test_session_and_answer_history_persist_across_restart`):** Writing a session, turn, and `AnswerHistoryRecord` via one `MemoryStore` instance and reading via a newly instantiated `MemoryStore` against the same SQLite file preserved `covered_question_ids`, `overall_score`, and criterion averages identically.
- **Unknown Session Guard (`NEG-5`):** Querying `sess-invalid99` raises `SessionNotFoundError`, mapped by FastAPI to HTTP `404`.
