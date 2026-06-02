"""Configuration DTOs and pipeline defaults."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from .enums import LLMProvider, PromptStrategy  # noqa: F401 — re-export for convenience

# ---------------------------------------------------------------------------
# Pipeline defaults — single source of truth for CLI flags
# ---------------------------------------------------------------------------
DEFAULT_MAX_TOKENS: int = 16384
DEFAULT_MAX_RETRIES: int = 2
DEFAULT_MARGIN_OF_ERROR: float = 0.05
DEFAULT_FIDELITY_THRESHOLD: float = 0.99
DEFAULT_SHOTS: int = 1024
DEFAULT_MAX_AGENT_TURNS: int = 15
DEFAULT_AGENT_TIMEOUT_SECONDS: float = 120.0


@dataclass
class LLMConfig:
    """Configuration for an LLM provider."""

    provider: LLMProvider
    model_id: str | None
    agent_role: str | None
    temperature: float
    max_tokens: int | None
    read_timeout: int | None
    streaming: bool

    def __post_init__(self):
        if not 0.0 <= self.temperature <= 1.0:
            raise ValueError(f"temperature must be in [0.0, 1.0], got {self.temperature}")

    def get_model_id(self) -> str:
        if self.model_id:
            return self.model_id
        # Check agent-specific env var (e.g. QBUGLM_FINDER_MODEL_ID)
        if self.agent_role:
            role_model = os.environ.get(f"QBUGLM_{self.agent_role.upper()}_MODEL_ID")
            if role_model:
                return role_model
        # Check shared env var
        env_model = os.environ.get("QBUGLM_MODEL_ID")
        if env_model:
            return env_model
        raise ValueError(
            "No model ID configured. Set QBUGLM_MODEL_ID in your .env file "
            "or pass --model on the command line."
        )


@dataclass
class PrepareConfig:
    """Configuration for the prepare command."""

    mutants_dir: Path = field(default_factory=lambda: Path("./mutants"))
    output_dir: Path = field(default_factory=lambda: Path("./inputs"))
    specs_file: Path | None = None


@dataclass
class PipelineConfig:
    """Configuration for the full pipeline."""

    finder_llm: LLMConfig
    fixer_llm: LLMConfig
    inputs_dir: Path
    output_dir: Path
    max_retries: int
    margin_of_error: float
    fidelity_threshold: float
    shots: int
    limit: int | None
    max_workers: int
    strategy: PromptStrategy
    max_agent_turns: int | None
    agent_timeout_seconds: float | None
    max_mutant_tokens: int | None
    verbose: bool

    def __post_init__(self):
        if not 0.0 <= self.margin_of_error <= 1.0:
            raise ValueError(f"margin_of_error must be in [0.0, 1.0], got {self.margin_of_error}")
        if not 0.0 <= self.fidelity_threshold <= 1.0:
            raise ValueError(
                f"fidelity_threshold must be in [0.0, 1.0], got {self.fidelity_threshold}"
            )
        if self.shots < 1:
            raise ValueError(f"shots must be >= 1, got {self.shots}")
