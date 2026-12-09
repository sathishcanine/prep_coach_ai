"""L5 Persistent Memory & Answer History Store (SQLite).

Owner: Sridhar S (2025AA05040)
Module role: Implements durable conversation state, multi-turn answer history,
covered-question tracking, and structured memory retrieval across turns and
process restarts.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.models import (
    AnswerHistoryRecord,
    InterviewPhase,
    SessionState,
    SessionSummaryOutput,
    TurnRecord,
    utc_now_iso,
)


class SessionNotFoundError(KeyError):
    """Raised when a requested session_id does not exist in SQLite."""


class MemoryStore:
    """SQLite-backed L5 conversation and evaluation memory manager."""

    def __init__(self, db_path: str = "data/interview_memory.db") -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    candidate_name TEXT NOT NULL,
                    track TEXT,
                    difficulty TEXT NOT NULL,
                    phase TEXT NOT NULL,
                    current_question_id TEXT,
                    covered_question_ids TEXT NOT NULL,
                    hints_used_for_current INTEGER NOT NULL DEFAULT 0,
                    turn_count INTEGER NOT NULL DEFAULT 0,
                    rolling_strengths TEXT NOT NULL,
                    rolling_gaps TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    turn_number INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    intent TEXT,
                    content TEXT NOT NULL,
                    question_id TEXT,
                    tool_call_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS answer_history (
                    answer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    turn_number INTEGER NOT NULL,
                    question_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    question_prompt TEXT NOT NULL,
                    candidate_answer TEXT NOT NULL,
                    overall_score REAL NOT NULL,
                    criteria_scores_json TEXT NOT NULL,
                    strengths_json TEXT NOT NULL,
                    improvements_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_turns_session ON turns(session_id, turn_number);
                CREATE INDEX IF NOT EXISTS idx_answers_session ON answer_history(session_id, turn_number);
                """
            )

    def create_session(self, state: SessionState) -> SessionState:
        """Persist a newly created interview session."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, candidate_name, track, difficulty, phase,
                    current_question_id, covered_question_ids, hints_used_for_current,
                    turn_count, rolling_strengths, rolling_gaps, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    state.session_id,
                    state.candidate_name,
                    state.track,
                    state.difficulty,
                    state.phase.value,
                    state.current_question_id,
                    json.dumps(state.covered_question_ids),
                    state.hints_used_for_current,
                    state.turn_count,
                    json.dumps(state.rolling_strengths),
                    json.dumps(state.rolling_gaps),
                    state.created_at,
                    state.updated_at,
                ),
            )
        return state

    def get_session(self, session_id: str) -> SessionState:
        """Load session state or raise SessionNotFoundError."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row is None:
            raise SessionNotFoundError(f"Unknown session_id: {session_id}")
        return SessionState(
            session_id=row["session_id"],
            candidate_name=row["candidate_name"],
            track=row["track"],
            difficulty=row["difficulty"],
            phase=InterviewPhase(row["phase"]),
            current_question_id=row["current_question_id"],
            covered_question_ids=json.loads(row["covered_question_ids"]),
            hints_used_for_current=row["hints_used_for_current"],
            turn_count=row["turn_count"],
            rolling_strengths=json.loads(row["rolling_strengths"]),
            rolling_gaps=json.loads(row["rolling_gaps"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def update_session(self, state: SessionState) -> SessionState:
        """Persist updated session state with refreshed timestamp."""
        state.updated_at = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE sessions
                SET candidate_name = ?, track = ?, difficulty = ?, phase = ?,
                    current_question_id = ?, covered_question_ids = ?,
                    hints_used_for_current = ?, turn_count = ?,
                    rolling_strengths = ?, rolling_gaps = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (
                    state.candidate_name,
                    state.track,
                    state.difficulty,
                    state.phase.value,
                    state.current_question_id,
                    json.dumps(state.covered_question_ids),
                    state.hints_used_for_current,
                    state.turn_count,
                    json.dumps(state.rolling_strengths),
                    json.dumps(state.rolling_gaps),
                    state.updated_at,
                    state.session_id,
                ),
            )
            if cur.rowcount == 0:
                raise SessionNotFoundError(f"Unknown session_id: {state.session_id}")
        return state

    def list_sessions(self, limit: int = 20) -> List[SessionState]:
        """List recent sessions ordered by latest update."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT session_id FROM sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self.get_session(r["session_id"]) for r in rows]

    def append_turn(self, session_id: str, turn: TurnRecord) -> None:
        """Record one conversation turn (user or coach)."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO turns (
                    session_id, turn_number, role, intent, content,
                    question_id, tool_call_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    turn.turn_number,
                    turn.role,
                    turn.intent,
                    turn.content,
                    turn.question_id,
                    json.dumps(turn.tool_call) if turn.tool_call is not None else None,
                    turn.created_at,
                ),
            )

    def get_turns(self, session_id: str, limit: Optional[int] = None) -> List[TurnRecord]:
        """Return ordered turn history for a session."""
        self.get_session(session_id)
        query = "SELECT * FROM turns WHERE session_id = ? ORDER BY id ASC"
        params: tuple[Any, ...] = (session_id,)
        if limit is not None:
            query = (
                "SELECT * FROM ("
                "SELECT * FROM turns WHERE session_id = ? ORDER BY id DESC LIMIT ?"
                ") sub ORDER BY id ASC"
            )
            params = (session_id, limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            TurnRecord(
                turn_number=r["turn_number"],
                role=r["role"],
                intent=r["intent"],
                content=r["content"],
                question_id=r["question_id"],
                tool_call=json.loads(r["tool_call_json"]) if r["tool_call_json"] else None,
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def record_answer(self, record: AnswerHistoryRecord) -> AnswerHistoryRecord:
        """Store an evaluated candidate answer in L5 answer history."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO answer_history (
                    session_id, turn_number, question_id, topic, question_prompt,
                    candidate_answer, overall_score, criteria_scores_json,
                    strengths_json, improvements_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.session_id,
                    record.turn_number,
                    record.question_id,
                    record.topic,
                    record.question_prompt,
                    record.candidate_answer,
                    record.overall_score,
                    json.dumps(record.criteria_scores),
                    json.dumps(record.strengths),
                    json.dumps(record.improvements),
                    record.created_at,
                ),
            )
            record.answer_id = cur.lastrowid
        return record

    def get_answer_history(self, session_id: str) -> List[AnswerHistoryRecord]:
        """Retrieve all evaluated answers for a session in chronological order."""
        self.get_session(session_id)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM answer_history WHERE session_id = ? ORDER BY answer_id ASC",
                (session_id,),
            ).fetchall()
        return [
            AnswerHistoryRecord(
                answer_id=r["answer_id"],
                session_id=r["session_id"],
                turn_number=r["turn_number"],
                question_id=r["question_id"],
                topic=r["topic"],
                question_prompt=r["question_prompt"],
                candidate_answer=r["candidate_answer"],
                overall_score=r["overall_score"],
                criteria_scores=json.loads(r["criteria_scores_json"]),
                strengths=json.loads(r["strengths_json"]),
                improvements=json.loads(r["improvements_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def build_session_summary(self, session_id: str) -> SessionSummaryOutput:
        """Aggregate L5 answer history into a structured performance summary."""
        state = self.get_session(session_id)
        answers = self.get_answer_history(session_id)
        if not answers:
            return SessionSummaryOutput(
                session_id=session_id,
                candidate_name=state.candidate_name,
                track=state.track,
                questions_answered=0,
                average_score=0.0,
                criterion_averages={},
                strongest_area=None,
                weakest_area=None,
                topics_covered=[],
            )

        avg_score = round(sum(a.overall_score for a in answers) / len(answers), 2)
        criterion_totals: Dict[str, List[float]] = {}
        for ans in answers:
            for k, v in ans.criteria_scores.items():
                criterion_totals.setdefault(k, []).append(v)

        criterion_avgs = {
            k: round(sum(vals) / len(vals), 2)
            for k, vals in criterion_totals.items()
        }
        strongest = max(criterion_avgs, key=criterion_avgs.get) if criterion_avgs else None
        weakest = min(criterion_avgs, key=criterion_avgs.get) if criterion_avgs else None
        topics = [a.topic for a in answers]

        return SessionSummaryOutput(
            session_id=session_id,
            candidate_name=state.candidate_name,
            track=state.track,
            questions_answered=len(answers),
            average_score=avg_score,
            criterion_averages=criterion_avgs,
            strongest_area=strongest,
            weakest_area=weakest,
            topics_covered=topics,
        )

    def build_memory_snapshot(self, session_id: str) -> Dict[str, Any]:
        """Return a concise memory view for prompt injection and UI inspection."""
        state = self.get_session(session_id)
        answers = self.get_answer_history(session_id)
        recent_turns = self.get_turns(session_id, limit=6)
        return {
            "session_id": state.session_id,
            "track": state.track,
            "phase": state.phase.value,
            "turn_count": state.turn_count,
            "covered_question_ids": state.covered_question_ids,
            "answers_recorded": len(answers),
            "answer_scores": [
                {"question_id": a.question_id, "topic": a.topic, "score": a.overall_score}
                for a in answers
            ],
            "rolling_strengths": state.rolling_strengths[-3:],
            "rolling_gaps": state.rolling_gaps[-3:],
            "recent_turn_count": len(recent_turns),
        }
