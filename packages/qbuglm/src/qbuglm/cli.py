"""CLI interface for QBugLM."""

import logging
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .core.mutator import CircuitMutator, MutationConfig
from .core.parser import QASMParseError, QASMParser
from .models.mutation import MutationManifest
from .mutations import MutationRegistry
from .utils.logging import setup_logging

app = typer.Typer(
    name="qbuglm",
    help="Quantum circuit mutation testing tool for OpenQASM 3.0",
    add_completion=False,
)

console = Console()


@app.command()
def mutate(
    input_file: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        help="Input OpenQASM file (.qasm)",
    ),
    output_dir: Path = typer.Option(
        "./mutants", "--output", "-o", help="Directory for mutated circuits and manifest"
    ),
    strategies: list[str] | None = typer.Option(
        None,
        "--strategy",
        "-s",
        help="Mutation strategies to apply (repeat flag for multiple, "
        "e.g. -s foo -s bar). If none, all are used.",
    ),
    max_per_strategy: int | None = typer.Option(
        None, "--max-per-strategy", help="Maximum mutations per strategy"
    ),
    list_strategies: bool = typer.Option(
        False, "--list-strategies", help="List available mutation strategies and exit"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose logging"),
    seed: int | None = typer.Option(None, "--seed", help="Random seed for reproducible mutations"),
):
    """
    Generate mutations of a quantum circuit.

    Example usage:

        qbuglm mutate circuit.qasm -o ./output -s qubit_index_error

        qbuglm mutate circuit.qasm -s semantic_deviation -v

        qbuglm mutate circuit.qasm -s gate_duplication -s gate_replacement -v
    """
    # Setup logging
    setup_logging(verbose=verbose)

    # List strategies if requested
    if list_strategies:
        console.print("\n[bold]Available mutation strategies:[/bold]\n")

        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("Name", style="green")
        table.add_column("Category", style="yellow")
        table.add_column("Description")

        for name in MutationRegistry.list_strategy_names():
            strategy_class = MutationRegistry.get_strategy(name)
            if strategy_class:
                table.add_row(name, strategy_class.category, strategy_class.description)

        console.print(table)
        console.print()
        raise typer.Exit()

    # Validate input file extension
    if input_file.suffix not in [".qasm", ".qasm3"]:
        console.print(
            "[red]Error:[/red] Input file must have .qasm or .qasm3 extension",
            err=True,
        )
        raise typer.Exit(code=1)

    # Parse QASM file
    parser = QASMParser()
    try:
        qasm_code = parser.read_file(input_file)
        parser.validate(qasm_code)

        version = parser.extract_version(qasm_code)
        if verbose and version:
            console.print(f"[dim]Detected OpenQASM version: {version}[/dim]")

    except QASMParseError as e:
        console.print(f"[red]Error reading QASM file:[/red] {e}", err=True)
        raise typer.Exit(code=1)

    # Validate and resolve strategies (supports both strategy names and category names)
    if strategies:
        try:
            MutationRegistry.resolve_names(strategies)
        except ValueError as e:
            console.print(f"[red]Error:[/red] {e}", err=True)
            console.print(
                "[yellow]Use --list-strategies to see available options[/yellow]",
                err=True,
            )
            raise typer.Exit(code=1)

    # Create config — pass raw names; create_strategies() resolves categories
    config = MutationConfig(
        output_dir=output_dir,
        strategies=strategies,
        max_mutations_per_strategy=max_per_strategy,
        seed=seed,
    )

    # Generate mutations
    console.print(f"\n[bold]Generating mutations for {input_file.name}...[/bold]\n")

    mutator = CircuitMutator(config)

    try:
        manifest = mutator.mutate_circuit(qasm_code=qasm_code, circuit_name=input_file.stem)

        # Save manifest
        manifest_path = output_dir / "manifest.json"
        manifest.save(str(manifest_path))

        # Display summary
        console.print(f"[green]✓[/green] Generated {manifest.total_mutants} mutants")
        console.print(f"[green]✓[/green] Output directory: {output_dir}")
        console.print(f"[green]✓[/green] Manifest: {manifest_path}")

        if verbose:
            console.print("\n[bold]Mutation breakdown:[/bold]")
            for strategy in manifest.strategies_applied:
                count = sum(1 for m in manifest.mutants if m.strategy == strategy)
                console.print(f"  • {strategy}: {count} mutants")

        console.print()

    except Exception as e:
        console.print(f"[red]Error during mutation:[/red] {e}", err=True)
        if verbose:
            logging.exception("Detailed error information:")
        raise typer.Exit(code=1)


@app.command()
def info(manifest_file: Path = typer.Argument(..., exists=True, help="Path to manifest.json")):
    """Display information about generated mutations."""
    try:
        manifest = MutationManifest.load(manifest_file)

        console.print("\n[bold]Mutation Manifest Information[/bold]\n")
        console.print(f"Original Circuit: [cyan]{manifest.original_circuit}[/cyan]")
        console.print(f"Total Mutants: [green]{manifest.total_mutants}[/green]")
        console.print(f"Timestamp: [dim]{manifest.timestamp}[/dim]")

        console.print("\n[bold]Strategies Applied:[/bold]\n")

        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("Strategy", style="green")
        table.add_column("Count", justify="right", style="yellow")

        for strategy in manifest.strategies_applied:
            count = sum(1 for m in manifest.mutants if m.strategy == strategy)
            table.add_row(strategy, str(count))

        console.print(table)
        console.print()

    except Exception as e:
        console.print(f"[red]Error reading manifest:[/red] {e}", err=True)
        raise typer.Exit(code=1)


@app.command()
def version():
    """Show version information."""
    console.print(f"qbuglm version [green]{__version__}[/green]")


def main():
    """Entry point for CLI."""
    app()


if __name__ == "__main__":
    main()
