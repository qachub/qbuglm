"""Cutoff hook provider for agent loop limits.

Strands agent event-loop structure (for reference)::

    ┌─ Cycle N ────────────────────────────────────────┐
    │  Model inference (streaming)                     │
    │  AfterModelCallEvent   ← timeout check (soft)    │
    │  Message appended                                │
    │                                                  │
    │  For each tool the model requested:              │
    │    BeforeToolCallEvent                           │
    │    Tool executes (e.g. read_qasm_file)           │
    │    AfterToolCallEvent  ← turn count++, check     │
    │                          sets stop_event_loop    │
    │  Tool results appended                           │
    │                                                  │
    │  ★ check stop_event_loop                         │
    │    → if True: STOP, return to caller             │
    │    → if False: recurse into Cycle N+1            │
    └──────────────────────────────────────────────────┘

All cutoffs are **soft**: they set ``stop_event_loop = True`` so the
current cycle completes and the agent returns a valid ``AgentResult``
with full metrics.  This is important for benchmarking — a hard raise
would discard the ``AgentResult`` and lose token-usage data.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from strands.hooks import HookProvider, HookRegistry
from strands.hooks.events import AfterModelCallEvent, AfterToolCallEvent

logger = logging.getLogger(__name__)


class CutoffHookProvider(HookProvider):
    """Enforces turn and timeout limits on agent event loops.

    - **Turns**: checked after each tool call (``AfterToolCallEvent``).
    - **Timeout**: checked after each model call (``AfterModelCallEvent``).

    Both use soft cutoffs (``stop_event_loop``) so the agent always
    returns a valid result with metrics.
    """

    REASON_TIMEOUT = "timeout"
    REASON_MAX_TURNS = "max_turns"

    def __init__(
        self,
        *,
        max_turns: int | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self._max_turns = max_turns
        self._timeout_seconds = timeout_seconds
        self._turn_count = 0
        self._start_time: float | None = None
        self._cutoff_reason: str | None = None

    def register_hooks(self, registry: HookRegistry, **kwargs: Any) -> None:
        registry.add_callback(AfterToolCallEvent, self._on_after_tool_call)
        registry.add_callback(AfterModelCallEvent, self._on_after_model_call)

    @property
    def turn_count(self) -> int:
        return self._turn_count

    @property
    def cutoff_reason(self) -> str | None:
        return self._cutoff_reason

    def reset_for_call(self) -> None:
        """Reset per-call state before each agent invocation."""
        self._turn_count = 0
        self._start_time = time.monotonic()
        self._cutoff_reason = None

    def _on_after_model_call(self, event: AfterModelCallEvent) -> None:
        """Soft-stop the event loop if the timeout has been exceeded."""
        if self._timeout_seconds is not None and self._start_time is not None:
            elapsed = time.monotonic() - self._start_time
            if elapsed >= self._timeout_seconds:
                self._cutoff_reason = self.REASON_TIMEOUT
                logger.warning(
                    "Agent cutoff: %.1f s elapsed (limit: %.1f s)",
                    elapsed,
                    self._timeout_seconds,
                )
                event.invocation_state["request_state"]["stop_event_loop"] = True

    def _on_after_tool_call(self, event: AfterToolCallEvent) -> None:
        """Check turn limit after each tool call."""
        self._turn_count += 1

        if self._max_turns is not None and self._turn_count >= self._max_turns:
            self._cutoff_reason = self.REASON_MAX_TURNS
            logger.warning(
                "Agent cutoff: reached %d turns (limit: %d)", self._turn_count, self._max_turns
            )
            event.invocation_state["request_state"]["stop_event_loop"] = True
