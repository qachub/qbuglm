"""Shared agent factory for bug finder and bug fixer agents."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from strands import Agent

from ..config import LLMConfig
from ..enums import PromptStrategy
from ..providers import build_model
from ..tools.file_tools import diff_qasm_files, read_qasm_file, write_qasm_file
from ..tools.syntax import check_qasm_syntax
from .prompts import BUG_FINDER_PROMPTS, BUG_FIXER_PROMPTS

if TYPE_CHECKING:
    from strands.hooks import HookProvider

_AGENT_ROLES: dict[str, tuple[dict[str, str], list]] = {
    "finder": (BUG_FINDER_PROMPTS, [read_qasm_file, check_qasm_syntax, diff_qasm_files]),
    "fixer": (BUG_FIXER_PROMPTS, [read_qasm_file, write_qasm_file, check_qasm_syntax]),
}


def create_agent(
    role: str,
    llm_config: LLMConfig,
    strategy: PromptStrategy = PromptStrategy.STRUCTURED,
    hooks: list[HookProvider] | None = None,
    callback_handler: Callable | None = None,
) -> Agent:
    """Create a bug finder or bug fixer agent.

    Args:
        role: Either ``"finder"`` or ``"fixer"``.
        llm_config: LLM provider/model configuration.
        strategy: Prompting strategy to select the system prompt variant.
        hooks: Optional hook providers (e.g. cutoff hooks).
        callback_handler: Callback for streaming output. Pass ``None`` to use
            the Strands default (prints to stdout). Pass a no-op handler to
            suppress streaming output.
    """
    prompt_dict, base_tools = _AGENT_ROLES[role]
    model = build_model(llm_config)
    system_prompt = prompt_dict[strategy]

    tools: list = list(base_tools)

    agent_kwargs: dict = {
        "model": model,
        "system_prompt": system_prompt,
        "tools": tools,
        "hooks": hooks or [],
    }
    if callback_handler is not None:
        agent_kwargs["callback_handler"] = callback_handler

    return Agent(**agent_kwargs)
