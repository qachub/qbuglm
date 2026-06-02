"""Gate removal mutation — remove a gate from the circuit."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class GateRemovalMutation(MutationStrategy):
    """
    Removes a single gate operation from the circuit.

    This creates a semantic deviation by deleting a gate entirely,
    which changes the quantum logic of the circuit.

    Example transformations:
        h q[0]; -> (line removed)
        cx q[0], q[1]; -> (line removed)
    """

    # All gate patterns to consider for removal
    GATE_PATTERNS: list[tuple[str, str]] = [
        (QASMPatterns.SINGLE_GATE, "single_qubit"),
        (QASMPatterns.ROTATION_GATE, "rotation"),
        (QASMPatterns.TWO_QUBIT_GATE, "two_qubit"),
        (QASMPatterns.CONTROLLED_ROTATION_GATE, "controlled_rotation"),
        (QASMPatterns.THREE_QUBIT_GATE, "three_qubit"),
    ]

    name = "gate_removal"
    category = "semantic_deviation"
    description = "Remove a gate from the circuit"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find all gates that can be removed."""
        sites = []
        lines = qasm_code.split("\n")

        for pattern_str, _category in self.GATE_PATTERNS:
            pattern = re.compile(pattern_str)
            for line_num, line in enumerate(lines, start=1):
                if self._is_non_gate_line(line):
                    continue
                for match in pattern.finditer(line):
                    sites.append(
                        MutationLocation(
                            line_number=line_num,
                            original_text=line,
                            start_pos=match.start(),
                            end_pos=match.end(),
                            context=self._get_context(lines, line_num),
                        )
                    )

        return sites

    def apply_mutation(self, qasm_code: str, location: MutationLocation) -> MutationResult:
        """Apply gate removal by deleting the line."""
        lines = qasm_code.split("\n")
        removed_line = lines.pop(location.line_number - 1)

        mutated_code = "\n".join(lines)

        return MutationResult(
            mutated_code=mutated_code,
            mutation_type=self.name,
            location=location,
            description=f"Removed gate: {removed_line.strip()}",
            metadata={
                "removed_line": removed_line.strip(),
            },
        )
