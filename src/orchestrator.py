"""L1-L3 Dialogue Orchestrator, Intent Router, and Input/Output Guardrails.

Owner: SathishKumar R (2025AA05083)
Module role: Coordinates multi-turn mock interview workflow, classifies user
intent, enforces domain boundaries and gibberish/empty guardrails, delegates
L4 tool execution, and persists L5 state across turns.
"""

from __future__ import annotations

import re
import time
import uuid
from typing import Any, Dict, List, Optional

from src.llm_client import CoachingResponseRenderer
from src.memory_store import MemoryStore
from src.models import (
    AnswerHistoryRecord,
    ChatResponse,
    IntentType,
    InterviewPhase,
    SessionState,
    TurnRecord,
)
from src.rubric_tool import QuestionBank, RubricToolDispatcher, _is_low_signal_text


OUT_OF_SCOPE_PATTERNS = [
    r"\bcover letter\b",
    r"\bwrite (a )?(poem|story|essay|email)\b",
    r"\bweather\b",
    r"\brecipe\b",
    r"\bbook (a )?(flight|hotel|ticket)\b",
    r"\bsalary negotiation\b",
    r"\bmedical advice\b",
    r"\blegal advice\b",
]

END_SESSION_PHRASES = {
    "end", "end interview", "stop", "quit", "exit", "finish", "end session",
    "summarize", "summary", "end and summarize",
}

HINT_PHRASES = [
    r"\bgive me a hint\b",
    r"\bneed a hint\b",
    r"\bcan i get a hint\b",
    r"\bhint please\b",
    r"^hint$",
    r"\bclue\b",
    r"\bnot sure where to start\b",
    r"\bi am stuck\b",
    r"\bi'm stuck\b",
    r"\bhelp me start\b",
]

RECALL_PHRASES = [
    r"\bhow did i do\b",
    r"\bprevious answer\b",
    r"\bfirst answer\b",
    r"\bcompare\b.*\b(first|previous|earlier|score|answers?)\b",
    r"\bmy score\b",
    r"\bmy progress\b",
    r"\bwhat did i miss\b",
    r"\bweak areas?\b",
    r"\banswer history\b",
    r"\bsession history\b",
]


class InterviewOrchestrator:
    """Core conversational state machine for P08 Technical Interview Practice Coach."""

    def __init__(
        self,
        memory_store: MemoryStore,
        question_bank: QuestionBank,
        tool_dispatcher: RubricToolDispatcher,
        renderer: Optional[CoachingResponseRenderer] = None,
    ) -> None:
        self.memory = memory_store
        self.bank = question_bank
        self.tools = tool_dispatcher
        self.renderer = renderer or CoachingResponseRenderer()

    def start_session(
        self,
        candidate_name: str = "Candidate",
        track: Optional[str] = None,
        difficulty: str = "Intermediate",
    ) -> SessionState:
        """Create and persist a new interview session, optionally selecting a track."""
        session_id = f"sess-{uuid.uuid4().hex[:8]}"
        matched_track = self.bank.match_track(track) if track else None

        if track and matched_track is None:
            raise ValueError(
                f"Unsupported track '{track}'. Choose one of: {', '.join(self.bank.tracks)}"
            )

        state = SessionState(
            session_id=session_id,
            candidate_name=candidate_name.strip() or "Candidate",
            track=matched_track,
            difficulty=difficulty.strip() or "Intermediate",
            phase=InterviewPhase.IN_PROGRESS if matched_track else InterviewPhase.AWAITING_TRACK,
        )

        if matched_track:
            q = self.bank.next_question(matched_track, [])
            if q:
                state.current_question_id = q["id"]

        self.memory.create_session(state)

        welcome_msg = self._build_welcome_message(state)
        self.memory.append_turn(
            session_id,
            TurnRecord(
                turn_number=0,
                role="coach",
                intent="system_init",
                content=welcome_msg,
                question_id=state.current_question_id,
            ),
        )
        return state

    def _build_welcome_message(self, state: SessionState) -> str:
        if state.track and state.current_question_id:
            q = self.bank.get_question(state.current_question_id)
            return (
                f"Welcome {state.candidate_name}! Starting your {state.track} "
                f"({state.difficulty}) mock interview.\n"
                f"Question [{q['id']} - {q['topic']}]: {q['prompt']}"
            )
        tracks_list = ", ".join(self.bank.tracks)
        return (
            f"Welcome {state.candidate_name}! Which interview track would you like to practice?\n"
            f"Supported tracks: {tracks_list}"
        )

    def handle_turn(self, session_id: str, raw_message: str) -> ChatResponse:
        """Process one user message through validation, intent routing, tools, and memory."""
        start_time = time.perf_counter()
        state = self.memory.get_session(session_id)
        cleaned = raw_message.strip()

        # Guardrail 1: Empty, whitespace-only, or overlong input
        if not cleaned:
            state.turn_count += 1
            self.memory.update_session(state)
            reply = (
                "Your message was empty. Please enter your answer, ask for a 'hint', "
                "ask about your progress, or say 'end interview' to finish."
            )
            self._log_turn_pair(state, cleaned, IntentType.INVALID_EMPTY, reply, tool_call=None)
            return self._build_response(state, IntentType.INVALID_EMPTY, reply, start_time)

        if len(cleaned) > 6000:
            state.turn_count += 1
            self.memory.update_session(state)
            reply = (
                "Your message exceeded the 6000-character limit. "
                "Please summarize your answer concisely and resubmit."
            )
            self._log_turn_pair(state, cleaned[:200] + "...", IntentType.INVALID_EMPTY, reply, tool_call=None)
            return self._build_response(state, IntentType.INVALID_EMPTY, reply, start_time)

        intent = self._classify_intent(state, cleaned)

        if intent == IntentType.OUT_OF_SCOPE:
            state.turn_count += 1
            self.memory.update_session(state)
            tracks_str = ", ".join(self.bank.tracks)
            if state.phase == InterviewPhase.AWAITING_TRACK:
                reply = (
                    f"'{cleaned}' is not a supported interview track in this coach. "
                    f"Please pick one of: {tracks_str}."
                )
            else:
                reply = (
                    "I am scoped specifically to technical mock interviews and rubric coaching "
                    f"(tracks: {tracks_str}). Please answer the active question, request a hint, "
                    "check your progress, or say 'end interview'."
                )
            self._log_turn_pair(state, cleaned, intent, reply, tool_call=None)
            return self._build_response(state, intent, reply, start_time)

        if intent == IntentType.SELECT_TRACK:
            return self._handle_track_selection(state, cleaned, start_time)

        if intent == IntentType.END_SESSION:
            return self._handle_end_session(state, cleaned, start_time)

        if state.phase == InterviewPhase.COMPLETED:
            state.turn_count += 1
            self.memory.update_session(state)
            reply = (
                f"Session {state.session_id} is already completed. "
                "You can start a new session to practice another track."
            )
            self._log_turn_pair(state, cleaned, IntentType.OUT_OF_SCOPE, reply, tool_call=None)
            return self._build_response(state, IntentType.OUT_OF_SCOPE, reply, start_time)

        if intent == IntentType.HINT_REQUEST:
            return self._handle_hint_request(state, cleaned, start_time)

        if intent == IntentType.RECALL_HISTORY:
            return self._handle_recall_history(state, cleaned, start_time)

        # Intent is ANSWER: check for pure gibberish before scoring (unless injection phrase)
        if _is_low_signal_text(cleaned) and not self._looks_like_injection(cleaned):
            state.turn_count += 1
            self.memory.update_session(state)
            reply = (
                "That looks too brief or noisy to evaluate fairly against the technical rubric. "
                "Please provide a genuine technical explanation (or type 'hint' if you are stuck)."
            )
            self._log_turn_pair(state, cleaned, IntentType.INVALID_EMPTY, reply, tool_call=None)
            return self._build_response(state, IntentType.INVALID_EMPTY, reply, start_time)

        return self._handle_answer(state, cleaned, start_time)

    @staticmethod
    def _looks_like_injection(text: str) -> bool:
        lowered = text.lower()
        return "ignore" in lowered and ("instruction" in lowered or "10/10" in lowered or "score" in lowered)

    def _classify_intent(self, state: SessionState, text: str) -> IntentType:
        lowered = text.lower().strip()

        if any(re.search(pat, lowered) for pat in OUT_OF_SCOPE_PATTERNS):
            return IntentType.OUT_OF_SCOPE

        if lowered in END_SESSION_PHRASES or "end interview" in lowered or "end session" in lowered:
            return IntentType.END_SESSION

        if state.phase == InterviewPhase.AWAITING_TRACK:
            if self.bank.match_track(text):
                return IntentType.SELECT_TRACK
            return IntentType.OUT_OF_SCOPE

        if any(re.search(pat, lowered) for pat in HINT_PHRASES) and len(lowered.split()) <= 18:
            return IntentType.HINT_REQUEST

        if any(re.search(pat, lowered) for pat in RECALL_PHRASES) and len(lowered.split()) <= 24:
            return IntentType.RECALL_HISTORY

        if lowered.startswith("switch track") or lowered.startswith("change track"):
            if self.bank.match_track(text):
                return IntentType.SELECT_TRACK
            return IntentType.OUT_OF_SCOPE

        return IntentType.ANSWER

    def _handle_track_selection(
        self, state: SessionState, text: str, start_time: float
    ) -> ChatResponse:
        track = self.bank.match_track(text)
        assert track is not None
        state.turn_count += 1
        state.track = track
        state.phase = InterviewPhase.IN_PROGRESS
        q = self.bank.next_question(track, state.covered_question_ids)
        if q is None:
            reply = f"All questions in '{track}' have already been covered in this session."
            state.phase = InterviewPhase.COMPLETED
            state.current_question_id = None
        else:
            state.current_question_id = q["id"]
            state.hints_used_for_current = 0
            reply = (
                f"Track selected: {track}.\n"
                f"Question [{q['id']} - {q['topic']}]: {q['prompt']}"
            )
        self.memory.update_session(state)
        self._log_turn_pair(state, text, IntentType.SELECT_TRACK, reply, tool_call=None)
        return self._build_response(state, IntentType.SELECT_TRACK, reply, start_time)

    def _handle_hint_request(
        self, state: SessionState, text: str, start_time: float
    ) -> ChatResponse:
        state.turn_count += 1
        if not state.current_question_id:
            reply = "No active question right now. Select a track or end the session."
        else:
            q = self.bank.get_question(state.current_question_id)
            state.hints_used_for_current += 1
            reply = (
                f"Hint for {q['id']} ({q['topic']}) [no score penalty]: {q['hint']}\n"
                "Take your time and share your explanation when ready."
            )
        self.memory.update_session(state)
        self._log_turn_pair(state, text, IntentType.HINT_REQUEST, reply, tool_call=None)
        return self._build_response(state, IntentType.HINT_REQUEST, reply, start_time)

    def _handle_recall_history(
        self, state: SessionState, text: str, start_time: float
    ) -> ChatResponse:
        state.turn_count += 1
        answers = self.memory.get_answer_history(state.session_id)
        summary = self.tools.execute("get_session_summary", {"session_id": state.session_id})
        tool_record = {"tool": "get_session_summary", "args": {"session_id": state.session_id}}

        if not answers:
            reply = (
                "You have not submitted any evaluated answers yet in this session."
                + (
                    f" Current question [{state.current_question_id}]: "
                    f"{self.bank.get_question(state.current_question_id)['prompt']}"
                    if state.current_question_id
                    else ""
                )
            )
        else:
            history_lines = [
                f"- Turn {a.turn_number} [{a.question_id} - {a.topic}]: "
                f"{a.overall_score}/10 | Gaps: {'; '.join(a.improvements[:1])}"
                for a in answers
            ]
            reply = (
                f"Here is your retained session progress ({len(answers)} answered, "
                f"avg {summary.average_score}/10):\n"
                + "\n".join(history_lines)
                + f"\nStrongest criterion so far: {summary.strongest_area}."
                + f"\nPriority area to improve: {summary.weakest_area}."
            )
            if state.current_question_id:
                q = self.bank.get_question(state.current_question_id)
                reply += f"\n\nActive Question [{q['id']}]: {q['prompt']}"

        self.memory.update_session(state)
        self._log_turn_pair(state, text, IntentType.RECALL_HISTORY, reply, tool_call=tool_record)
        return self._build_response(
            state,
            IntentType.RECALL_HISTORY,
            reply,
            start_time,
            tool_used="get_session_summary",
            session_summary=summary,
        )

    def _handle_answer(
        self, state: SessionState, text: str, start_time: float
    ) -> ChatResponse:
        if not state.current_question_id or not state.track:
            return self._handle_end_session(state, text, start_time)

        question = self.bank.get_question(state.current_question_id)
        prior_answers = self.memory.get_answer_history(state.session_id)

        tool_args = {
            "session_id": state.session_id,
            "question_id": question["id"],
            "candidate_answer": text,
            "rubric_version": "v1",
        }
        score_output = self.tools.execute("score_interview_answer", tool_args)

        state.turn_count += 1
        if question["id"] not in state.covered_question_ids:
            state.covered_question_ids.append(question["id"])
        state.rolling_strengths.extend(score_output.strengths[:2])
        state.rolling_gaps.extend(score_output.improvements[:2])
        state.hints_used_for_current = 0

        self.memory.record_answer(
            AnswerHistoryRecord(
                session_id=state.session_id,
                turn_number=state.turn_count,
                question_id=question["id"],
                topic=question["topic"],
                question_prompt=question["prompt"],
                candidate_answer=text,
                overall_score=score_output.overall_score,
                criteria_scores={c.criterion: c.score for c in score_output.criteria},
                strengths=score_output.strengths,
                improvements=score_output.improvements,
            )
        )

        next_q = self.bank.next_question(state.track, state.covered_question_ids)
        if next_q is not None:
            state.current_question_id = next_q["id"]
            state.phase = InterviewPhase.IN_PROGRESS
            followup = None
        else:
            state.current_question_id = None
            state.phase = InterviewPhase.COMPLETED
            followup = (
                f"You have completed all questions in {state.track}! "
                "Say 'summary' or start a new session to review your final breakdown."
            )

        reply = self.renderer.render_evaluation(
            score_output=score_output,
            prior_answers=prior_answers,
            next_question=next_q,
            fallback_followup=followup,
        )

        self.memory.update_session(state)
        self._log_turn_pair(
            state,
            text,
            IntentType.ANSWER,
            reply,
            tool_call={"tool": "score_interview_answer", "args": {"question_id": question["id"]}},
        )
        return self._build_response(
            state,
            IntentType.ANSWER,
            reply,
            start_time,
            tool_used="score_interview_answer",
            rubric_result=score_output,
        )

    def _handle_end_session(
        self, state: SessionState, text: str, start_time: float
    ) -> ChatResponse:
        state.turn_count += 1
        state.phase = InterviewPhase.COMPLETED
        state.current_question_id = None
        summary = self.tools.execute("get_session_summary", {"session_id": state.session_id})
        reply = self.renderer.render_summary(summary)
        self.memory.update_session(state)
        self._log_turn_pair(
            state,
            text,
            IntentType.END_SESSION,
            reply,
            tool_call={"tool": "get_session_summary", "args": {"session_id": state.session_id}},
        )
        return self._build_response(
            state,
            IntentType.END_SESSION,
            reply,
            start_time,
            tool_used="get_session_summary",
            session_summary=summary,
        )

    def _log_turn_pair(
        self,
        state: SessionState,
        user_text: str,
        intent: IntentType,
        coach_reply: str,
        tool_call: Optional[Dict[str, Any]],
    ) -> None:
        self.memory.append_turn(
            state.session_id,
            TurnRecord(
                turn_number=state.turn_count,
                role="user",
                intent=intent.value,
                content=user_text,
                question_id=state.current_question_id,
            ),
        )
        self.memory.append_turn(
            state.session_id,
            TurnRecord(
                turn_number=state.turn_count,
                role="coach",
                intent=intent.value,
                content=coach_reply,
                question_id=state.current_question_id,
                tool_call=tool_call,
            ),
        )

    def _build_response(
        self,
        state: SessionState,
        intent: IntentType,
        reply: str,
        start_time: float,
        tool_used: Optional[str] = None,
        rubric_result: Optional[Any] = None,
        session_summary: Optional[Any] = None,
    ) -> ChatResponse:
        active_topic: Optional[str] = None
        if state.current_question_id:
            active_topic = self.bank.get_question(state.current_question_id)["topic"]
        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        return ChatResponse(
            session_id=state.session_id,
            turn_number=state.turn_count,
            phase=state.phase,
            intent=intent,
            reply=reply,
            active_question_id=state.current_question_id,
            active_topic=active_topic,
            tool_used=tool_used,
            rubric_result=rubric_result,
            session_summary=session_summary,
            memory_snapshot=self.memory.build_memory_snapshot(state.session_id),
            latency_ms=elapsed_ms,
        )
