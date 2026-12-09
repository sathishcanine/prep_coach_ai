# Orchestrator Latency & Intent Guardrail Notes

**Owner:** SathishKumar R (`2025AA05083`)  
**Scope:** `src/orchestrator.py`, `src/llm_client.py`

## 1. Purpose
Verify end-to-end turn latency in `local` rendering mode and test intent-classification edge cases so valid technical answers are never misrouted as hint or history-recall commands.

## 2. Observed Turn Latencies (from `evidence/transcripts/uc1_to_uc5_transcript.txt`)
| Turn / Case | Intent | Tool Invoked | Measured Latency (ms) |
|---|---|---|---:|
| `UC-1_select_track` | `select_track` | None | 1.94 |
| `UC-2_answer_py01` | `answer` | `score_interview_answer` | 3.45 |
| `UC-4_hint_py02` | `hint_request` | None | 1.52 |
| `UC-2b_answer_py02` | `answer` | `score_interview_answer` | 2.59 |
| `UC-3_recall_history` | `recall_history` | `get_session_summary` | 2.35 |
| `UC-5_end_session` | `end_session` | `get_session_summary` | 1.89 |

## 3. Intent Classification Edge Case Resolved
During testing, loose substring matching on `"compare"` or `"hint"` risked misclassifying legitimate technical answers (e.g., *"Compare token bucket and sliding window..."*). Tightening `RECALL_PHRASES` and `HINT_PHRASES` to regex word/phrase patterns in `src/orchestrator.py` eliminated that false positive, verified by `test_technical_answer_with_compare_or_hint_word_not_misrouted`.
