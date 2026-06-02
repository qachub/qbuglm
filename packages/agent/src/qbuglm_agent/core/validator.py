"""Circuit validation via Qiskit Aer simulation."""

import logging
from dataclasses import dataclass

from qiskit import QiskitError, qasm3, transpile
from qiskit.quantum_info import Statevector, state_fidelity
from qiskit_aer import AerSimulator

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of circuit validation comparison."""

    passed: bool
    method: str  # "distribution", "fidelity", "parse_error", "simulation_error", or "error"
    score: float
    details: str
    gate_count_passed: bool | None = None
    gate_count_details: str | None = None


_NON_GATE_PREFIXES = ("//", "OPENQASM", "include", "qubit", "bit", "qreg", "creg", "}", "gate ")


def _count_gates(qasm_text: str) -> int:
    """Count gate operations in a QASM program, handling multiple statements per line."""
    count = 0
    for line in qasm_text.splitlines():
        code_part = line.split("//", 1)[0]
        for stmt in code_part.split(";"):
            stripped = stmt.strip()
            if not stripped:
                continue
            if stripped.startswith(_NON_GATE_PREFIXES):
                continue
            if "measure" in stripped:
                continue
            count += 1
    return count


def _compare_gate_counts(source_qasm: str, fixed_qasm: str) -> tuple[bool, str]:
    """Compare gate counts between source and fixed QASM programs."""
    source_count = _count_gates(source_qasm)
    fixed_count = _count_gates(fixed_qasm)
    passed = source_count == fixed_count
    details = (
        f"Gate count: source={source_count}, fixed={fixed_count} "
        f"{'(match)' if passed else f'(mismatch, diff={fixed_count - source_count:+d})'}"
    )
    return passed, details


def _has_measurements(circuit) -> bool:
    """Check if a quantum circuit contains measurement operations."""
    for instruction in circuit.data:
        if instruction.operation.name == "measure":
            return True
    return False


def _compare_distributions(
    source_counts: dict, fixed_counts: dict, shots: int, margin_of_error: float
) -> ValidationResult:
    """Compare measurement probability distributions using Total Variation distance.

    Total Variation (TV) is defined as:
        TV(P, Q) = (1/2) * sum_k |P(k) - Q(k)|

    This is symmetric, bounded in [0, 1], and compares the full distribution.
    """
    all_keys = set(source_counts.keys()) | set(fixed_counts.keys())
    max_deviation = 0.0  # L∞, kept for diagnostics
    deviations = {}
    l1 = 0.0

    for key in all_keys:
        p_source = source_counts.get(key, 0) / shots
        p_fixed = fixed_counts.get(key, 0) / shots
        dev = abs(p_source - p_fixed)
        deviations[key] = dev
        max_deviation = max(max_deviation, dev)
        l1 += dev

    tv = l1 / 2.0
    passed = tv <= margin_of_error
    details_parts = [
        f"{k}: |{source_counts.get(k, 0) / shots:.4f} - "
        f"{fixed_counts.get(k, 0) / shots:.4f}| = {d:.4f}"
        for k, d in sorted(deviations.items())
    ]
    details = (
        f"Distribution comparison (TV, margin={margin_of_error}):\n"
        + "\n".join(details_parts)
        + f"\nTotal variation: {tv:.4f} {'<=' if passed else '>'} {margin_of_error}"
        + f"\nMax deviation (L∞): {max_deviation:.4f}"
    )

    return ValidationResult(
        passed=passed,
        method="distribution",
        score=tv,
        details=details,
    )


def _compare_statevectors(sv_source, sv_fixed, threshold: float) -> ValidationResult:
    """Compare quantum states via fidelity."""
    fid = state_fidelity(sv_source, sv_fixed)
    passed = fid >= threshold
    details = f"State fidelity: {fid:.6f} {'>=' if passed else '<'} {threshold}"

    return ValidationResult(
        passed=passed,
        method="fidelity",
        score=fid,
        details=details,
    )


def validate_circuit(
    source_qasm_path: str,
    fixed_qasm_path: str,
    margin_of_error: float,
    fidelity_threshold: float,
    shots: int,
) -> ValidationResult:
    """Validate a fixed circuit against the source truth circuit.

    Compares simulation outputs of both circuits:
    - Measurement circuits: compare probability distributions via Total Variation (TV)
    - Non-measurement circuits: compare statevectors via fidelity score
    """
    from pathlib import Path

    if shots < 1:
        return ValidationResult(
            passed=False,
            method="error",
            score=0.0,
            details=f"Invalid shots value: {shots} (must be >= 1)",
        )

    source_qasm = Path(source_qasm_path).read_text()
    fixed_qasm = Path(fixed_qasm_path).read_text()

    try:
        source_circuit = qasm3.loads(source_qasm)
        fixed_circuit = qasm3.loads(fixed_qasm)
    except Exception as e:
        return ValidationResult(
            passed=False,
            method="parse_error",
            score=0.0,
            details=f"Failed to parse QASM: {e}",
        )

    simulator = AerSimulator()
    # Transpile code
    transpile_source = transpile(source_circuit, simulator)
    transpile_fixed = transpile(fixed_circuit, simulator)

    try:
        if _has_measurements(transpile_source):
            logger.info("Detected measurement circuit — comparing distributions")
            source_job = simulator.run(transpile_source, shots=shots)
            fixed_job = simulator.run(transpile_fixed, shots=shots)
            source_counts = source_job.result().get_counts()
            fixed_counts = fixed_job.result().get_counts()
            result = _compare_distributions(source_counts, fixed_counts, shots, margin_of_error)
        else:
            logger.info("Non-measurement circuit — comparing statevectors")

            # Add save_statevector instruction for statevector simulation
            source_sv_circuit = transpile_source.copy()
            source_sv_circuit.save_statevector()
            fixed_sv_circuit = transpile_fixed.copy()
            fixed_sv_circuit.save_statevector()

            source_result = simulator.run(source_sv_circuit).result()
            fixed_result = simulator.run(fixed_sv_circuit).result()

            sv_source = Statevector(source_result.get_statevector())
            sv_fixed = Statevector(fixed_result.get_statevector())

            result = _compare_statevectors(sv_source, sv_fixed, fidelity_threshold)
    except QiskitError as e:
        return ValidationResult(
            passed=False,
            method="simulation_error",
            score=0.0,
            details=f"Simulation failed: {e}",
        )

    gc_passed, gc_details = _compare_gate_counts(source_qasm, fixed_qasm)
    result.gate_count_passed = gc_passed
    result.gate_count_details = gc_details
    if not gc_passed:
        result.passed = False
        result.details += f"\n{gc_details}"

    return result
