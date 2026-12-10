"""End-to-End FastAPI & Multi-Turn Use-Case Tests (D1 + D4 Coverage).

Owner: Akshat Jain (2025AA05010)
"""

from pathlib import Path

from fastapi.testclient import TestClient

from src import load_project_env
from src.app import create_app

BANK_PATH = str(Path(__file__).resolve().parent.parent / "data" / "question_bank.json")


def _client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=str(tmp_path / "e2e.db"), question_bank_path=BANK_PATH)
    return TestClient(app)


def test_full_multiturn_interview_flow_uc1_to_uc5(tmp_path: Path) -> None:
    client = _client(tmp_path)

    # Health & tool schemas
    assert client.get("/api/health").status_code == 200
    assert len(client.get("/api/tools").json()["tools"]) == 2

    # UC-1: Start session & select track
    start = client.post("/api/sessions", json={"candidate_name": "Akshat", "track": "Backend Python"})
    assert start.status_code == 200
    session_id = start.json()["session"]["session_id"]
    assert start.json()["session"]["current_question_id"] == "PY-01"

    # UC-2: Substantive answer triggers L4 score_interview_answer
    ans1 = client.post(
        "/api/chat",
        json={
            "session_id": session_id,
            "message": (
                "The GIL restricts CPython to one bytecode thread at a time. For CPU-bound "
                "tasks I choose multiprocessing despite higher memory overhead and pickle IPC, "
                "whereas for I/O-bound services asyncio handles concurrency without blocking."
            ),
        },
    )
    assert ans1.status_code == 200
    body1 = ans1.json()
    assert body1["tool_used"] == "score_interview_answer"
    assert body1["rubric_result"]["overall_score"] >= 7.0
    assert body1["active_question_id"] == "PY-02"

    # UC-4: Hint request on PY-02 without scoring penalty
    hint_resp = client.post("/api/chat", json={"session_id": session_id, "message": "Can I get a hint?"})
    assert hint_resp.status_code == 200
    assert hint_resp.json()["intent"] == "hint_request"
    assert hint_resp.json()["tool_used"] is None
    assert hint_resp.json()["active_question_id"] == "PY-02"

    # Second answer on PY-02 (partial answer to exercise delta tracking)
    ans2 = client.post(
        "/api/chat",
        json={
            "session_id": session_id,
            "message": (
                "Clients send an Idempotency-Key header stored in a database unique constraint "
                "so retries return the cached response instead of duplicating payments."
            ),
        },
    )
    assert ans2.status_code == 200
    assert "Progress Memory:" in ans2.json()["reply"]

    # UC-3: Multi-turn memory recall referencing earlier turns
    recall = client.post(
        "/api/chat",
        json={"session_id": session_id, "message": "How did I do compared to my first answer?"},
    )
    assert recall.status_code == 200
    assert recall.json()["intent"] == "recall_history"
    assert "PY-01" in recall.json()["reply"]
    assert "PY-02" in recall.json()["reply"]

    # UC-5: End session and aggregate summary
    end_resp = client.post("/api/chat", json={"session_id": session_id, "message": "end interview"})
    assert end_resp.status_code == 200
    assert end_resp.json()["phase"] == "completed"
    assert end_resp.json()["session_summary"]["questions_answered"] == 2

    hist = client.get(f"/api/sessions/{session_id}/history")
    assert hist.status_code == 200
    assert len(hist.json()["answer_history"]) == 2


def test_negative_unknown_session_returns_404(tmp_path: Path) -> None:
    client = _client(tmp_path)
    resp = client.post("/api/chat", json={"session_id": "sess-missing", "message": "hello"})
    assert resp.status_code == 404
    assert "Unknown session_id" in resp.json()["detail"]


def test_load_project_env_reads_env_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("LLM_MODE", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODE=ollama\n", encoding="utf-8")
    load_project_env(env_path=env_file)
    import os

    assert os.getenv("LLM_MODE") == "ollama"

