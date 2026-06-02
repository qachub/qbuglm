"""Aggregation and I/O models for pipeline reports."""

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any

from ..core.validator import ValidationResult
from .results import (
    Attempt,
    FixerCallRecord,
    LLMCallRecord,
    MutantResult,
    RunParams,
    ValidationParams,
)


@dataclass
class TokenUsage:
    """Token counts for a category."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


@dataclass
class ValidationFailures:
    """Counts of validation failures by method."""

    parse_error: int = 0
    simulation_error: int = 0
    distribution: int = 0
    fidelity: int = 0
    error: int = 0
    gate_count: int = 0


@dataclass
class Summary:
    """Aggregated summary statistics."""

    successful_fixes: int = 0
    failed_fixes: int = 0
    pipeline_errors: int = 0
    cutoffs: int = 0
    validation_failures: ValidationFailures = field(default_factory=ValidationFailures)
    total_attempts: int = 0
    success_rate: float = 0.0
    avg_attempts_per_mutant: float = 0.0
    tokens: dict[str, TokenUsage] = field(default_factory=dict)
    avg_tokens_per_mutant: float = 0.0
    avg_duration_per_mutant_seconds: float = 0.0


@dataclass
class PipelineReport:
    """Complete report of an agent pipeline run."""

    run_config: RunParams
    inputs_dir: str
    total_mutants: int
    processed: int
    timestamp: str
    total_duration_seconds: float
    summary: Summary
    mutants: list[MutantResult] = field(default_factory=list)

    @classmethod
    def build(
        cls,
        *,
        run_config: RunParams,
        inputs_dir: str,
        total_mutants: int,
        mutants: list[MutantResult],
        total_duration_seconds: float,
        timestamp: str | None = None,
    ) -> PipelineReport:
        """Build a report with auto-computed summary."""
        processed = len(mutants)
        summary = cls._compute_summary(mutants, processed, total_duration_seconds)
        return cls(
            run_config=run_config,
            inputs_dir=inputs_dir,
            total_mutants=total_mutants,
            processed=processed,
            timestamp=timestamp or datetime.now().isoformat(),
            total_duration_seconds=round(total_duration_seconds, 1),
            summary=summary,
            mutants=mutants,
        )

    @staticmethod
    def _compute_summary(
        mutants: list[MutantResult],
        processed: int,
        total_duration: float,
    ) -> Summary:
        successful = sum(1 for m in mutants if m.success)
        pipeline_errors = sum(1 for m in mutants if m.pipeline_error is not None)
        cutoffs = sum(1 for m in mutants if m.cutoff_reason is not None)
        failed = processed - successful - pipeline_errors - cutoffs

        total_attempts = sum(m.total_attempts for m in mutants)

        # Token aggregation
        finder_tokens = TokenUsage()
        fixer_tokens = TokenUsage()

        # Validation failure breakdown — count the LAST iteration's validation for failed mutants
        failure_counts = {f.name: 0 for f in fields(ValidationFailures)}

        for m in mutants:
            for it in m.iterations:
                if it.finder:
                    finder_tokens.input_tokens += it.finder.input_tokens
                    finder_tokens.output_tokens += it.finder.output_tokens
                    finder_tokens.total_tokens += it.finder.total_tokens
                if it.fixer:
                    fixer_tokens.input_tokens += it.fixer.input_tokens
                    fixer_tokens.output_tokens += it.fixer.output_tokens
                    fixer_tokens.total_tokens += it.fixer.total_tokens

            if not m.success and not m.pipeline_error and m.iterations:
                last_val = m.iterations[-1].validation
                if last_val and last_val.gate_count_passed is False:
                    failure_counts["gate_count"] += 1
                elif last_val and last_val.method in failure_counts:
                    failure_counts[last_val.method] += 1

        vf = ValidationFailures(**failure_counts)

        total_tok = TokenUsage(
            input_tokens=finder_tokens.input_tokens + fixer_tokens.input_tokens,
            output_tokens=finder_tokens.output_tokens + fixer_tokens.output_tokens,
            total_tokens=finder_tokens.total_tokens + fixer_tokens.total_tokens,
        )

        return Summary(
            successful_fixes=successful,
            failed_fixes=failed,
            pipeline_errors=pipeline_errors,
            cutoffs=cutoffs,
            validation_failures=vf,
            total_attempts=total_attempts,
            success_rate=round(successful / processed, 2) if processed > 0 else 0.0,
            avg_attempts_per_mutant=round(total_attempts / processed, 2) if processed > 0 else 0.0,
            tokens={
                "finder": finder_tokens,
                "fixer": fixer_tokens,
                "total": total_tok,
            },
            avg_tokens_per_mutant=(
                round(total_tok.total_tokens / processed, 1) if processed > 0 else 0.0
            ),
            avg_duration_per_mutant_seconds=(
                round(total_duration / processed, 2) if processed > 0 else 0.0
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(self.to_json())
            Path(tmp_path).replace(path)
        except BaseException:
            Path(tmp_path).unlink(missing_ok=True)
            raise

    @classmethod
    def load(cls, path: str | Path) -> PipelineReport:
        with open(path) as f:
            data = json.load(f)

        # Parse run_config
        rc_data = data["run_config"]
        val_data = rc_data.pop("validation")
        run_config = RunParams(**rc_data, validation=ValidationParams(**val_data))

        # Parse summary
        sum_data = data["summary"]
        vf_data = sum_data.pop("validation_failures")
        tokens_data = sum_data.pop("tokens")
        tokens = {k: TokenUsage(**v) for k, v in tokens_data.items()}
        summary = Summary(
            **sum_data,
            validation_failures=ValidationFailures(**vf_data),
            tokens=tokens,
        )

        # Parse mutants
        mutants = []
        for m_data in data["mutants"]:
            iterations_data = m_data.pop("iterations", [])
            iterations = []
            for it_data in iterations_data:
                finder_data = it_data.pop("finder", None)
                fixer_data = it_data.pop("fixer", None)
                val_data = it_data.pop("validation", None)
                iterations.append(
                    Attempt(
                        attempt=it_data["attempt"],
                        finder=LLMCallRecord(**finder_data) if finder_data else None,
                        fixer=FixerCallRecord(**fixer_data) if fixer_data else None,
                        validation=ValidationResult(**val_data) if val_data else None,
                    )
                )
            mutants.append(MutantResult(**m_data, iterations=iterations))

        return cls(
            run_config=run_config,
            inputs_dir=data["inputs_dir"],
            total_mutants=data["total_mutants"],
            processed=data["processed"],
            timestamp=data["timestamp"],
            total_duration_seconds=data["total_duration_seconds"],
            summary=summary,
            mutants=mutants,
        )
