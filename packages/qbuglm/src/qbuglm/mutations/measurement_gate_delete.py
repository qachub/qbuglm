"""Measurement gate delete mutation — remove a measurement statement from the circuit."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class MeasurementGateDeleteMutation(MutationStrategy):
    """
    Removes a measurement statement from the circuit.

    Measurement statements are only found outside gate definition bodies
    (measurements inside gate definitions are invalid QASM).

    Example transformations:
        meas[0] = measure q[0]; -> (line removed)
        measure q[0] -> c[0];   -> (line removed)
    """

    name = "measurement_gate_delete"
    category = "semantic_deviation"
    description = "Remove a measurement statement from the circuit"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find all measurement statements outside gate definition bodies."""
        sites = []
        lines = qasm_code.split("\n")
        pattern = re.compile(QASMPatterns.MEASURE_STMT)

        in_gate_def = False
        for line_num, line in enumerate(lines, start=1):
            stripped = line.strip()

            # Track gate definition scope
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

            if pattern.search(stripped.split("//", 1)[0]):
                sites.append(
                    MutationLocation(
                        line_number=line_num,
                        original_text=line,
                        start_pos=0,
                        end_pos=len(line),
                        context=self._get_context(lines, line_num),
                    )
                )

        return sites

    def apply_mutation(self, qasm_code: str, location: MutationLocation) -> MutationResult:
        """Apply measurement deletion by removing the line."""
        lines = qasm_code.split("\n")
        removed_line = lines.pop(location.line_number - 1)

        mutated_code = "\n".join(lines)

        return MutationResult(
            mutated_code=mutated_code,
            mutation_type=self.name,
            location=location,
            description=f"Removed measurement: {removed_line.strip()}",
            metadata={
                "removed_line": removed_line.strip(),
            },
        )
