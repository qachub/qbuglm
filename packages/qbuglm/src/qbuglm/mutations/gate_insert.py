"""Gate insertion mutation — insert a random same-arity gate after an existing gate."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy
from .constants import (
    SINGLE_QUBIT_GATES,
    THREE_QUBIT_GATES,
    TWO_QUBIT_GATES,
)


@MutationRegistry.register
class GateInsertMutation(MutationStrategy):
    """
    Inserts a random gate of the same arity after an existing gate line.

    Only non-parameterized gates are inserted to avoid generating invalid parameters.
    The inserted gate operates on the same qubits as the target line.

    Example transformations:
        h q[0]; -> h q[0]; \\n z q[0];
        cx q[0], q[1]; -> cx q[0], q[1]; \\n cz q[0], q[1];
    """

    # (pattern, gate_pool, category)
    GATE_PATTERNS: list[tuple[str, tuple[str, ...], str]] = [
        (QASMPatterns.SINGLE_GATE, SINGLE_QUBIT_GATES, "single_qubit"),
        (QASMPatterns.TWO_QUBIT_GATE, TWO_QUBIT_GATES, "two_qubit"),
        (QASMPatterns.THREE_QUBIT_GATE, THREE_QUBIT_GATES, "three_qubit"),
    ]

    name = "gate_insert"
    category = "semantic_deviation"
    description = "Insert a random same-arity gate after an existing gate"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find all gate lines where an insertion can follow."""
        sites = []
        lines = qasm_code.split("\n")

        for pattern_str, _pool, _category in self.GATE_PATTERNS:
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
        """Insert a random same-arity gate after the matched line."""
        lines = qasm_code.split("\n")
        original_line = lines[location.line_number - 1]

        for pattern_str, pool, category in self.GATE_PATTERNS:
            match = re.search(pattern_str, original_line)
            if not match:
                continue

            gate = match.group(1)

            # Pick a random gate from the pool (excluding the original to ensure mutation)
            candidates = [g for g in pool if g != gate]
            if not candidates:
                continue
            new_gate = self.rand.choice(candidates)

            # Build the new gate line reusing the qubit operands from the match
            # Extract the operand portion (everything after the gate name up to semicolon)
            full_match = match.group(0)
            # The operand part is everything after the gate name and optional space
            operand_part = full_match[len(gate) :].rstrip(";")
            leading_ws = original_line[: match.start()]
            new_line = f"{leading_ws}{new_gate}{operand_part};"

            # Insert after the current line
            lines.insert(location.line_number, new_line)
            mutated_code = "\n".join(lines)

            return MutationResult(
                mutated_code=mutated_code,
                mutation_type=self.name,
                location=location,
                description=f"Inserted {new_gate} after {gate} (category: {category})",
                metadata={
                    "original_gate": gate,
                    "inserted_gate": new_gate,
                    "gate_category": category,
                },
            )

        raise ValueError(f"Could not identify gate at line {location.line_number}")
