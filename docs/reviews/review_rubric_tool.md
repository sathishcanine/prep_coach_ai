# Cross-Module Review: L4 Rubric Tool & Question Bank (`src/rubric_tool.py`, `data/question_bank.json`)

**Reviewer:** Sridhar S (`2025AA05040`)  
**Author:** Amit Kumar (`2023AC05224`)

## Findings
- **Allowlist & Validation:** `RubricToolDispatcher.execute()` enforces `ALLOWED_TOOLS` before handler lookup and validates `score_interview_answer` arguments via `ScoreAnswerInput` (`rubric_version` pinned to `^v1$`, max length 6000).
- **Bug Caught During Integration:** Hyphenated technical terms (`Idempotency-Key`) initially missed space-separated entries (`idempotency key`) until `_phrase_in_answer()` normalized `[-_/]+` separators. Verified via `test_hyphenated_concept_phrases_match_cleanly`.
- **Known Limitation:** Offline concept matching relies on explicit synonym groups in `question_bank.json`; documented in Section 7.
- **Status:** Approved for Phase I integration.
