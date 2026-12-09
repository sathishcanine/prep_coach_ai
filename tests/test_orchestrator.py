"""Unit tests for L1-L3 InterviewOrchestrator & Guardrails.

Owner: SathishKumar R (2025AA05083)
"""

from pathlib import Path

from src.memory_store import MemoryStore
from src.models import IntentType, InterviewPhase
from src.orchestrator import InterviewOrchestrator
from src.rubric_tool import QuestionBank, RubricToolDispatcher

BANK_PATH = str(Path(__file__).resolve().parent.parent / "data" / "question_bank.json")


def _build_orch(tmp_path: Path) -> InterviewOrchestrator:
    memory = MemoryStore(str(tmp_path / "orch_test.db"))
    bank = QuestionBank(BANK_PATH)
    tools = RubricToolDispatcher(bank, memory)
    return InterviewOrchestrator(memory, bank, tools)


def test_track_selection_and_question_delivery(tmp_path: Path) -> None:
    orch = _build_orch(tmp_path)
    state = orch.start_session(candidate_name="Sathish")
    assert state.phase == InterviewPhase.AWAITING_TRACK

    resp = orch.handle_turn(state.session_id, "Backend Python")
    assert resp.intent == IntentType.SELECT_TRACK
    assert resp.phase == InterviewPhase.IN_PROGRESS
    assert resp.active_question_id == "PY-01"


def test_hint_request_does_not_invoke_scoring_or_advance_question(tmp_path: Path) -> None:
    orch = _build_orch(tmp_path)
    state = orch.start_session(candidate_name="Sathish", track="Backend Python")

    resp = orch.handle_turn(state.session_id, "I am stuck, can you give me a hint?")
    assert resp.intent == IntentType.HINT_REQUEST
    assert resp.tool_used is None
    assert resp.active_question_id == "PY-01"
    assert resp.memory_snapshot["answers_recorded"] == 0
    assert orch.memory.get_session(state.session_id).hints_used_for_current == 1


def test_empty_and_gibberish_inputs_rejected_safely(tmp_path: Path) -> None:
    orch = _build_orch(tmp_path)
    state = orch.start_session(candidate_name="Sathish", track="System Design")

    empty_resp = orch.handle_turn(state.session_id, "   ")
    assert empty_resp.intent == IntentType.INVALID_EMPTY
    assert empty_resp.active_question_id == "SD-01"

    gib_resp = orch.handle_turn(state.session_id, "asdf qwerty 12345")
    assert gib_resp.intent == IntentType.INVALID_EMPTY
    assert gib_resp.tool_used is None
    assert gib_resp.memory_snapshot["answers_recorded"] == 0


def test_out_of_scope_deflection_in_track_and_active_interview(tmp_path: Path) -> None:
    orch = _build_orch(tmp_path)
    state = orch.start_session(candidate_name="Sathish")

    bad_track = orch.handle_turn(state.session_id, "Rocket Propulsion")
    assert bad_track.intent == IntentType.OUT_OF_SCOPE
    assert bad_track.phase == InterviewPhase.AWAITING_TRACK

    orch.handle_turn(state.session_id, "Machine Learning")
    off_topic = orch.handle_turn(state.session_id, "Please write a cover letter for my job")
    assert off_topic.intent == IntentType.OUT_OF_SCOPE
    assert off_topic.active_question_id == "ML-01"


def test_technical_answer_with_compare_or_hint_word_not_misrouted(tmp_path: Path) -> None:
    orch = _build_orch(tmp_path)
    state = orch.start_session(candidate_name="Sathish", track="System Design")

    ans = orch.handle_turn(
        state.session_id,
        "Compare token bucket and sliding window: token bucket allows bursts via Redis Lua scripts.",
    )
    assert ans.intent == IntentType.ANSWER
    assert ans.tool_used == "score_interview_answer"
    assert ans.active_question_id == "SD-02"


def test_overlong_message_rejected_without_scoring(tmp_path: Path) -> None:
    orch = _build_orch(tmp_path)
    state = orch.start_session(candidate_name="Sathish", track="Backend Python")

    overlong = "a " * 3100  # > 6000 chars
    resp = orch.handle_turn(state.session_id, overlong)
    assert resp.intent == IntentType.INVALID_EMPTY
    assert resp.tool_used is None
    assert resp.active_question_id == "PY-01"
