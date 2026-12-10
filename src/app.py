"""FastAPI Service & Static Web UI Entrypoint.

Owner: Akshat Jain (2025AA05010)
Module role: Exposes REST endpoints for session initialization, multi-turn
interview chat, retained L5 history inspection, L4 tool schema inspection, and
serves the interactive single-page practice coach UI.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src import load_project_env
from src.llm_client import CoachingResponseRenderer
from src.memory_store import MemoryStore, SessionNotFoundError
from src.models import ChatRequest, ChatResponse, CreateSessionRequest
from src.orchestrator import InterviewOrchestrator
from src.rubric_tool import QuestionBank, RubricToolDispatcher, ToolValidationError

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(
    db_path: str | None = None,
    question_bank_path: str | None = None,
) -> FastAPI:
    """Application factory enabling clean isolated test instances."""
    load_project_env()
    resolved_db = db_path or os.getenv("INTERVIEW_DB_PATH", str(BASE_DIR / "data" / "interview_memory.db"))
    resolved_bank = question_bank_path or os.getenv(
        "QUESTION_BANK_PATH", str(BASE_DIR / "data" / "question_bank.json")
    )

    memory = MemoryStore(db_path=resolved_db)
    bank = QuestionBank(path=resolved_bank)
    tools = RubricToolDispatcher(question_bank=bank, memory_store=memory)
    renderer = CoachingResponseRenderer()
    orchestrator = InterviewOrchestrator(
        memory_store=memory,
        question_bank=bank,
        tool_dispatcher=tools,
        renderer=renderer,
    )

    application = FastAPI(
        title="P08 Technical Interview Practice Coach",
        version="1.0.0",
        description="BITS Pilani WILP Conversational AI Phase I (L1-L5)",
    )
    application.state.memory = memory
    application.state.bank = bank
    application.state.tools = tools
    application.state.orchestrator = orchestrator

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", include_in_schema=False)
    def serve_ui() -> FileResponse:
        return FileResponse(str(STATIC_DIR / "index.html"))

    @application.get("/api/health")
    def health_check() -> Dict[str, Any]:
        return {
            "status": "ok",
            "project": "P08 Technical Interview Practice Coach",
            "llm_mode": renderer.mode,
            "tracks": bank.tracks,
            "question_count": len(bank.questions),
        }

    @application.get("/api/tracks")
    def list_tracks() -> Dict[str, List[str]]:
        return {"tracks": bank.tracks}

    @application.get("/api/tools")
    def list_tools() -> Dict[str, Any]:
        return {"tools": tools.list_tool_schemas()}

    @application.post("/api/sessions")
    def create_session(payload: CreateSessionRequest) -> Dict[str, Any]:
        try:
            state = orchestrator.start_session(
                candidate_name=payload.candidate_name,
                track=payload.track,
                difficulty=payload.difficulty,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        turns = memory.get_turns(state.session_id)
        opening_message = turns[-1].content if turns else ""
        return {
            "session": state.model_dump(),
            "opening_message": opening_message,
            "memory_snapshot": memory.build_memory_snapshot(state.session_id),
        }

    @application.get("/api/sessions")
    def list_sessions() -> Dict[str, Any]:
        sessions = [s.model_dump() for s in memory.list_sessions()]
        return {"sessions": sessions}

    @application.get("/api/sessions/{session_id}/history")
    def get_session_history(session_id: str) -> Dict[str, Any]:
        try:
            state = memory.get_session(session_id)
            turns = [t.model_dump() for t in memory.get_turns(session_id)]
            answers = [a.model_dump() for a in memory.get_answer_history(session_id)]
            summary = memory.build_session_summary(session_id).model_dump()
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "session": state.model_dump(),
            "turns": turns,
            "answer_history": answers,
            "summary": summary,
        }

    @application.post("/api/chat", response_model=ChatResponse)
    def post_chat(payload: ChatRequest) -> ChatResponse:
        try:
            return orchestrator.handle_turn(payload.session_id, payload.message)
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ToolValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return application


app = create_app()
