# Cross-Module Review: L5 Memory Store (`src/memory_store.py`, `src/models.py`)

**Reviewer:** SathishKumar R (`2025AA05083`)  
**Author:** Sridhar S (`2025AA05040`)

## Findings
- **Schema & Referential Integrity:** `PRAGMA foreign_keys = ON` with `ON DELETE CASCADE` on `turns` and `answer_history` keeps orphan rows from accumulating if sessions are deleted.
- **Boundary Handling:** `get_session()` raises a dedicated `SessionNotFoundError` (`KeyError` subclass), allowing `src/app.py` to distinguish missing sessions (`HTTP 404`) from bad requests (`HTTP 400`).
- **Recommendation for Phase II:** Add a `LIMIT` or pagination cursor on `get_answer_history()` if single sessions expand beyond 20+ turns, and consider indexing `sessions(updated_at)`.
- **Status:** Approved for Phase I integration.
