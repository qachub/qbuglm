"""Parameter change mutation — toggle the sign of rotation gate parameters."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class ParameterChangeMutation(MutationStrategy):
    """
    Toggles the sign of rotation gate parameters.

    Parameters like `pi/4` become `-pi/4` (prepend `-`).
    Parameters like `-pi/4` become `pi/4` (strip leading `-`).

    Example transformations:
        rx(pi/4) q[0]; -> rx(-pi/4) q[0];
        rz(-pi/8) q[1]; -> rz(pi/8) q[1];
        cp(pi/2) q[0], q[1]; -> cp(-pi/2) q[0], q[1];
    """

    # Patterns for gates with parameters
    GATE_PATTERNS: list[tuple[str, str]] = [
        (QASMPatterns.ROTATION_GATE, "rotation"),
        (QASMPatterns.CONTROLLED_ROTATION_GATE, "controlled_rotation"),
    ]

    name = "parameter_change"
    category = "semantic_deviation"
    description = "Toggle the sign of rotation gate parameters"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find all parameterized gates whose parameters can be sign-toggled."""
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
        """Apply parameter sign toggle."""
        lines = qasm_code.split("\n")
        original_line = lines[location.line_number - 1]

        for pattern_str, _category in self.GATE_PATTERNS:
            match = re.search(pattern_str, original_line)
            if not match:
                continue

            gate = match.group(1)
            old_param = match.group(2)

            # Toggle sign
            stripped = old_param.strip()
            if stripped.startswith("-"):
                new_param = stripped[1:]
            else:
                new_param = f"-{stripped}"

            # Use match spans to replace only the parameter portion
            param_start, param_end = match.start(2), match.end(2)
            mutated_line = original_line[:param_start] + new_param + original_line[param_end:]

            lines[location.line_number - 1] = mutated_line
            mutated_code = "\n".join(lines)

            return MutationResult(
                mutated_code=mutated_code,
                mutation_type=self.name,
                location=location,
                description=f"Changed {gate}({old_param}) to {gate}({new_param})",
                metadata={
                    "gate": gate,
                    "original_parameter": old_param,
                    "mutated_parameter": new_param,
                },
            )

        raise ValueError(f"Could not identify parameterized gate at line {location.line_number}")
