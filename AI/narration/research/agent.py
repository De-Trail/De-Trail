"""Bounded model tool loop and diagnostics for research ingestion."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from narration.research.config import IngestionLimits, TOPICS


class FactOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    subject_id: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    subtopic: str = ""
    content: str = Field(min_length=1)
    context: str = ""
    source_ids: list[str] = Field(min_length=1)


class ResearchOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_poi_ids: list[str] = Field(default_factory=list)
    facts: list[FactOutput] = Field(default_factory=list)


@dataclass
class IngestionRun:
    worker: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    tool_events: list[dict[str, Any]] = field(default_factory=list)
    web_search_decisions: list[dict[str, Any]] = field(default_factory=list)
    discovered_pois: list[dict[str, Any]] = field(default_factory=list)
    catalog_observations: list[dict[str, Any]] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)
    source_excerpts: list[dict[str, Any]] = field(default_factory=list)
    image_events: list[dict[str, Any]] = field(default_factory=list)
    attempted_areas: list[dict[str, Any]] = field(default_factory=list)
    first_source_ready_seconds: float | None = None
    preparation_seconds: float = 0.0
    model_round_seconds: list[float] = field(default_factory=list)
    model_round_diagnostics: list[dict[str, Any]] = field(default_factory=list)
    final_response: str = ""
    parsed_output: dict[str, Any] = field(default_factory=dict)
    outcomes: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0


from narration.research.config import _OUTPUT_INSTRUCTIONS


def parse_output(text: str) -> ResearchOutput:
    if not text or not text.strip():
        raise ValueError("Model returned no final content")
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
            return ResearchOutput.model_validate(value)
        except (json.JSONDecodeError, ValidationError):
            continue
    raise ValueError("Model response contains no valid ingestion JSON")


def fact_system_prompt(limits: IngestionLimits, scope_instruction: str) -> str:
    return (_OUTPUT_INSTRUCTIONS + scope_instruction + "\n"
            + f"Return at most {limits.max_facts_per_worker} facts. Each content must have "
            + f"{limits.min_fact_chars}-{limits.max_fact_chars} characters. "
            + f"Each context may contain at most {limits.max_context_chars} characters. "
            + "Return an empty facts list when source text has no useful supported facts.")


def run_model_loop(model: Any, messages: list[dict[str, Any]], *,
                   tools: list[dict[str, Any]], handler: Callable[[str, dict[str, Any]], dict],
                   limits: IngestionLimits, report: IngestionRun) -> ResearchOutput | None:
    report.messages = list(messages)
    tool_calls_used = 0
    for _ in range(limits.model_max_rounds):
        started = time.perf_counter()
        try:
            reply = model.create(report.messages, tools=tools,
                                 tool_choice="auto" if tools else "none")
        except Exception as exc:
            report.errors.append(f"Model request failed: {type(exc).__name__}: {exc}")
            return None
        report.model_round_seconds.append(round(time.perf_counter() - started, 3))
        calls = reply.get("tool_calls") or []
        content = reply.get("content") or ""
        report.model_round_diagnostics.append({
            "finish_reason": reply.get("_finish_reason"),
            "usage": reply.get("_usage"),
            "content_chars": len(str(content)),
            "tool_call_count": len(calls),
        })
        if calls:
            if not tools:
                report.errors.append("Model requested a tool in a tool-free batch")
                return None
            assistant_message = {"role": "assistant", "content": content,
                                 "tool_calls": calls}
            report.messages.append(assistant_message)
            for call in calls:
                tool_calls_used += 1
                name = str((call.get("function") or {}).get("name") or "")
                raw_args = (call.get("function") or {}).get("arguments") or "{}"
                try:
                    if tool_calls_used > limits.model_max_tool_calls:
                        raise ValueError("Tool call budget exhausted")
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    if not isinstance(args, dict):
                        raise ValueError("Tool arguments must be an object")
                    result = handler(name, args)
                except Exception as exc:
                    result = {"error": f"{type(exc).__name__}: {exc}"}
                    report.errors.append(f"{name}: {result['error']}")
                report.tool_events.append({"name": name, "arguments": raw_args,
                                           "result": result})
                report.messages.append({"role": "tool", "tool_call_id": call.get("id", ""),
                                        "content": json.dumps(result, ensure_ascii=False)})
            continue
        report.final_response = str(content)
        report.messages.append({"role": "assistant", "content": str(content)})
        if not content and reply.get("_finish_reason") == "length":
            report.errors.append("Model exhausted max_tokens before returning final content")
            return None
        try:
            parsed = parse_output(str(content))
            report.parsed_output = parsed.model_dump()
            return parsed
        except ValueError as exc:
            report.errors.append(str(exc))
            return None
    report.errors.append("Model round budget exhausted without final JSON")
    return None


def function_tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties,
                           "required": required, "additionalProperties": False}}}
