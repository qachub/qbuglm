"""Domain enums shared across the agent pipeline."""

from enum import StrEnum


class LLMProvider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    BEDROCK = "bedrock"


class PromptStrategy(StrEnum):
    STRUCTURED = "structured"
    COT = "cot"
    REACT = "react"
