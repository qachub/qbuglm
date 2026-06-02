#!/usr/bin/env python3
"""
Generate OpenQASM 3.0 files from MQT Bench benchmarks, with optional specs.json per run.

Usage:
  uv run python dataset/generate.py --algorithms dj ghz bv --qubit-min 3 --qubit-max 6
  uv run python dataset/generate.py --all --qubit-min 4 --qubit-max 5 --output ./dataset
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

from mqt.bench import BenchmarkLevel, get_benchmark
from mqt.bench.benchmarks import get_available_benchmark_names
from qiskit.qasm3 import dumps

# Optional: run circuits to get empirical expected_output (requires qiskit_aer)
try:
    from qiskit import transpile
    from qiskit_aer import AerSimulator

    _SIMULATOR_AVAILABLE = True
except ImportError:
    _SIMULATOR_AVAILABLE = False

# Path to algorithm specs (same directory as this script)
_DATASET_DIR = Path(__file__).resolve().parent
ALGORITHM_SPECS_PATH = _DATASET_DIR / "algorithm_specs.json"

# Benchmarks that only support specific circuit sizes
BENCHMARK_SIZE_OVERRIDES: dict[str, list[int]] = {
    "shor": [18, 42, 58, 74],
    "full_adder": [4, 6, 8],  # num_qubits must be even and >= 4
}


def get_sizes_for_benchmark(
    name: str,
    qubit_min: int,
    qubit_max: int,
) -> list[int]:
    """
    Return list of qubit counts to generate for this benchmark within [qubit_min, qubit_max].
    """
    if name in BENCHMARK_SIZE_OVERRIDES:
        fixed = BENCHMARK_SIZE_OVERRIDES[name]
        return [n for n in fixed if qubit_min <= n <= qubit_max]
    return list(range(qubit_min, qubit_max + 1))


def _resolve_expected_output(
    algorithm: str,
    num_qubits: int,
    expected_output_config: dict,
) -> str:
    """
    Resolve expected_output string from config and num_qubits.
    Config has 'type' and type-specific keys.
    """
    kind = expected_output_config.get("type", "static")
    if kind == "static":
        return expected_output_config.get("text", "")
    if kind == "template":
        text = expected_output_config.get("text", "")
        # DJ and BV measure data qubits only: n-1 bits
        measured_bits = num_qubits - 1
        return text.replace("{measured_bits}", str(measured_bits)).replace("{n}", str(num_qubits))
    if kind == "ghz":
        # Two outcomes: all zeros and all ones, each with given probability
        p = expected_output_config.get("probability", 0.5)
        zeros = "0" * num_qubits
        ones = "1" * num_qubits
        return f"{zeros}: {p}\n{ones}: {p}"
    if kind == "wstate":
        # n outcomes: each weight-1 n-bit string with probability 1/n
        prob = 1.0 / num_qubits
        lines = []
        for i in range(num_qubits):
            bitstring = "0" * i + "1" + "0" * (num_qubits - 1 - i)
            lines.append(f"{bitstring}: {prob:.2f}")
        return "\n".join(lines)
    return expected_output_config.get("text", "")


def _is_structured_spec(raw: dict) -> bool:
    """
    True if the loaded spec has name, description, expected_output (new format).
    """
    return isinstance(raw.get("expected_output"), dict) and "name" in raw


def load_algorithm_specs() -> dict:
    """
    Load algorithm specs from algorithm_specs.json. Returns empty dict if missing or invalid.
    Each value is either a legacy markdown string or a dict with name, description, expected_output.
    """
    if not ALGORITHM_SPECS_PATH.is_file():
        return {}
    try:
        data = json.loads(ALGORITHM_SPECS_PATH.read_text(encoding="utf-8"))
    except OSError, json.JSONDecodeError:
        return {}
    return data


def build_circuit_spec(
    algorithm: str,
    num_qubits: int,
    spec_config: dict,
) -> dict[str, str | int] | None:
    """
    Build structured spec for one circuit: name, description, expected_output, num_qubits.
    Returns None if spec_config is legacy (plain string) or invalid.
    """
    if not _is_structured_spec(spec_config):
        return None
    name = spec_config.get("name", algorithm)
    description = spec_config.get("description", "")
    expected_output_config = spec_config.get("expected_output", {})
    if not isinstance(expected_output_config, dict):
        return None
    expected_output = _resolve_expected_output(algorithm, num_qubits, expected_output_config)
    return {
        "name": name,
        "description": description,
        "expected_output": expected_output,
        "num_qubits": num_qubits,
    }


def generate_qasm3(
    algorithm: str,
    circuit_size: int,
    level: BenchmarkLevel = BenchmarkLevel.ALG,
) -> tuple[str | None, object]:
    """
    Build circuit for the benchmark; return (OpenQASM 3.0 code, QuantumCircuit)
    or (None, None) on failure.
    """
    try:
        qc = get_benchmark(algorithm, level, circuit_size)
        return dumps(qc), qc
    except Exception:
        return None, None


def run_circuit_and_get_counts(qc: object, shots: int = 8192) -> dict[str, int] | None:
    """Run circuit on ideal Aer simulator, return outcome counts.

    Returns bitstring -> count mapping, or None if unavailable.
    """
    if not _SIMULATOR_AVAILABLE:
        return None
    try:
        simulator = AerSimulator()
        qc_transpiled = transpile(qc, simulator)
        job = simulator.run(qc_transpiled, shots=shots)
        result = job.result()
        return dict(result.get_counts())
    except Exception:
        return None


def run_circuit_multiple_and_aggregate(
    qc: object,
    shots: int,
    iterations: int,
) -> dict[str, tuple[float, float]] | None:
    """
    Run circuit `iterations` times; return per-outcome (mean, stdev)
    of fraction, or None if unavailable.
    """
    if not _SIMULATOR_AVAILABLE or iterations < 1:
        return None
    all_counts: list[dict[str, int]] = []
    for _ in range(iterations):
        c = run_circuit_and_get_counts(qc, shots)
        if c is None:
            return None
        all_counts.append(c)
    # All bitstrings that appeared in any run
    all_bitstrings = sorted(set().union(*(c.keys() for c in all_counts)))
    aggregated: dict[str, tuple[float, float]] = {}
    for bitstring in all_bitstrings:
        fractions = [all_counts[i].get(bitstring, 0) / shots for i in range(iterations)]
        mean = statistics.mean(fractions)
        stdev = statistics.stdev(fractions) if len(fractions) > 1 else 0.0
        aggregated[bitstring] = (mean, stdev)
    return aggregated


def format_counts_as_expected_output(counts: dict[str, int], shots: int) -> str:
    """
    Format measurement counts as expected_output lines: bitstring: fraction (sorted by bitstring).
    """
    total = sum(counts.values())
    if total == 0:
        return ""
    lines = []
    for bitstring in sorted(counts.keys()):
        frac = counts[bitstring] / total
        lines.append(f"{bitstring}: {frac:.2f}")
    return "\n".join(lines)


def format_aggregated_as_expected_output(
    aggregated: dict[str, tuple[float, float]],
) -> str:
    """
    Format aggregated (mean, stdev) per outcome as expected_output:
    bitstring: mean +/- stdev (sorted).
    """
    lines = []
    for bitstring in sorted(aggregated.keys()):
        mean, stdev = aggregated[bitstring]
        if stdev > 0:
            lines.append(f"{bitstring}: {mean:.2f} ± {stdev:.2f}")
        else:
            lines.append(f"{bitstring}: {mean:.2f}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate OpenQASM 3.0 files from MQT Bench by algorithm and qubit range.",
    )
    parser.add_argument(
        "--algorithms",
        "-a",
        nargs="+",
        metavar="NAME",
        help="Benchmark algorithm names (e.g. dj ghz bv). Use --all for every available name.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Use all available MQT Bench algorithms.",
    )
    parser.add_argument(
        "--qubit-min",
        type=int,
        default=3,
        metavar="N",
        help="Minimum number of qubits (inclusive). Default: 3",
    )
    parser.add_argument(
        "--qubit-max",
        type=int,
        default=6,
        metavar="N",
        help="Maximum number of qubits (inclusive). Default: 6",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=Path("dataset"),
        metavar="DIR",
        help="Parent output directory (default: dataset). Files go in <output>/<name>/.",
    )
    parser.add_argument(
        "--name",
        "-n",
        metavar="FOLDER",
        default=None,
        help=(
            "Name of the subfolder inside --output for this run"
            " (e.g. small_set). If omitted, auto-generated"
            " (e.g. run_20250221_143022)."
        ),
    )
    parser.add_argument(
        "--level",
        choices=["alg", "indep"],
        default="alg",
        help="MQT Bench level (alg or indep; nativegates/mapped require a target). Default: alg",
    )
    parser.add_argument(
        "--list-algorithms",
        action="store_true",
        help="Print available algorithm names and exit.",
    )
    parser.add_argument(
        "--shots",
        type=int,
        default=8192,
        metavar="N",
        help="Simulation shots per circuit for expected_output "
        "(default 8192). Ignored if --no-simulate.",
    )
    parser.add_argument(
        "--no-simulate",
        action="store_true",
        help="Do not run circuits; use template-based expected_output only.",
    )
    parser.add_argument(
        "--sim-iterations",
        type=int,
        default=10,
        metavar="N",
        help=(
            "Number of simulation runs per circuit to compute"
            " average and deviation (default 10)."
            " Ignored if --no-simulate."
        ),
    )
    parser.add_argument(
        "--no-specs",
        action="store_true",
        help=(
            "Do not generate specs.json; only write QASM files."
            " Specs are only supported for algorithms listed"
            " in algorithm_specs.json."
        ),
    )
    args = parser.parse_args()

    available = get_available_benchmark_names()
    if args.list_algorithms:
        for name in sorted(available):
            print(name)
        return 0

    if args.all:
        algorithms = sorted(available)
    elif args.algorithms:
        invalid = [a for a in args.algorithms if a not in available]
        if invalid:
            print(
                f"Unknown algorithm(s): {invalid}. Use --list-algorithms to see names.",
                file=sys.stderr,
            )
            return 1
        algorithms = args.algorithms
    else:
        parser.error("Provide --algorithms NAME ... or --all")

    if args.qubit_min > args.qubit_max:
        parser.error("--qubit-min must be <= --qubit-max")
    if args.sim_iterations < 1:
        parser.error("--sim-iterations must be >= 1")

    level_map = {
        "alg": BenchmarkLevel.ALG,
        "indep": BenchmarkLevel.INDEP,
    }
    level = level_map[args.level]

    run_name = args.name
    if run_name is None:
        run_name = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    out_dir = args.output / run_name
    out_dir.mkdir(parents=True, exist_ok=True)

    with_specs = not args.no_specs
    algorithm_specs: dict = {}
    if with_specs:
        algorithm_specs = load_algorithm_specs()
        algorithms_with_specs = {
            a for a in algorithm_specs if _is_structured_spec(algorithm_specs[a])
        }
        missing = [a for a in algorithms if a not in algorithms_with_specs]
        if missing:
            print(
                "Note: The following algorithms have no spec in algorithm_specs.json "
                f"and will not appear in specs.json: {', '.join(sorted(missing))}",
                file=sys.stderr,
            )
        if not algorithms_with_specs and algorithms:
            print(
                "Warning: No algorithms with valid specs in algorithm_specs.json; "
                "specs.json will not be written.",
                file=sys.stderr,
            )

    run_specs: dict[str, dict[str, str | int]] = {}
    generated = 0
    skipped = 0
    simulate = with_specs and not args.no_simulate and _SIMULATOR_AVAILABLE
    if with_specs and not args.no_simulate and not _SIMULATOR_AVAILABLE:
        print("Warning: qiskit_aer not available; using template expected_output.", file=sys.stderr)

    for algo in algorithms:
        sizes = get_sizes_for_benchmark(algo, args.qubit_min, args.qubit_max)
        for n in sizes:
            qasm, qc = generate_qasm3(algo, n, level)
            if qasm is None:
                skipped += 1
                print(f"Skip {algo} n={n} (build failed)", file=sys.stderr)
                continue
            circuit_id = f"{algo}_{n}q"
            out_path = out_dir / f"{circuit_id}.qasm"
            out_path.write_text(qasm, encoding="utf-8")
            generated += 1
            print(f"Wrote {out_path}")

            if algo in algorithm_specs:
                spec = build_circuit_spec(algo, n, algorithm_specs[algo])
                if spec is not None:
                    # Keep template text as expected_output_description (from algorithm_specs)
                    spec["expected_output_description"] = spec["expected_output"]
                    if simulate and qc is not None:
                        iterations = max(1, args.sim_iterations)
                        if iterations > 1:
                            aggregated = run_circuit_multiple_and_aggregate(
                                qc, args.shots, iterations
                            )
                            if aggregated is not None:
                                # Use aggregated distribution for expected_output
                                spec["expected_output"] = format_aggregated_as_expected_output(
                                    aggregated
                                )
                                # For Grover, also record the marked state in the description
                                if algo == "grover":
                                    # Marked state = outcome with highest mean fraction
                                    marked_state = max(
                                        aggregated.items(), key=lambda item: item[1][0]
                                    )[0]
                                    spec["description"] += (
                                        f" In this circuit, the dominant measured"
                                        f" outcome is `{marked_state}`."
                                    )
                                # For BV, record the hidden string in the description
                                if algo == "bv":
                                    hidden_string = max(
                                        aggregated.items(), key=lambda item: item[1][0]
                                    )[0]
                                    spec["description"] += (
                                        f" In this circuit, the hidden string"
                                        f" s is `{hidden_string}`."
                                    )
                                # For DJ, record the measured bitstring in the description
                                if algo == "dj":
                                    dj_outcome = max(
                                        aggregated.items(), key=lambda item: item[1][0]
                                    )[0]
                                    spec["description"] += (
                                        f" In this circuit, the expected measured"
                                        f" outcome is `{dj_outcome}`."
                                    )
                        else:
                            counts = run_circuit_and_get_counts(qc, args.shots)
                            if counts is not None:
                                spec["expected_output"] = format_counts_as_expected_output(
                                    counts, args.shots
                                )
                                if algo == "grover":
                                    # Marked state = outcome with highest single-run fraction
                                    total = sum(counts.values())
                                    if total > 0:
                                        marked_state = max(
                                            counts.items(), key=lambda item: item[1]
                                        )[0]
                                        spec["description"] += (
                                            f" In this circuit, the dominant measured outcome "
                                            f"(search register + flag) is `{marked_state}`."
                                        )
                                if algo == "bv":
                                    total = sum(counts.values())
                                    if total > 0:
                                        hidden_string = max(
                                            counts.items(), key=lambda item: item[1]
                                        )[0]
                                        spec["description"] += (
                                            f" In this circuit, the hidden string"
                                            f" s is `{hidden_string}`."
                                        )
                                if algo == "dj":
                                    total = sum(counts.values())
                                    if total > 0:
                                        dj_outcome = max(counts.items(), key=lambda item: item[1])[
                                            0
                                        ]
                                        spec["description"] += (
                                            f" In this circuit, the expected"
                                            f" measured outcome is `{dj_outcome}`."
                                        )
                    run_specs[circuit_id] = spec

    if run_specs:
        specs_path = out_dir / "specs.json"
        specs_path.write_text(
            json.dumps(run_specs, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Wrote {specs_path} ({len(run_specs)} circuit spec(s))", file=sys.stderr)

    print(f"Output directory: {out_dir.resolve()}", file=sys.stderr)
    print(f"Generated {generated} file(s), skipped {skipped}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
