"""Gate duplication mutation — duplicate involutory gate insertion."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class GateDuplicationMutation(MutationStrategy):
    """
    Inserts a PAIR of duplicate involutory gates to test error accumulation.

    Only targets involutory gates where G×G=I (e.g. h, x, y, z, cx).
    By inserting a PAIR of duplicates, they cancel each other out,
    preserving the original circuit logic while adding error accumulation
    from the extra gate operations on quantum hardware.

    Rotation gates (rx, ry, rz, etc.) are NOT duplicated because
    applying them twice doubles the rotation angle (e.g. rx(π/4)×2 = rx(π/2) ≠ I).

    Example transformations:
        h q[0]; -> h q[0]; h q[0]; h q[0];
        cx q[0], q[1]; -> cx q[0], q[1]; cx q[0], q[1]; cx q[0], q[1];
    """

    INVOLUTORY_SINGLE_GATES = {"x", "y", "z", "h"}
    INVOLUTORY_TWO_QUBIT_GATES = {"cx"}

    name = "gate_duplication"
    category = "overuse_misuse"
    description = "Duplicate involutory gate insertion (tests error accumulation)"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find all involutory gates that can be duplicated."""
        sites = []

        patterns = [
            (re.compile(QASMPatterns.SINGLE_GATE), self.INVOLUTORY_SINGLE_GATES),
            (re.compile(QASMPatterns.TWO_QUBIT_GATE), self.INVOLUTORY_TWO_QUBIT_GATES),
        ]

        lines = qasm_code.split("\n")
        for line_num, line in enumerate(lines, start=1):
            if self._is_non_gate_line(line):
                continue

            for pattern, allowed_gates in patterns:
                for match in pattern.finditer(line):
                    gate_name = match.group(1)
                    if gate_name not in allowed_gates:
                        continue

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
        """Apply gate duplication mutation by inserting a pair of duplicate gates."""
        lines = qasm_code.split("\n")
        original_line = lines[location.line_number - 1]

        # Extract the gate operation (everything up to the semicolon)
        gate_match = re.search(r"^\s*([^;]+);", original_line)

        if not gate_match:
            raise ValueError(f"Could not extract gate operation at line {location.line_number}")

        gate_operation = gate_match.group(1)

        # Create mutated code with a PAIR of duplicate gates
        # Insert TWO duplicates (they cancel: G × G = I), preserving logic but adding noise
        lines.insert(location.line_number, f"{gate_operation};")
        lines.insert(location.line_number + 1, f"{gate_operation};")

        mutated_code = "\n".join(lines)

        # Determine gate type for metadata
        gate_name = gate_operation.split()[0].split("(")[0]

        return MutationResult(
            mutated_code=mutated_code,
            mutation_type=self.name,
            location=location,
            description=f"Inserted pair of duplicate gates: {gate_operation} (total: 3 instances)",
            metadata={
                "original_gate": gate_operation,
                "gate_name": gate_name,
                "duplication_count": 3,  # Original + 2 duplicates
            },
        )
