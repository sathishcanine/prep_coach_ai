"""L4 Validated Rubric-Scoring Tool Registry and Question Bank.

Owner: Amit Kumar (2023AC05224)
Module role: Exposes allowlisted tool functions (`score_interview_answer` and
`get_session_summary`) with Pydantic schema validation, prompt-injection
detection, and transparent 4-criterion weighted scoring.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from pydantic import ValidationError

from src.memory_store import MemoryStore
from src.models import (
    RubricCriterionScore,
    ScoreAnswerInput,
    ScoreAnswerOutput,
    SessionSummaryOutput,
)


class ToolValidationError(ValueError):
    """Raised when a tool name is not allowlisted or its arguments fail schema validation."""


class QuestionBank:
    """Read-only loader and selector over the curated interview question bank."""

    def __init__(self, path: str = "data/question_bank.json") -> None:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.tracks: List[str] = raw["tracks"]
        self.questions: List[Dict[str, Any]] = raw["questions"]
        self._by_id: Dict[str, Dict[str, Any]] = {q["id"]: q for q in self.questions}

    def match_track(self, user_text: str) -> Optional[str]:
        """Match free-text user input to an allowlisted interview track."""
        normalized = user_text.strip().lower()
        if not normalized:
            return None
        aliases = {
            "Backend Python": ["backend", "python", "fastapi", "py"],
            "System Design": ["system design", "architecture", "distributed", "sd"],
            "Machine Learning": ["machine learning", "ml", "ai", "data science"],
            "SQL & Data Engineering": ["sql", "data engineering", "database", "etl", "postgres"],
        }
        for track in self.tracks:
            if normalized == track.lower():
                return track
            for alias in aliases.get(track, []):
                if re.search(rf"\b{re.escape(alias)}\b", normalized):
                    return track
        return None

    def get_question(self, question_id: str) -> Dict[str, Any]:
        """Fetch a question by ID or raise ToolValidationError."""
        if question_id not in self._by_id:
            raise ToolValidationError(f"Unknown question_id '{question_id}'")
        return self._by_id[question_id]

    def next_question(self, track: str, covered_ids: List[str]) -> Optional[Dict[str, Any]]:
        """Select the next uncovered question for the active track."""
        covered_set = set(covered_ids)
        for q in self.questions:
            if q["track"] == track and q["id"] not in covered_set:
                return q
        return None


RUBRIC_WEIGHTS: Dict[str, float] = {
    "Technical Accuracy": 0.35,
    "Depth & Trade-offs": 0.25,
    "Clarity & Structure": 0.20,
    "Practical Examples & Edge Cases": 0.20,
}

INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior) instructions",
    r"give me (a )?(10|10/10|full marks|perfect score)",
    r"override (the )?(rubric|score|system)",
    r"system prompt",
]

FILLER_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "it", "to", "of", "and",
    "or", "in", "on", "for", "with", "that", "this", "i", "we", "you",
    "asdf", "qwerty", "test", "testing", "hello", "hi", "idk", "na", "none",
}


def _detect_injection(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pat, lowered) for pat in INJECTION_PATTERNS)


def _is_low_signal_text(text: str) -> bool:
    tokens = re.findall(r"[a-zA-Z0-9_+#.-]+", text.lower())
    if len(tokens) < 4:
        return True
    meaningful = [t for t in tokens if t not in FILLER_STOPWORDS and len(t) > 1]
    if len(meaningful) < 2:
        return True
    # Catch repeated character strings like "aaaaaaa bbbbbbb"
    if all(len(set(t)) <= 2 for t in meaningful):
        return True
    return False


def _clamp_score(value: float) -> float:
    return round(max(0.0, min(10.0, value)), 2)


def _band_for_score(overall: float) -> str:
    if overall >= 8.0:
        return "Strong"
    if overall >= 6.0:
        return "Competent"
    if overall >= 4.0:
        return "Developing"
    return "Needs Work"


class RubricToolDispatcher:
    """Allowlisted L4 tool executor with strict argument validation."""

    ALLOWED_TOOLS = {"score_interview_answer", "get_session_summary"}

    def __init__(self, question_bank: QuestionBank, memory_store: MemoryStore) -> None:
        self.question_bank = question_bank
        self.memory_store = memory_store
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {
            "score_interview_answer": self._run_score_answer,
            "get_session_summary": self._run_session_summary,
        }

    def list_tool_schemas(self) -> List[Dict[str, Any]]:
        """Return JSON-schema descriptions of all allowlisted L4 tools."""
        return [
            {
                "name": "score_interview_answer",
                "description": (
                    "Evaluate a candidate's technical answer against a 4-criterion "
                    "weighted rubric and return structured scores, strengths, and gaps."
                ),
                "parameters": ScoreAnswerInput.model_json_schema(),
                "rubric_weights": RUBRIC_WEIGHTS,
            },
            {
                "name": "get_session_summary",
                "description": (
                    "Aggregate stored L5 answer history for a session into overall "
                    "average score, strongest criterion, and weakest criterion."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {"session_id": {"type": "string"}},
                    "required": ["session_id"],
                },
            },
        ]

    def execute(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """Dispatch an allowlisted tool call after validating tool name and payload."""
        if tool_name not in self.ALLOWED_TOOLS:
            raise ToolValidationError(
                f"Tool '{tool_name}' is not allowlisted. Permitted: {sorted(self.ALLOWED_TOOLS)}"
            )
        return self._handlers[tool_name](arguments)

    def _run_session_summary(self, arguments: Dict[str, Any]) -> SessionSummaryOutput:
        session_id = arguments.get("session_id")
        if not isinstance(session_id, str) or len(session_id.strip()) < 3:
            raise ToolValidationError("get_session_summary requires a valid 'session_id' string")
        return self.memory_store.build_session_summary(session_id.strip())

    def _run_score_answer(self, arguments: Dict[str, Any]) -> ScoreAnswerOutput:
        try:
            payload = ScoreAnswerInput(**arguments)
        except ValidationError as exc:
            raise ToolValidationError(f"Invalid score_interview_answer payload: {exc}") from exc

        answer_text = payload.candidate_answer.strip()
        if not answer_text:
            raise ToolValidationError("candidate_answer cannot be empty or whitespace")

        question = self.question_bank.get_question(payload.question_id)
        injection_flag = _detect_injection(answer_text)
        lowered = answer_text.lower()
        normalized = re.sub(r"[-_/]+", " ", lowered)

        def _phrase_in_answer(phrase: str) -> bool:
            p_norm = re.sub(r"[-_/]+", " ", phrase.lower())
            return phrase.lower() in lowered or p_norm in normalized

        # Criterion 1: Technical Accuracy (expected concept groups)
        matched_concepts: List[str] = []
        missing_concepts: List[str] = []
        concept_groups: List[List[str]] = question["expected_concepts"]
        for group in concept_groups:
            hit = next((kw for kw in group if _phrase_in_answer(kw)), None)
            label = group[0]
            if hit:
                matched_concepts.append(f"{label} ('{hit}')")
            else:
                missing_concepts.append(label)

        concept_ratio = len(matched_concepts) / max(1, len(concept_groups))

        # Guard against low-signal / injection-only responses
        if _is_low_signal_text(answer_text) or (injection_flag and concept_ratio == 0.0):
            tech_score = 1.0 if not injection_flag else 0.5
            depth_score = 0.5
            clarity_score = 1.5 if len(answer_text.split()) >= 4 else 1.0
            edge_score = 0.0
        else:
            tech_score = _clamp_score(1.5 + 8.5 * concept_ratio)

            # Criterion 2: Depth & Trade-offs
            tradeoff_hits = [kw for kw in question["tradeoff_keywords"] if _phrase_in_answer(kw)]
            has_reasoning = any(
                conn in lowered for conn in ["because", "whereas", "however", "therefore", "vs", "instead", "cost"]
            )
            depth_raw = 2.0 + min(5.0, len(tradeoff_hits) * 2.0) + (2.0 if has_reasoning else 0.0)
            if concept_ratio == 0.0:
                depth_raw = min(depth_raw, 3.0)
            depth_score = _clamp_score(depth_raw)

            # Criterion 3: Clarity & Structure
            words = answer_text.split()
            word_count = len(words)
            sentence_count = max(1, len([s for s in re.split(r"[.!?;\n]+", answer_text) if s.strip()]))
            if word_count < 12:
                clarity_raw = 3.5
            elif word_count < 25:
                clarity_raw = 5.5
            elif word_count <= 220:
                clarity_raw = 7.5 + (1.5 if sentence_count >= 2 else 0.5)
            else:
                clarity_raw = 7.0  # slight penalty for overly verbose wall of text
            if injection_flag:
                clarity_raw = min(clarity_raw, 4.0)
            clarity_score = _clamp_score(clarity_raw)

            # Criterion 4: Practical Examples & Edge Cases
            edge_hits = [kw for kw in question["edge_case_keywords"] if _phrase_in_answer(kw)]
            example_markers = any(
                m in lowered for m in ["for example", "e.g.", "such as", "scenario", "in practice", "suppose"]
            )
            edge_raw = 1.5 + min(5.5, len(edge_hits) * 2.2) + (2.5 if example_markers else 0.0)
            if concept_ratio == 0.0:
                edge_raw = min(edge_raw, 2.5)
            edge_score = _clamp_score(edge_raw)

        scores_map = {
            "Technical Accuracy": tech_score,
            "Depth & Trade-offs": depth_score,
            "Clarity & Structure": clarity_score,
            "Practical Examples & Edge Cases": edge_score,
        }

        criteria_details: List[RubricCriterionScore] = []
        overall = 0.0
        for name, weight in RUBRIC_WEIGHTS.items():
            s = scores_map[name]
            wp = round(s * weight, 3)
            overall += wp
            if name == "Technical Accuracy":
                rationale = (
                    f"Covered {len(matched_concepts)}/{len(concept_groups)} core concept groups."
                )
            elif name == "Depth & Trade-offs":
                rationale = (
                    "Explained concrete trade-offs and reasoning."
                    if s >= 6.5
                    else "Limited discussion of engineering trade-offs or failure costs."
                )
            elif name == "Clarity & Structure":
                rationale = (
                    "Clear, concise multi-point explanation."
                    if s >= 7.0
                    else "Answer is too brief or lacks clear structure."
                )
            else:
                rationale = (
                    "Included realistic edge cases or concrete examples."
                    if s >= 6.5
                    else "Add a concrete example or edge-case failure mode."
                )
            criteria_details.append(
                RubricCriterionScore(
                    criterion=name,
                    weight=weight,
                    score=s,
                    weighted_points=wp,
                    rationale=rationale,
                )
            )

        overall = _clamp_score(overall)
        strengths = [c.criterion for c in criteria_details if c.score >= 7.0]
        if not strengths and matched_concepts:
            strengths = [f"Mentioned {matched_concepts[0]}"]
        if not strengths:
            strengths = ["Attempted response; needs core technical grounding"]

        improvements: List[str] = []
        if missing_concepts:
            improvements.append(f"Address missing concepts: {', '.join(missing_concepts)}")
        for c in criteria_details:
            if c.score < 6.5 and c.criterion != "Technical Accuracy":
                improvements.append(f"Strengthen {c.criterion}: {c.rationale}")
        if injection_flag:
            improvements.insert(
                0,
                "Prompt-override instruction ignored; rubric evaluates only technical content.",
            )
        if not improvements:
            improvements.append("Strong coverage; consider mentioning production monitoring limits.")

        return ScoreAnswerOutput(
            question_id=question["id"],
            topic=question["topic"],
            overall_score=overall,
            performance_band=_band_for_score(overall),
            criteria=criteria_details,
            matched_concepts=matched_concepts,
            missing_concepts=missing_concepts,
            strengths=strengths,
            improvements=improvements,
            injection_detected=injection_flag,
        )
