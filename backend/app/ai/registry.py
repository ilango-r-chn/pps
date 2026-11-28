"""Model registry: loads config/models.yaml and resolves purpose → model entry (ai-models.md §5–6).

Code asks for a purpose, never a model. This module is the only place model names are read.
The file is re-read when it changes on disk, so editing models.yaml is enough to switch a purpose
(workers pick it up on their next call; the Setup page on its next request).
"""

import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

from app.settings import get_settings

LLM_PURPOSES = ("extract", "answer", "suggest", "rationale", "fast")
PURPOSES = (*LLM_PURPOSES, "embed", "rerank")
Purpose = Literal["extract", "answer", "suggest", "rationale", "fast", "embed", "rerank"]

PURPOSE_DESCRIPTIONS: dict[str, str] = {
    "extract": "Overview, Pricing and Requirements extraction; case study cards",
    "answer": "Common, manual and accepted questions; Ask mode in search",
    "suggest": "AI question suggestions",
    "rationale": "Case study match explanations",
    "fast": "Document kind, duplicate judge, Key Consideration category, requirement rewrite",
    "embed": "Vectors for chunks, questions, case study cards and queries",
    "rerank": "Ordering search candidates; matching evidence",
}

PROMPT_OVERHEAD_TOKENS = 1500   # system prompt + schema overhead (ai-models.md §8)
LOCAL_TIMEOUT_S = 300           # ai-models.md §6
CLOUD_TIMEOUT_S = 120

_VAR = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


def _substitute(value: Any) -> Any:
    if isinstance(value, str):
        return _VAR.sub(lambda m: os.environ.get(m.group(1)) or (m.group(2) or ""), value)
    if isinstance(value, dict):
        return {k: _substitute(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v) for v in value]
    return value


class RegistryError(Exception):
    pass


@dataclass(frozen=True)
class ResolvedModel:
    purpose: str
    key: str                       # entry name under models/embedders/rerankers in models.yaml
    kind: Literal["llm", "embedder", "reranker"]
    provider_name: str
    provider: dict[str, Any]
    entry: dict[str, Any]
    overridden: bool = False

    @property
    def provider_kind(self) -> str:
        return str(self.provider.get("kind", ""))

    @property
    def external(self) -> bool:
        return bool(self.entry.get("external", False))

    @property
    def model_id(self) -> str:
        e = self.entry
        if "model" in e:
            return str(e["model"])
        return f"{e.get('document_model')} / {e.get('query_model')}"

    @property
    def timeout_s(self) -> int:
        return int(self.entry.get("timeout_s") or (CLOUD_TIMEOUT_S if self.external else LOCAL_TIMEOUT_S))

    @property
    def max_concurrency(self) -> int:
        return max(1, int(self.entry.get("max_concurrency", 1)))

    def input_budget(self) -> int | None:
        """Input token budget per call = context_window − max_output_tokens − overhead, capped by config."""
        if self.kind != "llm":
            return None
        ctx = int(self.entry.get("context_window", 8192))
        out = int(self.entry.get("max_output_tokens", 2048))
        budget = ctx - out - PROMPT_OVERHEAD_TOKENS
        cap = self.entry.get("input_budget_cap")
        return min(budget, int(cap)) if cap else budget


@dataclass
class Registry:
    raw: dict[str, Any]
    active_profile: str
    profile: dict[str, str] = field(default_factory=dict)
    overrides: dict[str, str] = field(default_factory=dict)

    def _entry(self, section: str, key: str) -> dict[str, Any]:
        entry = (self.raw.get(section) or {}).get(key)
        if entry is None:
            raise RegistryError(f"'{key}' not found under '{section}' in models.yaml")
        return entry

    def _resolved(self, purpose: str, key: str, overridden: bool) -> ResolvedModel:
        section, kind = {"embed": ("embedders", "embedder"), "rerank": ("rerankers", "reranker")}.get(
            purpose, ("models", "llm"))
        entry = self._entry(section, key)
        provider_name = entry.get("provider", "")
        provider = (self.raw.get("providers") or {}).get(provider_name)
        if provider is None:
            raise RegistryError(f"Model '{key}' uses unknown provider '{provider_name}'")
        return ResolvedModel(purpose, key, kind, provider_name, provider, entry, overridden)  # type: ignore[arg-type]

    def resolve(self, purpose: str) -> ResolvedModel:
        if purpose not in PURPOSES:
            raise RegistryError(f"Unknown AI purpose '{purpose}'")
        overridden = purpose in self.overrides
        key = self.overrides.get(purpose) or self.profile.get(purpose)
        if not key:
            raise RegistryError(f"Purpose '{purpose}' is not mapped in profile '{self.active_profile}'")
        return self._resolved(purpose, key, overridden)

    def all(self) -> list[ResolvedModel]:
        return [self.resolve(p) for p in PURPOSES]

    def embedder_for_space(self, space_name: str) -> ResolvedModel:
        """The embedder that serves a space: the `embed` purpose if it matches, else any usable entry
        declaring that space (e.g. the old model while a new space is being built)."""
        current = self.resolve("embed")
        if current.entry.get("space") == space_name:
            return current
        for key, entry in (self.raw.get("embedders") or {}).items():
            if entry.get("space") != space_name:
                continue
            m = self._resolved("embed", key, overridden=False)
            if not _provider_problem(m):
                return m
        raise RegistryError(f"No usable embedder in models.yaml declares space '{space_name}'")

    def validate(self) -> list[str]:
        """Problems that stop a purpose from working (unresolvable purposes, missing keys or endpoints)."""
        problems: list[str] = []
        for p in PURPOSES:
            try:
                m = self.resolve(p)
            except RegistryError as e:
                problems.append(str(e))
                continue
            if (msg := _provider_problem(m)) is not None:
                problems.append(f"Purpose '{p}': {msg}")
            if m.kind == "embedder" and not m.entry.get("space"):
                problems.append(f"Purpose 'embed': embedder '{m.key}' must declare a 'space'")
        return problems


def _provider_problem(m: ResolvedModel) -> str | None:
    if "api_key" in m.provider and not m.provider.get("api_key"):
        return f"provider '{m.provider_name}' needs an API key (environment variable not set)"
    if m.provider_kind in ("openai_embeddings", "http_rerank") and not m.provider.get("base_url"):
        return f"provider '{m.provider_name}' needs a base_url (environment variable not set)"
    if m.provider_name == "vllm" and not m.provider.get("base_url"):
        return "provider 'vllm' needs VLLM_URL"
    return None


def load_registry(path: str | None = None) -> Registry:
    file = Path(path or get_settings().models_file)
    raw = _substitute(yaml.safe_load(file.read_text()) or {})
    active = raw.get("active_profile") or "laptop"
    profiles = raw.get("profiles") or {}
    if active not in profiles:
        raise RegistryError(f"Active profile '{active}' is not defined in models.yaml")
    return Registry(raw=raw, active_profile=active, profile=dict(profiles[active]),
                    overrides=dict(raw.get("overrides") or {}))


_lock = threading.Lock()
_cache: tuple[float, Registry] | None = None


def get_registry() -> Registry:
    """Cached registry, reloaded when models.yaml's modification time changes."""
    global _cache
    path = Path(get_settings().models_file)
    mtime = path.stat().st_mtime
    with _lock:
        if _cache is None or _cache[0] != mtime:
            _cache = (mtime, load_registry(str(path)))
        return _cache[1]
