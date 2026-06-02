"""Per-call and per-mutant result data models."""

from dataclasses import dataclass, field

from ..core.validator import ValidationResult


@dataclass
class LLMCallRecord:
    """Record of a single LLM call (prompt, response, and usage).

    Two complementary fields track why an agent call ended:

    - ``stop_reason`` -- model-level signal from the LLM API indicating why
      generation stopped (e.g. ``"end_turn"``, ``"max_tokens"``).  Set
      automatically by ``extract_metrics()``.
    - ``cutoff_reason`` -- pipeline-level signal from ``CutoffHookProvider``
      indicating the agent loop was force-stopped (e.g. ``"timeout"``,
      ``"max_turns"``).  Set by the runner after metrics extraction.
    """

    prompt: str
    response: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    duration_seconds: float
    tools_used: dict[str, int] = field(default_factory=dict)
    cutoff_reason: str | None = None
    turn_count: int = 0
    stop_reason: str | None = None


@dataclass
class FixerCallRecord(LLMCallRecord):
    """Record of a fixer LLM call, including the output file path."""

    fixed_file: str | None = None


@dataclass
class Attempt:
    """One find -> fix -> validate cycle."""

    attempt: int
    finder: LLMCallRecord | None = None
    fixer: FixerCallRecord | None = None
    validation: ValidationResult | None = None


@dataclass
class MutantResult:
    """Result of processing a single mutant.

    The ``cutoff_reason`` here is a per-mutant budget cutoff (e.g.
    ``"token_budget"``) set by the runner when accumulated token usage across
    all iterations exceeds ``--max-mutant-tokens``.  This is distinct from the
    per-call ``LLMCallRecord.cutoff_reason`` (hook-level) and
    ``LLMCallRecord.stop_reason`` (model-level).
    """

    mutant_id: str
    mutant_file: str
    success: bool = False
    total_attempts: int = 0
    pipeline_error: str | None = None
    cutoff_reason: str | None = None
    iterations: list[Attempt] = field(default_factory=list)


@dataclass
class ValidationParams:
    """Validation parameters nested in RunParams."""

    margin_of_error: float
    fidelity_threshold: float
    shots: int


@dataclass
class RunParams:
    """LLM and pipeline configuration snapshot for the run."""

    provider: str
    finder_model: str
    fixer_model: str
    strategy: str
    temperature: float
    fixer_temperature: float
    max_tokens: int | None
    max_retries: int
    validation: ValidationParams
    max_agent_turns: int | None = None
    agent_timeout_seconds: float | None = None
    max_mutant_tokens: int | None = None
