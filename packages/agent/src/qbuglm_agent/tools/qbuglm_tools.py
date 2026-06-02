"""Tools for interacting with the QBugLM mutation testing package.

These tools are optional and NOT used in the default pipeline. They allow an
agent to generate mutants or inspect manifests on-the-fly, but the standard
workflow uses the CLI ``qbuglm mutate`` command and ``qbuglm-agent prepare`` instead.
"""

from pathlib import Path

from qbuglm.core.mutator import CircuitMutator, MutationConfig
from qbuglm.core.parser import QASMParser
from qbuglm.models.mutation import MutationManifest
from qbuglm.mutations import MutationRegistry
from strands import tool


@tool
def generate_mutants(
    input_file: str,
    output_dir: str,
    strategies: str = "",
    max_per_strategy: int = 0,
) -> str:
    """Generate mutants from a QASM circuit file using QBugLM.

    Args:
        input_file: Path to the source .qasm file.
        output_dir: Directory where mutant files and manifest will be saved.
        strategies: Comma-separated list of strategies to use. Empty for all.
        max_per_strategy: Maximum mutations per strategy. 0 for unlimited.

    Returns:
        Summary of generated mutants and path to manifest.
    """
    parser = QASMParser()
    qasm_code = parser.read_file(input_file)
    parser.validate(qasm_code)

    strategy_list = [s.strip() for s in strategies.split(",") if s.strip()] if strategies else []

    if strategy_list:
        try:
            MutationRegistry.resolve_names(strategy_list)
        except ValueError as e:
            return str(e)

    circuit_name = Path(input_file).stem

    config = MutationConfig(
        output_dir=Path(output_dir),
        strategies=strategy_list or None,
        max_mutations_per_strategy=max_per_strategy if max_per_strategy > 0 else None,
    )

    mutator = CircuitMutator(config)
    manifest = mutator.mutate_circuit(qasm_code, circuit_name)

    manifest_path = Path(output_dir) / "manifest.json"
    manifest.save(manifest_path)

    return (
        f"Generated {manifest.total_mutants} mutants using strategies: "
        f"{', '.join(manifest.strategies_applied)}\n"
        f"Manifest saved to: {manifest_path}"
    )


@tool
def read_manifest(manifest_path: str) -> str:
    """Read and summarize a mutation manifest file.

    Args:
        manifest_path: Path to the manifest.json file.

    Returns:
        Summary of the manifest contents including mutant details.
    """
    manifest = MutationManifest.load(manifest_path)

    lines = [
        f"Circuit: {manifest.original_circuit}",
        f"Total mutants: {manifest.total_mutants}",
        f"Strategies: {', '.join(manifest.strategies_applied)}",
        f"Timestamp: {manifest.timestamp}",
        "",
        "Mutants:",
    ]

    for m in manifest.mutants:
        lines.append(f"  - {m.id}: {m.filename} ({m.strategy}) — {m.description}")

    return "\n".join(lines)
