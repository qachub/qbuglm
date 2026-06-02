"""Measurement gate insert mutation — duplicate an existing measurement at a gate line."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class MeasurementGateInsertMutation(MutationStrategy):
    """
    Inserts a copy of an existing measurement statement after a gate line.

    Only operates outside gate definition bodies (measurements inside gate
    definitions are invalid QASM). Requires at least one measurement to
    exist in the circuit — if none exist, no mutation sites are returned.

    Example transformations:
        h q[0]; -> h q[0]; \\n meas[0] = measure q[0];
    """

    # Gate patterns to find insertion points (non-parameterized only)
    GATE_PATTERNS = [
        QASMPatterns.SINGLE_GATE,
        QASMPatterns.TWO_QUBIT_GATE,
        QASMPatterns.THREE_QUBIT_GATE,
    ]

    name = "measurement_gate_insert"
    category = "semantic_deviation"
    description = "Insert a copy of an existing measurement after a gate line"

    def _find_first_measurement(self, qasm_code: str) -> str | None:
        """Find the first measurement line in the circuit (outside gate defs)."""
        lines = qasm_code.split("\n")
        pattern = re.compile(QASMPatterns.MEASURE_STMT)

        in_gate_def = False
        for line in lines:
            stripped = line.strip()
            if re.match(QASMPatterns.GATE_DEF, stripped):
                in_gate_def = True
                continue
            if in_gate_def and stripped == "}":
                in_gate_def = False
                continue
            if in_gate_def:
                continue

            if not stripped or stripped.startswith("//"):
                continue

            code_part = stripped.split("//", 1)[0].rstrip()
            if not code_part:
                continue

            if pattern.search(code_part):
                return stripped

        return None

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find gate lines where a measurement can be inserted after."""
        # Pre-check: at least one measurement must exist
        if self._find_first_measurement(qasm_code) is None:
            return []

        sites = []
        lines = qasm_code.split("\n")

        in_gate_def = False
        for line_num, line in enumerate(lines, start=1):
            stripped = line.strip()

            # Track gate definition scope — skip gate bodies
            if re.match(QASMPatterns.GATE_DEF, stripped):
                in_gate_def = True
                continue
            if in_gate_def and stripped == "}":
                in_gate_def = False
                continue
            if in_gate_def:
                continue

            if self._is_non_gate_line(line):
                continue

            # Check if line contains a gate operation
            for pattern_str in self.GATE_PATTERNS:
                match = re.search(pattern_str, line)
                if match:
                    sites.append(
                        MutationLocation(
                            line_number=line_num,
                            original_text=line,
                            start_pos=match.start(),
                            end_pos=match.end(),
                            context=self._get_context(lines, line_num),
                        )
                    )
                    break  # One site per line

        return sites

    def apply_mutation(self, qasm_code: str, location: MutationLocation) -> MutationResult:
        """Insert a copy of the first measurement after the target gate line."""
        measurement_line = self._find_first_measurement(qasm_code)
        if measurement_line is None:
            raise ValueError("No measurement found in circuit to copy")

        lines = qasm_code.split("\n")
        lines.insert(location.line_number, measurement_line)
        mutated_code = "\n".join(lines)

        return MutationResult(
            mutated_code=mutated_code,
            mutation_type=self.name,
            location=location,
            description=(
                f"Inserted measurement '{measurement_line}' after line {location.line_number}"
            ),
            metadata={
                "inserted_measurement": measurement_line,
                "insertion_after_line": location.line_number,
            },
        )
