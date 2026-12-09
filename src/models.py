"""Domain data models for P08 Technical Interview Practice Coach.

Owner: Sridhar S (2025AA05040)
Module role: Shared Pydantic schemas for L1-L3 conversation state, L4 tool
validation payloads, and L5 persistent memory records.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


class InterviewPhase(str, Enum):
    """Finite conversation states managed by the L1-L3 orchestrator."""

    AWAITING_TRACK = "awaiting_track"
    IN_PROGRESS = "in_progress"
    AWAITING_FOLLOWUP = "awaiting_followup"
    COMPLETED = "completed"


class IntentType(str, Enum):
    """Classified user intent for each incoming turn."""

    SELECT_TRACK = "select_track"
    ANSWER = "answer"
    HINT_REQUEST = "hint_request"
    RECALL_HISTORY = "recall_history"
    END_SESSION = "end_session"
    INVALID_EMPTY = "invalid_empty"
    OUT_OF_SCOPE = "out_of_scope"


class RubricCriterionScore(BaseModel):
    """Score and justification for one rubric criterion."""

    criterion: str
    weight: float = Field(ge=0.0, le=1.0)
    score: float = Field(ge=0.0, le=10.0)
    weighted_points: float = Field(ge=0.0, le=10.0)
    rationale: str


class ScoreAnswerInput(BaseModel):
    """Validated input schema for the L4 `score_interview_answer` tool."""

    session_id: str = Field(min_length=3, max_length=64)
    question_id: str = Field(min_length=2, max_length=32)
    candidate_answer: str = Field(min_length=1, max_length=6000)
    rubric_version: str = Field(default="v1", pattern=r"^v1$")


class ScoreAnswerOutput(BaseModel):
    """Structured output returned by the L4 `score_interview_answer` tool."""

    tool_name: str = "score_interview_answer"
    question_id: str
    topic: str
    overall_score: float = Field(ge=0.0, le=10.0)
    performance_band: str
    criteria: List[RubricCriterionScore]
    matched_concepts: List[str]
    missing_concepts: List[str]
    strengths: List[str]
    improvements: List[str]
    injection_detected: bool = False


class SessionSummaryOutput(BaseModel):
    """Structured output returned by the L4 `get_session_summary` tool."""

    tool_name: str = "get_session_summary"
    session_id: str
    candidate_name: str
    track: Optional[str]
    questions_answered: int
    average_score: float
    criterion_averages: Dict[str, float]
    strongest_area: Optional[str]
    weakest_area: Optional[str]
    topics_covered: List[str]


class TurnRecord(BaseModel):
    """One persisted turn in the L5 SQLite conversation log."""

    turn_number: int
    role: str  # "user" or "coach"
    intent: Optional[str] = None
    content: str
    question_id: Optional[str] = None
    tool_call: Optional[Dict[str, Any]] = None
    created_at: str = Field(default_factory=utc_now_iso)


class AnswerHistoryRecord(BaseModel):
    """One evaluated answer retained in L5 memory for multi-turn recall."""

    answer_id: Optional[int] = None
    session_id: str
    turn_number: int
    question_id: str
    topic: str
    question_prompt: str
    candidate_answer: str
    overall_score: float
    criteria_scores: Dict[str, float]
    strengths: List[str]
    improvements: List[str]
    created_at: str = Field(default_factory=utc_now_iso)


class SessionState(BaseModel):
    """Persistent interview session state stored in SQLite."""

    session_id: str
    candidate_name: str = "Candidate"
    track: Optional[str] = None
    difficulty: str = "Intermediate"
    phase: InterviewPhase = InterviewPhase.AWAITING_TRACK
    current_question_id: Optional[str] = None
    covered_question_ids: List[str] = Field(default_factory=list)
    hints_used_for_current: int = 0
    turn_count: int = 0
    rolling_strengths: List[str] = Field(default_factory=list)
    rolling_gaps: List[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class CreateSessionRequest(BaseModel):
    """API payload to initialize a new mock interview session."""

    candidate_name: str = Field(default="Candidate", min_length=1, max_length=80)
    track: Optional[str] = None
    difficulty: str = Field(default="Intermediate", max_length=32)


class ChatRequest(BaseModel):
    """API payload for a single user conversational turn."""

    session_id: str = Field(min_length=3, max_length=64)
    message: str = Field(max_length=6000)


class ChatResponse(BaseModel):
    """Validated response returned by the interview coach."""

    session_id: str
    turn_number: int
    phase: InterviewPhase
    intent: IntentType
    reply: str
    active_question_id: Optional[str] = None
    active_topic: Optional[str] = None
    tool_used: Optional[str] = None
    rubric_result: Optional[ScoreAnswerOutput] = None
    session_summary: Optional[SessionSummaryOutput] = None
    memory_snapshot: Dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = 0.0
