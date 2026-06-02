"""Rich-based display callbacks for the pipeline runner."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.rule import Rule

from .core.validator import ValidationResult
from .models.results import MutantResult


@dataclass
class PipelineCallbacks:
    """Callback hooks invoked by the pipeline runner at key points."""

    on_mutant_start: Callable[[str, int, int], None] = field(default=lambda *a: None)
    on_attempt_start: Callable[[str, int, int], None] = field(default=lambda *a: None)
    on_finder_done: Callable[[str, str, str], None] = field(default=lambda *a: None)
    on_fixer_done: Callable[[str, str, str], None] = field(default=lambda *a: None)
    on_validation: Callable[[str, ValidationResult], None] = field(default=lambda *a: None)
    on_mutant_done: Callable[[str, MutantResult], None] = field(default=lambda *a: None)


class PipelineDisplay:
    """Rich-based display that implements PipelineCallbacks."""

    def __init__(self, verbose: bool, console: Console):
        self.verbose = verbose
        self.console = console
        self._progress: Progress | None = None
        self._task_id: Any = None
        self._mutant_tasks: dict[str, Any] = {}
        self._lock = threading.Lock()

    def start(self, total: int) -> None:
        """Start the progress display."""
        self._progress = Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=self.console,
        )
        self._progress.start()
        self._task_id = self._progress.add_task("Progress", total=total)

    def stop(self) -> None:
        """Stop the progress display."""
        if self._progress:
            self._progress.stop()
            self._progress = None

    def on_mutant_start(self, mutant_id: str, current: int, total: int) -> None:
        if self._progress:
            with self._lock:
                task_id = self._progress.add_task(f"{mutant_id}: Starting...", total=None)
                self._mutant_tasks[mutant_id] = task_id

    def on_attempt_start(self, mutant_id: str, attempt: int, max_attempts: int) -> None:
        if self._progress:
            with self._lock:
                if mutant_id in self._mutant_tasks:
                    suffix = f" (attempt {attempt})" if attempt > 1 else ""
                    self._progress.update(
                        self._mutant_tasks[mutant_id],
                        description=f"{mutant_id}: Finding bug...{suffix}",
                    )
        if self.verbose:
            style = "yellow" if attempt > 1 else "dim"
            label = (
                f" Retry {attempt}/{max_attempts} "
                if attempt > 1
                else f" Attempt {attempt}/{max_attempts} "
            )
            self.console.print(Rule(label, style=style))

    def on_finder_done(self, mutant_id: str, prompt: str, response: str) -> None:
        if self._progress:
            with self._lock:
                if mutant_id in self._mutant_tasks:
                    self._progress.update(
                        self._mutant_tasks[mutant_id],
                        description=f"{mutant_id}: Fixing bug...",
                    )
        if self.verbose:
            self.console.print(
                Panel(prompt, title="[cyan]Finder Request[/cyan]", border_style="dim")
            )
            self.console.print(
                Panel(response, title="[cyan]Finder Response[/cyan]", border_style="cyan")
            )

    def on_fixer_done(self, mutant_id: str, prompt: str, response: str) -> None:
        if self._progress:
            with self._lock:
                if mutant_id in self._mutant_tasks:
                    self._progress.update(
                        self._mutant_tasks[mutant_id],
                        description=f"{mutant_id}: Validating...",
                    )
        if self.verbose:
            self.console.print(
                Panel(prompt, title="[magenta]Fixer Request[/magenta]", border_style="dim")
            )
            self.console.print(
                Panel(response, title="[magenta]Fixer Response[/magenta]", border_style="magenta")
            )

    def on_validation(self, mutant_id: str, result: ValidationResult) -> None:
        if self.verbose:
            passed_str = "[green]Yes[/green]" if result.passed else "[red]No[/red]"
            self.console.print(
                f"  [bold]\\[Validator][/bold] Method: {result.method} | "
                f"Score: {result.score:.4f} | Passed: {passed_str}"
            )
            if result.details:
                self.console.print(f"  [bold]\\[Validator][/bold] Details: {result.details}")

    def on_mutant_done(self, mutant_id: str, result: MutantResult) -> None:
        if self._progress and self._task_id is not None:
            with self._lock:
                if mutant_id in self._mutant_tasks:
                    self._progress.remove_task(self._mutant_tasks.pop(mutant_id))
                    self._progress.advance(self._task_id)

        # Get validation info from last iteration
        method = ""
        score = ""
        if result.iterations:
            last_val = result.iterations[-1].validation
            if last_val:
                method = last_val.method
                score = f"{last_val.score:.4f}"

        if result.success:
            self.console.print(
                f"  [green]PASS[/green] {mutant_id} "
                f"(attempt {result.total_attempts}, {method}: {score})"
            )
        elif result.pipeline_error:
            self.console.print(
                f"  [red]ERROR[/red] {mutant_id} "
                f"(attempt {result.total_attempts}: {result.pipeline_error})"
            )
        elif result.cutoff_reason:
            self.console.print(
                f"  [yellow]CUTOFF[/yellow] {mutant_id} "
                f"(attempt {result.total_attempts}: {result.cutoff_reason})"
            )
        else:
            self.console.print(
                f"  [red]FAIL[/red] {mutant_id} "
                f"(attempt {result.total_attempts}, {method}: {score})"
            )

    def as_callbacks(self) -> PipelineCallbacks:
        """Wire this display's methods into a PipelineCallbacks instance."""
        return PipelineCallbacks(
            on_mutant_start=self.on_mutant_start,
            on_attempt_start=self.on_attempt_start,
            on_finder_done=self.on_finder_done,
            on_fixer_done=self.on_fixer_done,
            on_validation=self.on_validation,
            on_mutant_done=self.on_mutant_done,
        )
