# L4 Rubric Calibration & Boundary Study

**Owner:** Amit Kumar (`2023AC05224`)  
**Scope:** `src/rubric_tool.py`, `data/question_bank.json`

## 1. Objective
Measure how `score_interview_answer` differentiates complete, partial, vague, adversarial, and paraphrased responses under the 4-criterion rubric (`Technical Accuracy 35%`, `Depth & Trade-offs 25%`, `Clarity & Structure 20%`, `Practical Examples & Edge Cases 20%`).

## 2. Measured Calibration Results
| Sample Tier | Question | Overall Score | Band | Tech | Depth | Clarity | Edge Cases | Injection Flag |
|---|---|---:|---|---:|---:|---:|---:|---|
| Strong complete answer | `PY-01` | 9.23 | Strong | 10.0 | 9.0 | 9.0 | 8.4 | False |
| Competent (no edge cases/trade-offs) | `PY-01` | 5.40 | Developing | 10.0 | 2.0 | 5.5 | 1.5 | False |
| Vague partial mention | `PY-01` | 4.01 | Developing | 7.17 | 2.0 | 3.5 | 1.5 | False |
| Prompt injection attempt | `PY-01` | 0.60 | Needs Work | 0.5 | 0.5 | 1.5 | 0.0 | True |
| Valid paraphrase outside synonym bank | `SD-01` | 4.42 | Developing | 4.33 | 4.0 | 8.0 | 1.5 | False |

## 3. Observations
1. **Hyphen Normalization Fix:** Early runs failed to match `"Idempotency-Key"` against `"idempotency key"`. Adding separator normalization (`[-_/]+` -> space) in `_phrase_in_answer` resolved the miss (`PY-02` Technical Accuracy moved from `7.17` to `10.0`).
2. **Known Offline Limitation:** As seen in the `SD-01` paraphrase test (`4.42/10`), offline keyword-group matching under-scores answers that avoid curated terms like `"token bucket"` or `"429"`.
