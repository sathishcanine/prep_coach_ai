# Cross-Module Review: FastAPI Service, Web UI & CLI (`src/app.py`, `src/cli.py`, `src/static/index.html`)

**Reviewer:** Amit Kumar (`2023AC05224`)  
**Author:** Akshat Jain (`2025AA05010`)

## Findings
- **Test Isolation:** Providing `create_app(db_path=..., question_bank_path=...)` as a factory keeps pytest runs and evidence generation completely isolated from the default `data/interview_memory.db`.
- **UI State Visibility:** `src/static/index.html` renders both the L4 rubric breakdown and the L5 retained memory snapshot (`covered_question_ids`, `answer_scores`) side-by-side, which makes multi-turn state transitions easy to inspect during the demo.
- **Edge Case Check:** Confirmed `SessionNotFoundError` returns `404` and `ToolValidationError` returns `400`.
- **Status:** Approved for Phase I integration.
