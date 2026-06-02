"""Pipeline runner for the multi-agent bug localization and fixing system.

Call flow::

    PipelineRunner.run()
      |-- create_agents()           create finder + fixer Agent instances
      |-- sequential loop / run_parallel()
            |-- process_mutant()    retry loop for one mutant
                  |-- run_attempt() one find-fix-validate cycle
                        |-- run_finder()      invoke finder agent
                        |-- run_fixer()       invoke fixer agent
                        |-- validate_circuit() Qiskit Aer comparison
      |-- PipelineReport.build()     aggregate results
"""

from __future__ import annotations

import json
import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from strands.agent.agent_result import AgentResult
from strands.types.exceptions import MaxTokensReachedException

from ..agents.factory import create_agent
from ..agents.prompts import FINDER_RETRY_TEMPLATES, FIXER_RETRY_TEMPLATES
from ..config import PipelineConfig
from ..display import PipelineCallbacks
from ..models.report import PipelineReport
from ..models.results import (
    Attempt,
    FixerCallRecord,
    LLMCallRecord,
    MutantResult,
    RunParams,
    ValidationParams,
)
from .errors import is_transient_error
from .hooks import CutoffHookProvider
from .validator import ValidationResult, validate_circuit

if TYPE_CHECKING:
    from strands import Agent

logger = logging.getLogger(__name__)


class AgentWithHooks(NamedTuple):
    agent: Agent
    hooks: CutoffHookProvider


def extract_metrics(
    result: AgentResult,
    *,
    prompt: str,
    cls: type[LLMCallRecord] = LLMCallRecord,
    **extra,
) -> LLMCallRecord:
    """Extract metrics from a Strands AgentResult."""
    usage = result.metrics.accumulated_usage
    duration = sum(result.metrics.cycle_durations)
    tools_used: dict[str, int] = {
        name: tm.call_count for name, tm in result.metrics.tool_metrics.items()
    }
    return cls(
        input_tokens=usage.get("inputTokens", 0),
        output_tokens=usage.get("outputTokens", 0),
        total_tokens=usage.get("totalTokens", 0),
        duration_seconds=duration,
        prompt=prompt,
        response=str(result),
        tools_used=tools_used,
        stop_reason=result.stop_reason,
        **extra,
    )


@dataclass
class MutantJob:
    """Per-mutant inputs bundled for clean parameter passing."""

    spec_content: str
    truth_path: Path
    mutant_path: Path
    mutant_id: str


@dataclass
class AttemptOutcome:
    """Outcome of a single find-fix-validate attempt."""

    finder_response: str
    fix_response: str
    fixed_path: Path
    validation: ValidationResult
    fixed_code: str  # empty if file wasn't written
    finder: LLMCallRecord | None = None
    fixer: FixerCallRecord | None = None


@dataclass
class RetryHistory:
    """Tracks state across retry attempts for a single mutant."""

    original_code: str
    attempts: list[AttemptOutcome] = field(default_factory=list)

    @property
    def latest_code(self) -> str:
        """The most recent circuit code (failed fix or original)."""
        for attempt in reversed(self.attempts):
            if attempt.fixed_code:
                return attempt.fixed_code
        return self.original_code

    @property
    def latest_path(self) -> Path | None:
        """Path to the most recent fixed file, if any."""
        for attempt in reversed(self.attempts):
            if attempt.fixed_code:
                return attempt.fixed_path
        return None

    def add(self, attempt: AttemptOutcome) -> None:
        self.attempts.append(attempt)

    def build_context(self) -> str:
        """Build enriched retry context from all previous attempts."""
        if not self.attempts:
            return ""
        parts = [f"## Original Mutant\n```qasm\n{self.original_code}\n```"]
        for i, attempt in enumerate(self.attempts, 1):
            parts.append(
                f"## Attempt {i}\n"
                f"### Bug Report (Finder)\n"
                f"{attempt.finder_response}\n"
                f"### Fix Applied (Fixer)\n"
                f"{attempt.fix_response}\n"
                f"### Fixed Code\n"
                f"```qasm\n{attempt.fixed_code}\n```\n"
                f"### Validation Result\n"
                f"{attempt.validation.method} "
                f"score={attempt.validation.score:.4f} "
                f"{'PASSED' if attempt.validation.passed else 'FAILED'}\n"
                f"{attempt.validation.details}"
            )
        return "\n\n".join(parts)


class PipelineRunner:
    """Orchestrates the multi-agent bug localization and fixing pipeline.

    Expects an inputs_dir with the structure created by `prepare`:
        <inputs_dir>/
            manifest.json
            <circuit_name>/
                spec.md
                truth.qasm
                mutants/
                    <mutant>.qasm
    """

    def __init__(
        self,
        config: PipelineConfig,
        callbacks: PipelineCallbacks | None = None,
    ):
        self.config = config
        self.callbacks = callbacks or PipelineCallbacks()

    def _get_callback_handler(self):
        """Return the appropriate callback handler for agent streaming output.

        When verbose is enabled (sequential mode only), use the Strands default
        ``PrintingCallbackHandler`` so tokens stream to stdout in real time.
        Otherwise, use the silent ``null_callback_handler`` to suppress output
        (essential in parallel mode where interleaved streaming is unreadable).
        """
        if self.config.verbose:
            return None  # Strands default: PrintingCallbackHandler
        from strands.handlers.callback_handler import null_callback_handler

        return null_callback_handler

    def create_agents(self) -> tuple[AgentWithHooks, AgentWithHooks]:
        """Create a fresh (finder, fixer) agent pair with cutoff hooks."""
        finder_hooks = CutoffHookProvider(
            max_turns=self.config.max_agent_turns,
            timeout_seconds=self.config.agent_timeout_seconds,
        )
        fixer_hooks = CutoffHookProvider(
            max_turns=self.config.max_agent_turns,
            timeout_seconds=self.config.agent_timeout_seconds,
        )
        callback_handler = self._get_callback_handler()
        finder = create_agent(
            "finder",
            self.config.finder_llm,
            strategy=self.config.strategy,
            hooks=[finder_hooks],
            callback_handler=callback_handler,
        )
        fixer = create_agent(
            "fixer",
            self.config.fixer_llm,
            strategy=self.config.strategy,
            hooks=[fixer_hooks],
            callback_handler=callback_handler,
        )
        return AgentWithHooks(finder, finder_hooks), AgentWithHooks(fixer, fixer_hooks)

    def count_jobs(self) -> int:
        """Count total mutant jobs available (respecting limit)."""
        inputs_dir = self.config.inputs_dir
        manifest_path = inputs_dir / "manifest.json"

        if not manifest_path.exists():
            return 0

        with open(manifest_path) as f:
            manifest = json.load(f)

        total = manifest["total_mutants"]
        if self.config.limit is not None:
            total = min(self.config.limit, total)
        return total

    def _load_jobs(self) -> tuple[list[MutantJob], int]:
        """Load manifest and collect mutant jobs. Returns (jobs, total_mutants)."""
        inputs_dir = self.config.inputs_dir
        manifest_path = inputs_dir / "manifest.json"

        if not manifest_path.exists():
            raise FileNotFoundError(
                f"Input manifest not found at {manifest_path}. "
                f"Run 'qbuglm-agent prepare' first to scaffold the inputs directory."
            )

        with open(manifest_path) as f:
            manifest = json.load(f)

        jobs: list[MutantJob] = []
        for circuit_info in manifest["circuits"]:
            circuit_name = circuit_info["name"]
            circuit_dir = inputs_dir / circuit_name

            spec_path = circuit_dir / "spec.md"
            truth_path = circuit_dir / "truth.qasm"
            mutants_dir = circuit_dir / "mutants"

            if not spec_path.exists():
                logger.error(f"spec.md not found in {circuit_dir}, skipping")
                continue
            if not truth_path.exists():
                logger.error(f"truth.qasm not found in {circuit_dir}, skipping")
                continue

            mutant_files = sorted(mutants_dir.glob("*.qasm")) if mutants_dir.exists() else []

            if not mutant_files:
                logger.warning(f"No mutant files found in {mutants_dir}")
                continue

            spec_content = spec_path.read_text()
            for mutant_file in mutant_files:
                jobs.append(MutantJob(spec_content, truth_path, mutant_file, mutant_file.stem))

        # Apply limit if configured
        if self.config.limit is not None and self.config.limit < len(jobs):
            jobs = jobs[: self.config.limit]

        return jobs, manifest["total_mutants"]

    def _build_run_config(self) -> RunParams:
        """Build the run configuration snapshot for the report."""
        return RunParams(
            provider=self.config.finder_llm.provider.value,
            finder_model=self.config.finder_llm.get_model_id(),
            fixer_model=self.config.fixer_llm.get_model_id(),
            temperature=self.config.finder_llm.temperature,
            fixer_temperature=self.config.fixer_llm.temperature,
            max_tokens=self.config.finder_llm.max_tokens,
            max_retries=self.config.max_retries,
            validation=ValidationParams(
                margin_of_error=self.config.margin_of_error,
                fidelity_threshold=self.config.fidelity_threshold,
                shots=self.config.shots,
            ),
            strategy=self.config.strategy.value,
            max_agent_turns=self.config.max_agent_turns,
            agent_timeout_seconds=self.config.agent_timeout_seconds,
            max_mutant_tokens=self.config.max_mutant_tokens,
        )

    def run(self) -> PipelineReport:
        """Run the full pipeline across all circuits in the inputs directory."""
        # Strands event loop uses recursion for tool call cycles; deep agentic
        # loops (especially with ReAct prompts) can exceed the default limit.
        if sys.getrecursionlimit() < 3000:
            sys.setrecursionlimit(3000)

        jobs, total_mutants = self._load_jobs()
        run_config = self._build_run_config()
        t0 = time.monotonic()

        if self.config.max_workers > 1:
            all_results = self.run_parallel(
                jobs, run_config=run_config, total_mutants=total_mutants, t0=t0
            )
        else:
            finder, fixer = self.create_agents()
            all_results: list[MutantResult] = []

            for idx, job in enumerate(jobs):
                self.callbacks.on_mutant_start(job.mutant_id, idx + 1, len(jobs))

                result = self.process_mutant(finder, fixer, job)
                all_results.append(result)

                self.callbacks.on_mutant_done(job.mutant_id, result)
                self.save_intermediate_report(all_results, run_config, total_mutants, t0)

        total_duration = time.monotonic() - t0

        report = PipelineReport.build(
            run_config=run_config,
            inputs_dir=str(self.config.inputs_dir),
            total_mutants=total_mutants,
            mutants=all_results,
            total_duration_seconds=total_duration,
        )

        output_path = self.config.output_dir / "report.json"
        report.save(output_path)
        logger.info(f"Pipeline report saved to {output_path}")

        return report

    def save_intermediate_report(
        self,
        results: list[MutantResult],
        run_config: RunParams,
        total_mutants: int,
        t0: float,
    ) -> None:
        """Save an intermediate report with results so far."""
        elapsed = time.monotonic() - t0
        report = PipelineReport.build(
            run_config=run_config,
            inputs_dir=str(self.config.inputs_dir),
            total_mutants=total_mutants,
            mutants=list(results),
            total_duration_seconds=elapsed,
        )
        output_path = self.config.output_dir / "report.json"
        report.save(output_path)
        logger.debug(f"Intermediate report saved ({len(results)} mutants processed)")

    def run_parallel(
        self,
        jobs: list[MutantJob],
        *,
        run_config: RunParams,
        total_mutants: int,
        t0: float,
    ) -> list[MutantResult]:
        """Run mutants in parallel with per-thread agent instances."""
        num_jobs = len(jobs)
        thread_local = threading.local()
        save_lock = threading.Lock()

        def get_agents():
            """Get or create the per-thread agent pair (with hooks)."""
            if not hasattr(thread_local, "agents"):
                thread_local.agents = self.create_agents()
            return thread_local.agents

        def worker(idx: int, job: MutantJob) -> tuple[int, MutantResult]:
            self.callbacks.on_mutant_start(job.mutant_id, idx + 1, num_jobs)

            finder, fixer = get_agents()
            try:
                result = self.process_mutant(finder, fixer, job)
            except Exception as e:
                logger.error(
                    f"Worker exception for {job.mutant_id}: {e}",
                    exc_info=True,
                )
                result = MutantResult(
                    mutant_id=job.mutant_id,
                    mutant_file=str(job.mutant_path),
                    pipeline_error=str(e),
                    total_attempts=1,
                )
            return idx, result

        # Submit all jobs and collect results preserving order
        results_by_idx: dict[int, MutantResult] = {}

        with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
            futures = {
                executor.submit(worker, idx, job): job.mutant_id for idx, job in enumerate(jobs)
            }

            for future in as_completed(futures):
                idx, result = future.result()
                results_by_idx[idx] = result

                self.callbacks.on_mutant_done(result.mutant_id, result)

                with save_lock:
                    completed = [results_by_idx[i] for i in sorted(results_by_idx)]
                    self.save_intermediate_report(completed, run_config, total_mutants, t0)

        # Return results in original order
        return [results_by_idx[i] for i in range(len(jobs))]

    def process_mutant(
        self,
        finder: AgentWithHooks,
        fixer: AgentWithHooks,
        job: MutantJob,
    ) -> MutantResult:
        """Process a single mutant through the find -> fix -> validate loop."""
        history = RetryHistory(original_code=job.mutant_path.read_text())
        max_attempts = self.config.max_retries + 1
        iterations: list[Attempt] = []
        last_attempt: AttemptOutcome | None = None
        accumulated_tokens = 0
        cutoff_reason: str | None = None

        actual_attempts = 0

        for attempt in range(max_attempts):
            attempt_num = attempt + 1
            logger.info(f"Attempt {attempt_num}/{max_attempts} for {job.mutant_id}")

            self.callbacks.on_attempt_start(job.mutant_id, attempt_num, max_attempts)

            try:
                last_attempt = self.run_attempt(finder, fixer, job, attempt_num, history)
            except Exception as e:
                if is_transient_error(e):
                    logger.warning(
                        "Transient error for %s attempt %d, will retry: %s",
                        job.mutant_id,
                        attempt_num,
                        e,
                    )
                    continue
                actual_attempts += 1
                logger.error(
                    f"Error processing mutant {job.mutant_id}: {e}",
                    exc_info=True,
                )
                return MutantResult(
                    mutant_id=job.mutant_id,
                    mutant_file=str(job.mutant_path),
                    pipeline_error=str(e),
                    total_attempts=actual_attempts,
                    iterations=iterations,
                )

            actual_attempts += 1

            # Build iteration from attempt result
            iteration = Attempt(
                attempt=attempt_num,
                finder=last_attempt.finder,
                fixer=last_attempt.fixer,
                validation=last_attempt.validation,
            )
            iterations.append(iteration)

            if last_attempt.validation.passed:
                logger.info(
                    f"Mutant {job.mutant_id} fixed successfully "
                    f"(attempt {attempt_num}, "
                    f"{last_attempt.validation.method}: "
                    f"{last_attempt.validation.score:.4f})"
                )
                return MutantResult(
                    mutant_id=job.mutant_id,
                    mutant_file=str(job.mutant_path),
                    success=True,
                    total_attempts=actual_attempts,
                    iterations=iterations,
                )

            # Check token budget across all iterations
            if self.config.max_mutant_tokens is not None:
                attempt_tokens = 0
                if last_attempt.finder:
                    attempt_tokens += last_attempt.finder.total_tokens
                if last_attempt.fixer:
                    attempt_tokens += last_attempt.fixer.total_tokens
                accumulated_tokens += attempt_tokens
                if accumulated_tokens >= self.config.max_mutant_tokens:
                    cutoff_reason = "token_budget"
                    logger.warning(
                        f"Token budget exceeded for {job.mutant_id}: "
                        f"{accumulated_tokens:,} >= {self.config.max_mutant_tokens:,}"
                    )
                    break

            # Record failed attempt for retry context
            history.add(last_attempt)

        # All retries exhausted or token budget exceeded
        return MutantResult(
            mutant_id=job.mutant_id,
            mutant_file=str(job.mutant_path),
            success=False,
            total_attempts=actual_attempts,
            iterations=iterations,
            cutoff_reason=cutoff_reason,
        )

    def run_attempt(
        self,
        finder: AgentWithHooks,
        fixer: AgentWithHooks,
        job: MutantJob,
        attempt_num: int,
        history: RetryHistory,
    ) -> AttemptOutcome:
        """Execute one find -> fix -> validate cycle."""
        mutant_code = history.latest_code
        current_mutant_path = history.latest_path or job.mutant_path
        previous_context = history.build_context()

        # Step 1: Find
        finder.hooks.reset_for_call()
        finder_prompt, finder_response, finder_metrics = self.run_finder(
            finder.agent, job.spec_content, mutant_code, previous_context
        )
        if finder_metrics:
            finder_metrics.cutoff_reason = finder.hooks.cutoff_reason
            finder_metrics.turn_count = finder.hooks.turn_count
        self.callbacks.on_finder_done(job.mutant_id, finder_prompt, finder_response)

        # Step 2: Fix
        fixer.hooks.reset_for_call()
        fixed_path = self.config.output_dir / "fixes" / f"{job.mutant_id}_attempt{attempt_num}.qasm"
        fixer_prompt, fix_response, fixer_metrics = self.run_fixer(
            fixer.agent,
            current_mutant_path,
            fixed_path,
            finder_response,
            job.spec_content,
            previous_context,
        )
        if fixer_metrics:
            fixer_metrics.cutoff_reason = fixer.hooks.cutoff_reason
            fixer_metrics.turn_count = fixer.hooks.turn_count
        self.callbacks.on_fixer_done(job.mutant_id, fixer_prompt, fix_response)

        # Step 3: Validate
        if not fixed_path.exists():
            validation = ValidationResult(
                passed=False,
                method="error",
                score=0.0,
                details="Fixed file was not written by the fixer agent.",
            )
            fixed_code = ""
        else:
            validation = validate_circuit(
                source_qasm_path=str(job.truth_path),
                fixed_qasm_path=str(fixed_path),
                margin_of_error=self.config.margin_of_error,
                fidelity_threshold=self.config.fidelity_threshold,
                shots=self.config.shots,
            )
            fixed_code = fixed_path.read_text()

        self.callbacks.on_validation(job.mutant_id, validation)

        # Set fixed_file on fixer metrics
        if fixer_metrics:
            fixer_metrics.fixed_file = str(fixed_path)

        return AttemptOutcome(
            finder_response=finder_response,
            fix_response=fix_response,
            fixed_path=fixed_path,
            validation=validation,
            fixed_code=fixed_code,
            finder=finder_metrics,
            fixer=fixer_metrics,
        )

    def run_finder(
        self,
        finder: Agent,
        spec_content: str,
        mutant_code: str,
        previous_context: str,
    ) -> tuple[str, str, LLMCallRecord | None]:
        """Run the bug finder agent. Returns (prompt, response, metrics)."""
        strategy = self.config.strategy

        prompt_parts = [
            "## Program Specification",
            spec_content,
            "",
            "## Circuit Code",
            "```qasm",
            mutant_code,
            "```",
        ]

        if previous_context:
            retry_template = FINDER_RETRY_TEMPLATES[strategy]
            retry_section = retry_template.format(retry_context=previous_context)
            prompt_parts.extend(["", "## Previous Attempts (ALL FAILED)", retry_section])

        prompt = "\n".join(prompt_parts)
        try:
            result = finder(prompt)
        except MaxTokensReachedException:
            logger.warning("Finder hit max_tokens, using partial response")
            result = AgentResult(
                stop_reason="max_tokens",
                message=finder.messages[-1],
                metrics=finder.event_loop_metrics,
                state={},
            )

        metrics = None
        try:
            metrics = extract_metrics(
                result,
                prompt=prompt,
            )
        except Exception:
            logger.warning("Failed to extract finder metrics", exc_info=True)

        return prompt, str(result), metrics

    def run_fixer(
        self,
        fixer: Agent,
        mutant_path: Path,
        fixed_path: Path,
        finder_response: str,
        spec_content: str,
        previous_context: str,
    ) -> tuple[str, str, FixerCallRecord | None]:
        """Run the bug fixer agent. Returns (prompt, response, metrics)."""
        strategy = self.config.strategy

        prompt_parts = [
            f"Mutated circuit: {mutant_path}",
            f"Write the fixed circuit to: {fixed_path}",
            "",
            "## Program Specification",
            spec_content,
            "",
            "## Bug Report (from finder)",
            finder_response,
        ]

        if previous_context:
            retry_template = FIXER_RETRY_TEMPLATES[strategy]
            retry_section = retry_template.format(retry_context=previous_context)
            prompt_parts.extend(["", "## Previous Attempts (ALL FAILED)", retry_section])

        prompt = "\n".join(prompt_parts)
        try:
            result = fixer(prompt)
        except MaxTokensReachedException:
            logger.warning("Fixer hit max_tokens, using partial response")
            result = AgentResult(
                stop_reason="max_tokens",
                message=fixer.messages[-1],
                metrics=fixer.event_loop_metrics,
                state={},
            )

        metrics = None
        try:
            metrics = extract_metrics(
                result,
                prompt=prompt,
                cls=FixerCallRecord,
            )
        except Exception:
            logger.warning("Failed to extract fixer metrics", exc_info=True)

        return prompt, str(result), metrics
