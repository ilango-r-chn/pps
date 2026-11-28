"""AI layer errors (no SDK imports)."""


class AIError(Exception):
    """Base class for AI gateway failures."""


class AIUnavailable(AIError):
    """The model endpoint can't be reached (network, server down). Safe to retry later."""


class StructuredOutputError(AIError):
    """The model returned output that failed schema validation twice (ai-models.md §6)."""

    def __init__(self, purpose: str, model: str, error: str, raw: str):
        super().__init__(f"{purpose} ({model}) returned invalid output twice: {error}")
        self.purpose, self.model, self.error, self.raw = purpose, model, error, raw
