"""Interactive Command-Line Interface for P08 Technical Interview Practice Coach.

Owner: Akshat Jain (2025AA05010)
Module role: Allows running and demonstrating multi-turn interviews directly from
a terminal without starting a browser, reading/writing the same SQLite store.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from src import load_project_env
from src.llm_client import CoachingResponseRenderer
from src.memory_store import MemoryStore, SessionNotFoundError
from src.models import InterviewPhase
from src.orchestrator import InterviewOrchestrator
from src.rubric_tool import QuestionBank, RubricToolDispatcher

BASE_DIR = Path(__file__).resolve().parent.parent


def build_orchestrator(db_path: str | None = None) -> InterviewOrchestrator:
    load_project_env()
    resolved_db = db_path or os.getenv("INTERVIEW_DB_PATH", str(BASE_DIR / "data" / "interview_memory.db"))
    resolved_bank = os.getenv("QUESTION_BANK_PATH", str(BASE_DIR / "data" / "question_bank.json"))
    memory = MemoryStore(db_path=resolved_db)
    bank = QuestionBank(path=resolved_bank)
    tools = RubricToolDispatcher(question_bank=bank, memory_store=memory)
    return InterviewOrchestrator(
        memory_store=memory,
        question_bank=bank,
        tool_dispatcher=tools,
        renderer=CoachingResponseRenderer(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="P08 Technical Interview Practice Coach CLI")
    parser.add_argument("--name", default="Candidate", help="Candidate name")
    parser.add_argument("--track", default=None, help="Optional initial track")
    parser.add_argument("--session-id", default=None, help="Resume an existing session_id")
    parser.add_argument("--db", default=None, help="SQLite database path")
    args = parser.parse_args()

    orch = build_orchestrator(db_path=args.db)

    if args.session_id:
        try:
            state = orch.memory.get_session(args.session_id)
            print(f"[Resumed Session {state.session_id} | Track: {state.track} | Phase: {state.phase.value}]")
            if state.current_question_id:
                q = orch.bank.get_question(state.current_question_id)
                print(f"Coach: Active Question [{q['id']} - {q['topic']}]: {q['prompt']}")
        except SessionNotFoundError as exc:
            print(f"Error: {exc}")
            return
    else:
        try:
            state = orch.start_session(candidate_name=args.name, track=args.track)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        turns = orch.memory.get_turns(state.session_id)
        print(f"[Session ID: {state.session_id}]")
        if turns:
            print(f"\nCoach: {turns[-1].content}")

    while True:
        try:
            user_input = input("\nYou: ")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting CLI.")
            break

        resp = orch.handle_turn(state.session_id, user_input)
        print(f"\nCoach [{resp.intent.value} | {resp.latency_ms} ms]:\n{resp.reply}")
        if resp.phase == InterviewPhase.COMPLETED and resp.intent.value == "end_session":
            break


if __name__ == "__main__":
    main()
