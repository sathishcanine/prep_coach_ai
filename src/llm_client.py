"""Controlled Coaching Response Adapter (Local Fallback + Optional LLM).

Owner: SathishKumar R (2025AA05083)
Module role: Formats validated L4 rubric tool outputs and L5 memory context into
natural coaching feedback. Defaults to deterministic offline rendering and
optionally supports Ollama or OpenAI-compatible endpoints without allowing the
LLM to alter numeric rubric scores.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx

from src.models import AnswerHistoryRecord, ScoreAnswerOutput, SessionSummaryOutput


class CoachingResponseRenderer:
    """Renders structured coaching replies using local rules or an optional LLM."""

    def __init__(self) -> None:
        self.mode = os.getenv("LLM_MODE", "local").strip().lower()
        self.ollama_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2")
        self.api_base = os.getenv("LLM_API_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.api_key = os.getenv("LLM_API_KEY", "")
        self.api_model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    def render_evaluation(
        self,
        score_output: ScoreAnswerOutput,
        prior_answers: List[AnswerHistoryRecord],
        next_question: Optional[Dict[str, Any]],
        fallback_followup: Optional[str] = None,
    ) -> str:
        """Render post-answer coaching from validated tool output and L5 history."""
        deterministic = self._deterministic_evaluation_text(
            score_output=score_output,
            prior_answers=prior_answers,
            next_question=next_question,
            fallback_followup=fallback_followup,
        )
        if self.mode == "local":
            return deterministic

        prompt = (
            "You are a concise technical interview coach. Summarize ONLY the facts below. "
            "Do NOT change any numeric scores.\n"
            f"Deterministic coaching baseline:\n{deterministic}"
        )
        llm_reply = self._try_llm_polish(prompt)
        return llm_reply if llm_reply else deterministic

    def _deterministic_evaluation_text(
        self,
        score_output: ScoreAnswerOutput,
        prior_answers: List[AnswerHistoryRecord],
        next_question: Optional[Dict[str, Any]],
        fallback_followup: Optional[str],
    ) -> str:
        lines: List[str] = [
            f"Evaluation for {score_output.question_id} ({score_output.topic}): "
            f"{score_output.overall_score}/10 [{score_output.performance_band}]"
        ]
        if score_output.injection_detected:
            lines.append(
                "Note: Instruction-override phrasing in your answer was ignored; "
                "only technical content was evaluated."
            )

        lines.append("Rubric Breakdown:")
        for c in score_output.criteria:
            lines.append(
                f"- {c.criterion} ({int(c.weight * 100)}%): {c.score}/10 — {c.rationale}"
            )

        lines.append(f"Strengths: {'; '.join(score_output.strengths)}")
        lines.append(f"Next Improvements: {'; '.join(score_output.improvements)}")

        if prior_answers:
            prev = prior_answers[-1]
            delta = round(score_output.overall_score - prev.overall_score, 2)
            trend = f"+{delta}" if delta >= 0 else f"{delta}"
            lines.append(
                f"Progress Memory: Previous answer ({prev.question_id}, {prev.topic}) "
                f"scored {prev.overall_score}/10 (delta: {trend})."
            )

        if next_question is not None:
            lines.append("")
            lines.append(
                f"Next Question [{next_question['id']} - {next_question['topic']}]: "
                f"{next_question['prompt']}"
            )
        elif fallback_followup:
            lines.append("")
            lines.append(fallback_followup)

        return "\n".join(lines)

    def render_summary(self, summary: SessionSummaryOutput) -> str:
        """Format final or mid-session L5 performance summary."""
        if summary.questions_answered == 0:
            return (
                f"Session {summary.session_id} ended with 0 evaluated answers. "
                "Start a new session whenever you are ready to practice."
            )

        lines = [
            f"Interview Session Summary ({summary.session_id})",
            f"Candidate: {summary.candidate_name} | Track: {summary.track}",
            f"Questions Answered: {summary.questions_answered} | Average Score: {summary.average_score}/10",
            "Criterion Averages:",
        ]
        for criterion, avg in summary.criterion_averages.items():
            lines.append(f"- {criterion}: {avg}/10")
        lines.append(f"Strongest Area: {summary.strongest_area}")
        lines.append(f"Priority Focus Area: {summary.weakest_area}")
        lines.append(f"Topics Covered: {', '.join(summary.topics_covered)}")
        return "\n".join(lines)

    def _try_llm_polish(self, prompt: str) -> Optional[str]:
        """Attempt external LLM phrasing with strict timeout and silent fallback."""
        try:
            if self.mode == "ollama":
                with httpx.Client(timeout=8.0) as client:
                    resp = client.post(
                        f"{self.ollama_url}/api/generate",
                        json={"model": self.ollama_model, "prompt": prompt, "stream": False},
                    )
                    resp.raise_for_status()
                    text = resp.json().get("response", "").strip()
                    return text or None

            if self.mode == "openai_compatible" and self.api_key and "placeholder" not in self.api_key:
                with httpx.Client(timeout=8.0) as client:
                    resp = client.post(
                        f"{self.api_base}/chat/completions",
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        json={
                            "model": self.api_model,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.2,
                        },
                    )
                    resp.raise_for_status()
                    choices = resp.json().get("choices", [])
                    if choices:
                        text = choices[0]["message"]["content"].strip()
                        return text or None
        except Exception:
            return None
        return None
