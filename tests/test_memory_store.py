"""Unit tests for L5 SQLite MemoryStore and Persistence Across Restarts.

Owner: Sridhar S (2025AA05040)
"""

from pathlib import Path

import pytest

from src.memory_store import MemoryStore, SessionNotFoundError
from src.models import AnswerHistoryRecord, InterviewPhase, SessionState, TurnRecord


def test_session_and_answer_history_persist_across_restart(tmp_path: Path) -> None:
    db_file = str(tmp_path / "memory.db")
    store1 = MemoryStore(db_file)
    state = SessionState(
        session_id="sess-mem01",
        candidate_name="Sridhar",
        track="Backend Python",
        phase=InterviewPhase.IN_PROGRESS,
        current_question_id="PY-01",
        covered_question_ids=["PY-01"],
        turn_count=1,
    )
    store1.create_session(state)
    store1.append_turn(
        "sess-mem01",
        TurnRecord(turn_number=1, role="user", intent="answer", content="Sample answer", question_id="PY-01"),
    )
    store1.record_answer(
        AnswerHistoryRecord(
            session_id="sess-mem01",
            turn_number=1,
            question_id="PY-01",
            topic="Concurrency & the GIL",
            question_prompt="Explain GIL...",
            candidate_answer="GIL serializes bytecode; multiprocessing bypasses it for CPU tasks.",
            overall_score=7.6,
            criteria_scores={
                "Technical Accuracy": 8.0,
                "Depth & Trade-offs": 7.5,
                "Clarity & Structure": 7.5,
                "Practical Examples & Edge Cases": 7.0,
            },
            strengths=["Technical Accuracy"],
            improvements=["Add IPC overhead example"],
        )
    )

    # Simulate process restart with a fresh MemoryStore instance reading same SQLite DB
    store2 = MemoryStore(db_file)
    reloaded = store2.get_session("sess-mem01")
    assert reloaded.candidate_name == "Sridhar"
    assert reloaded.covered_question_ids == ["PY-01"]

    history = store2.get_answer_history("sess-mem01")
    assert len(history) == 1
    assert history[0].overall_score == 7.6

    summary = store2.build_session_summary("sess-mem01")
    assert summary.questions_answered == 1
    assert summary.average_score == 7.6
    assert summary.strongest_area == "Technical Accuracy"
    assert summary.weakest_area == "Practical Examples & Edge Cases"


def test_unknown_session_raises_session_not_found(tmp_path: Path) -> None:
    store = MemoryStore(str(tmp_path / "empty.db"))
    with pytest.raises(SessionNotFoundError):
        store.get_session("sess-does-not-exist")
