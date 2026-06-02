"""CLI interface for QBugLM Agent."""

import logging
import time
from dataclasses import fields
from datetime import datetime
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table

from . import __version__
from .config import (
    DEFAULT_AGENT_TIMEOUT_SECONDS,
    DEFAULT_FIDELITY_THRESHOLD,
    DEFAULT_MARGIN_OF_ERROR,
    DEFAULT_MAX_AGENT_TURNS,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MAX_TOKENS,
    DEFAULT_SHOTS,
    LLMConfig,
    LLMProvider,
    PipelineConfig,
    PrepareConfig,
    PromptStrategy,
)
from .models.report import ValidationFailures

app = typer.Typer(
    name="qbuglm-agent",
    help="Multi-agent quantum bug localization and fixing pipeline",
    add_completion=False,
)

console = Console()


@app.command()
def prepare(
    mutants: Path = typer.Argument(
        ..., exists=True, help="Directory containing QBugLM mutants + manifest"
    ),
    specs: Path | None = typer.Option(
        None, "--specs", exists=True, help="JSON file with pre-written specs per circuit"
    ),
    output: Path = typer.Option("./inputs", "--output", "-o", help="Output directory for inputs"),
):
    """Scaffold input folders for the agent pipeline.

    Creates a structured input directory from QBugLM mutants.
    Each circuit gets a subfolder with spec.md (for you to fill in), truth.qasm
    (the correct circuit), and a mutants/ directory.
    """
    load_dotenv()

    config = PrepareConfig(
        mutants_dir=mutants,
        output_dir=output,
        specs_file=specs,
    )

    console.print(f"[bold]QBugLM Agent — Prepare[/bold] v{__version__}")
    console.print(f"Mutants: {config.mutants_dir}")
    console.print(f"Output: {config.output_dir}")
    if specs:
        console.print(f"Specs: {specs}")
    console.print()

    from .core.prepare import prepare_inputs

    result_dir = prepare_inputs(
        mutants_dir=config.mutants_dir,
        output_dir=config.output_dir,
        specs_file=config.specs_file,
    )

    console.print(f"[green]Input directory prepared at:[/green] {result_dir}")
    console.print(
        "\n[yellow]Next steps:[/yellow]\n"
        "  1. Edit each spec.md to describe the circuit's intended behavior\n"
        "  2. Run: qbuglm-agent run <inputs_dir> -o ./results"
    )


@app.command()
def run(
    inputs_dir: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        dir_okay=True,
        help="Prepared inputs directory (from 'prepare' command)",
    ),
    output: Path = typer.Option("./agent_output", "--output", "-o", help="Output directory"),
    margin_of_error: float = typer.Option(
        DEFAULT_MARGIN_OF_ERROR,
        "--margin-of-error",
        help="Tolerance for measurement distribution comparison",
    ),
    fidelity_threshold: float = typer.Option(
        DEFAULT_FIDELITY_THRESHOLD,
        "--fidelity-threshold",
        help="Minimum fidelity score for statevector comparison",
    ),
    shots: int = typer.Option(
        DEFAULT_SHOTS, "--shots", help="Number of simulator shots for measurement circuits"
    ),
    provider: LLMProvider = typer.Option(
        LLMProvider.BEDROCK, "--provider", "-p", help="LLM provider"
    ),
    model: str | None = typer.Option(None, "--model", help="Model ID for both agents"),
    finder_model: str | None = typer.Option(
        None, "--finder-model", help="Override model for Bug Finder agent"
    ),
    fixer_model: str | None = typer.Option(
        None, "--fixer-model", help="Override model for Bug Fixer agent"
    ),
    max_retries: int = typer.Option(
        DEFAULT_MAX_RETRIES, "--max-retries", help="Feedback loop retry limit"
    ),
    limit: int | None = typer.Option(
        None, "--limit", "-k", help="Process only the first k mutants (smoke test)"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show detailed agent I/O"),
    max_workers: int = typer.Option(
        1, "--max-workers", "-j", min=1, help="Number of parallel workers (threads)"
    ),
    strategy: PromptStrategy = typer.Option(
        PromptStrategy.STRUCTURED, "--strategy", "-s", help="Prompting strategy"
    ),
    max_agent_turns: int | None = typer.Option(
        DEFAULT_MAX_AGENT_TURNS,
        "--max-agent-turns",
        help="Max tool-calling turns per agent call (None=unlimited)",
    ),
    agent_timeout: float | None = typer.Option(
        DEFAULT_AGENT_TIMEOUT_SECONDS,
        "--agent-timeout",
        help="Wall-clock timeout per agent call in seconds",
    ),
    max_mutant_tokens: int | None = typer.Option(
        None,
        "--max-mutant-tokens",
        help="Total token budget per mutant (unlimited by default)",
    ),
    max_tokens: int | None = typer.Option(
        DEFAULT_MAX_TOKENS,
        "--max-tokens",
        help="Max output tokens per LLM call",
    ),
    no_stream: bool = typer.Option(
        False,
        "--no-stream",
        help="Disable streaming (required for models that don't support streaming with tool use)",
    ),
):
    """Run the multi-agent bug localization and fixing pipeline."""
    load_dotenv()

    # Verbose output is incompatible with parallel execution
    if max_workers > 1 and verbose:
        console.print(
            "[yellow]Warning:[/yellow] --verbose is disabled in parallel mode "
            "(interleaved output is unreadable)"
        )
        verbose = False

    # Create a timestamped subdirectory for this run
    run_dir = output / datetime.now().strftime("%Y%m%d_%H%M%S")

    # Ensure run_dir exists before opening the log file
    run_dir.mkdir(parents=True, exist_ok=True)

    # Always write DEBUG-level logs to a file; keep console at WARNING only.
    from rich.logging import RichHandler

    file_handler = logging.FileHandler(run_dir / "pipeline.log")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))

    rich_handler = RichHandler(console=console, show_time=True, show_path=False)
    rich_handler.setLevel(logging.WARNING)

    logging.basicConfig(
        level=logging.DEBUG,
        handlers=[file_handler, rich_handler],
        force=True,
    )

    # Compute read_timeout from agent_timeout with a 25% buffer for HTTP overhead
    read_timeout = int(agent_timeout * 1.25) if agent_timeout else None

    finder_llm = LLMConfig(
        provider=provider,
        model_id=finder_model or model,
        agent_role="finder",
        temperature=0.0,
        max_tokens=max_tokens,
        read_timeout=read_timeout,
        streaming=not no_stream,
    )
    fixer_llm = LLMConfig(
        provider=provider,
        model_id=fixer_model or model,
        agent_role="fixer",
        temperature=0.0,
        max_tokens=max_tokens,
        read_timeout=read_timeout,
        streaming=not no_stream,
    )

    config = PipelineConfig(
        finder_llm=finder_llm,
        fixer_llm=fixer_llm,
        inputs_dir=inputs_dir,
        output_dir=run_dir,
        max_retries=max_retries,
        margin_of_error=margin_of_error,
        fidelity_threshold=fidelity_threshold,
        shots=shots,
        limit=limit,
        max_workers=max_workers,
        strategy=strategy,
        max_agent_turns=max_agent_turns,
        agent_timeout_seconds=agent_timeout,
        max_mutant_tokens=max_mutant_tokens,
        verbose=verbose,
    )

    console.print(f"[bold]QBugLM Agent Pipeline[/bold] v{__version__}")
    console.print(f"Inputs: {inputs_dir}")
    console.print(f"Output: {run_dir}")
    console.print(f"Provider: {provider.value}")
    console.print(f"Finder: {finder_llm.get_model_id()}")
    console.print(f"Fixer: {fixer_llm.get_model_id()}")
    console.print(f"Strategy: {strategy.value}")
    console.print(f"Max Tokens: {max_tokens}")
    console.print(f"Max Mutant Tokens: {max_mutant_tokens or 'unlimited'}")
    console.print(f"Streaming: {'disabled' if no_stream else 'enabled'}")
    if limit is not None:
        console.print(f"Limit: first {limit} mutant(s)")
    if max_workers > 1:
        console.print(f"Workers: {max_workers} (parallel)")
    console.print()

    from .core.runner import PipelineRunner
    from .display import PipelineDisplay

    display = PipelineDisplay(verbose=verbose, console=console)
    callbacks = display.as_callbacks()
    runner = PipelineRunner(config, callbacks=callbacks)

    total = runner.count_jobs()
    display.start(total)
    t0 = time.monotonic()
    try:
        report = runner.run()
    finally:
        display.stop()
    elapsed = time.monotonic() - t0

    console.print()
    _print_summary(report, show_model_config=False, elapsed=elapsed)

    report_path = run_dir / "report.json"
    console.print(f"\nReport saved to: {report_path}")
    console.print(
        f"View full report: uv run --package qbuglm-agent qbuglm-agent report {report_path}"
    )


@app.command()
def report(
    report_path: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        help="Path to report.json file",
    ),
):
    """Display results from a previous pipeline run."""
    from .models.report import PipelineReport

    data = PipelineReport.load(report_path)
    _print_summary(data)

    console.print("\n[bold]Detailed Results:[/bold]\n")
    for i, m in enumerate(data.mutants):
        if i > 0:
            console.print(Rule())
        status = "[green]PASS[/green]" if m.success else "[red]FAIL[/red]"
        console.print(f"  {status} {m.mutant_id} (attempts: {m.total_attempts})")
        if m.pipeline_error:
            console.print(f"       [red]Error: {m.pipeline_error}[/red]")
        if m.cutoff_reason:
            console.print(f"       [yellow]Cutoff: {m.cutoff_reason}[/yellow]")
        for it in m.iterations:
            console.print(f"\n    [bold]Attempt {it.attempt}[/bold]")
            if it.validation:
                v = it.validation
                passed_str = "[green]PASS[/green]" if v.passed else "[red]FAIL[/red]"
                console.print(f"       Validation: {v.method} score={v.score:.4f} {passed_str}")
            if it.finder:
                console.print(Panel(it.finder.response, title="Finder Response", expand=False))
            if it.fixer:
                console.print(Panel(it.fixer.response, title="Fixer Response", expand=False))


@app.command()
def version():
    """Show version information."""
    console.print(f"qbuglm-agent v{__version__}")


def _format_elapsed(seconds: float) -> str:
    """Format elapsed seconds as M:SS or H:MM:SS."""
    total = int(seconds)
    h, remainder = divmod(total, 3600)
    m, s = divmod(remainder, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _print_summary(report, *, show_model_config: bool = True, elapsed: float | None = None):
    """Print a summary table for a pipeline report."""

    s = report.summary
    rc = report.run_config

    table = Table(title="Pipeline Summary")
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")

    if show_model_config:
        table.add_row("Provider", rc.provider)
        table.add_row("Finder Model", rc.finder_model)
        table.add_row("Fixer Model", rc.fixer_model)
    table.add_row("Strategy", rc.strategy)

    table.add_row("Total Mutants", str(report.total_mutants))
    table.add_row("Processed", str(report.processed))
    table.add_row("Successful Fixes", f"[green]{s.successful_fixes}[/green]")
    table.add_row("Failed Fixes", f"[red]{s.failed_fixes}[/red]")
    table.add_row("Pipeline Errors", f"[yellow]{s.pipeline_errors}[/yellow]")
    if s.cutoffs > 0:
        table.add_row("Cutoffs", f"[yellow]{s.cutoffs}[/yellow]")
    table.add_row("Total Attempts", str(s.total_attempts))

    if report.processed > 0:
        table.add_row("Avg Attempts", f"{s.avg_attempts_per_mutant:.1f}")

    table.add_row("Success Rate", f"{s.success_rate:.1%}")

    # Validation failure breakdown
    vf = s.validation_failures
    vf_parts = []
    failure_methods = [f.name for f in fields(ValidationFailures)]
    for method in failure_methods:
        count = getattr(vf, method)
        if count > 0:
            vf_parts.append(f"{method}: {count}")
    if vf_parts:
        table.add_row("Validation Failures", ", ".join(vf_parts))

    # Token summary
    if "total" in s.tokens:
        tok = s.tokens["total"]
        table.add_row("Total Tokens", f"{tok.total_tokens:,}")
        if "finder" in s.tokens and "fixer" in s.tokens:
            ft = s.tokens["finder"]
            xt = s.tokens["fixer"]
            table.add_row("  Finder Tokens", f"{ft.total_tokens:,}")
            table.add_row("  Fixer Tokens", f"{xt.total_tokens:,}")
        if report.processed > 0:
            table.add_row("Avg Tokens/Mutant", f"{s.avg_tokens_per_mutant:,.0f}")

    # Duration
    duration = elapsed if elapsed is not None else report.total_duration_seconds
    table.add_row("Elapsed Time", _format_elapsed(duration))
    if report.processed > 0:
        table.add_row("Avg Time/Mutant", f"{s.avg_duration_per_mutant_seconds:.1f}s")

    console.print(table)


def main():
    app()
