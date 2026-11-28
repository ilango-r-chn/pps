"""LLM gateway (ai-models.md §6). The only module that imports LiteLLM.

    gateway.complete_structured("extract", prompt, Overview)  → validated Overview
    gateway.complete_text("rationale", prompt)                 → str
    gateway.budget("extract")                                  → input token budget

Behaviour:
1. Messages = system prompt + rendered template.
2. Structured output via the model's `structured_output` mode from models.yaml:
   json_schema (constrained decoding: Ollama `format`, vLLM structured outputs, Anthropic) or
   json_mode (JSON mode + schema in the prompt) or none (schema in the prompt only).
3. Validate with Pydantic; on failure retry once with the validation error; then StructuredOutputError.
4. Network / rate-limit / 5xx errors retry with backoff; other errors fail immediately.
5. A cross-process slot enforces `max_concurrency` per model; every call is logged with tokens and duration.
"""

import json
import re
import time
from dataclasses import dataclass
from typing import Any, TypeVar

import litellm
from pydantic import BaseModel, ValidationError

from app.ai.concurrency import model_slot
from app.ai.errors import AIUnavailable, StructuredOutputError
from app.ai.prompts import render
from app.ai.registry import LLM_PURPOSES, ResolvedModel, get_registry
from app.logs import get_logger

log = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)

litellm.telemetry = False
litellm.drop_params = True          # ignore OpenAI params a provider doesn't support
litellm.suppress_debug_info = True

_RETRYABLE = (
    litellm.exceptions.APIConnectionError,
    litellm.exceptions.Timeout,
    litellm.exceptions.RateLimitError,
    litellm.exceptions.ServiceUnavailableError,
    litellm.exceptions.InternalServerError,
)
NETWORK_RETRIES = 3
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


@dataclass(frozen=True)
class CallInfo:
    """What served a call — stored with extraction runs and answers."""

    purpose: str
    model_key: str
    model_id: str


class LLMGateway:
    def model(self, purpose: str) -> ResolvedModel:
        if purpose not in LLM_PURPOSES:
            raise ValueError(f"'{purpose}' is not a text-generation purpose")
        return get_registry().resolve(purpose)

    def info(self, purpose: str) -> CallInfo:
        m = self.model(purpose)
        return CallInfo(purpose, m.key, m.model_id)

    def budget(self, purpose: str) -> int:
        """Input token budget per call for this purpose (ai-models.md §8)."""
        return int(self.model(purpose).input_budget() or 0)

    # ------------------------------------------------------------------ public API

    def complete_text(self, purpose: str, prompt: str, *, system: str | None = None) -> str:
        m = self.model(purpose)
        content, _ = self._call(m, self._messages(system, prompt), response_format=None)
        return _clean(content)

    def complete_structured(self, purpose: str, prompt: str, schema: type[T], *, system: str | None = None) -> T:
        m = self.model(purpose)
        mode = m.entry.get("structured_output", "json_schema")
        response_format: dict[str, Any] | None
        json_schema = schema.model_json_schema()
        if mode == "json_schema":
            response_format = {"type": "json_schema",
                               "json_schema": {"name": schema.__name__, "schema": json_schema}}
        else:   # no native schema support: JSON mode if available, else prompt only
            response_format = {"type": "json_object"} if mode == "json_mode" else None
        # The schema always goes in the prompt too: constrained decoding enforces structure, but the model
        # only learns field meanings and formats (descriptions, e.g. "ISO 8601 date") by reading them.
        # This is the "schema overhead" in the input budget (ai-models.md §8).
        user = (f"{prompt}\n\nReturn a single JSON object that matches this JSON schema "
                f"(field descriptions say what each value must contain and its format):\n"
                f"{json.dumps(json_schema, separators=(',', ':'))}")
        messages = self._messages(system, user)

        content, meta = self._call(m, messages, response_format=response_format)
        try:
            return _parse(content, schema)
        except (ValidationError, ValueError) as first:
            error = _short_error(first)
            truncated = meta.get("finish_reason") == "length" or "EOF while parsing" in error
            log.info("ai.structured_retry", purpose=purpose, model=m.key, error=error, truncated=truncated)
            if truncated:
                # Replaying a cut-off answer only makes the next one longer: ask for a shorter one instead.
                messages = [*messages, {"role": "user", "content": (
                    "Your previous answer was too long and was cut off. Answer again, more concisely: quotes of at "
                    "most 15 words, only the most important items, no repeated values.")}]
            else:
                messages = [*messages, {"role": "assistant", "content": content},
                            {"role": "user", "content": f"That output is not valid: {error}\n"
                                                        "Return the corrected JSON object only."}]
            content, _ = self._call(m, messages, response_format=response_format)
            try:
                return _parse(content, schema)
            except (ValidationError, ValueError) as second:
                raise StructuredOutputError(purpose, m.key, _short_error(second), content[:2000]) from second

    # ------------------------------------------------------------------ internals

    @staticmethod
    def _messages(system: str | None, user: str) -> list[dict[str, str]]:
        return [{"role": "system", "content": system or render("system.md.j2").text},
                {"role": "user", "content": user}]

    def _call(self, m: ResolvedModel, messages: list[dict[str, str]], *,
              response_format: dict[str, Any] | None) -> tuple[str, dict[str, Any]]:
        kwargs: dict[str, Any] = {
            "model": m.entry["model"],
            "messages": messages,
            "temperature": m.entry.get("temperature", 0.1),
            "max_tokens": m.entry.get("max_output_tokens", 2048),
            "timeout": m.timeout_s,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format
        if m.provider.get("base_url"):
            kwargs["api_base"] = m.provider["base_url"]
        if m.provider.get("api_key"):
            kwargs["api_key"] = m.provider["api_key"]
        if m.provider_name == "ollama" or str(m.entry["model"]).startswith(("ollama/", "ollama_chat/")):
            kwargs["num_ctx"] = m.entry.get("context_window", 8192)  # Ollama's default context is far smaller
        kwargs.update(m.entry.get("options") or {})                  # e.g. think: false (models.yaml)

        last: Exception | None = None
        for attempt in range(1, NETWORK_RETRIES + 1):
            started = time.monotonic()
            try:
                with model_slot(m.key, m.max_concurrency, lease_s=m.timeout_s + 30):
                    resp = litellm.completion(**kwargs)
            except _RETRYABLE as exc:
                last = exc
                log.warning("ai.call_retry", purpose=m.purpose, model=m.key, attempt=attempt, error=str(exc)[:300])
                if attempt < NETWORK_RETRIES:
                    time.sleep(2 ** attempt)
                continue
            usage = getattr(resp, "usage", None) or {}
            content = resp.choices[0].message.content or ""
            log.info("ai.call", purpose=m.purpose, model=m.key, model_id=m.model_id,
                     input_tokens=getattr(usage, "prompt_tokens", None),
                     output_tokens=getattr(usage, "completion_tokens", None),
                     duration_ms=int((time.monotonic() - started) * 1000), attempt=attempt)
            return content, {"usage": usage, "finish_reason": getattr(resp.choices[0], "finish_reason", None)}
        raise AIUnavailable(f"{m.purpose} model '{m.key}' is unreachable: {last}") from last


def _clean(content: str) -> str:
    return _THINK.sub("", content).strip()


def _parse(content: str, schema: type[T]) -> T:
    text = _clean(content)
    if (m := _FENCE.match(text)) is not None:
        text = m.group(1)
    if not text.startswith("{"):  # tolerate leading prose in prompt-only mode
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no JSON object in the output")
        text = text[start:end + 1]
    return schema.model_validate_json(text)


def _short_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()[:8]]
        return "; ".join(parts)
    return str(exc)[:500]


gateway = LLMGateway()
