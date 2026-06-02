"""Qubit index error mutation — control gates with identical qubit indices."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class QubitIndexErrorMutation(MutationStrategy):
    """
    Makes control gates use identical indices.

    Example transformations:
        cx q[3], q[4] -> cx q[3], q[3]
        swap q[0], q[1] -> swap q[0], q[0]

    This creates logic errors as gates cannot properly operate when
    control and target are the same qubit.
    """

    name = "qubit_index_error"
    category = "structural_error"
    description = "Control gates with identical qubit indices"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find all two-qubit gates that can be mutated."""
        sites = []

        # Pattern for two-qubit gates
        pattern = re.compile(QASMPatterns.TWO_QUBIT_GATE)

        lines = qasm_code.split("\n")
        for line_num, line in enumerate(lines, start=1):
            if self._is_non_gate_line(line):
                continue
            for match in pattern.finditer(line):
                gate, reg1, qubit1, reg2, qubit2 = match.groups()

                if qubit1 is None and qubit2 is None:
                    # Bare identifiers (e.g. cx _gate_q_1, _gate_q_4)
                    # Only mutate if the two registers are different
                    if reg1 != reg2:
                        sites.append(
                            MutationLocation(
                                line_number=line_num,
                                original_text=line,
                                start_pos=match.start(),
                                end_pos=match.end(),
                                context=self._get_context(lines, line_num),
                            )
                        )
                elif reg1 == reg2 and qubit1 != qubit2:
                    # Indexed identifiers (e.g. cx q[0], q[1])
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
        """Apply structural error mutation."""
        lines = qasm_code.split("\n")
        original_line = lines[location.line_number - 1]

        # Extract gate information
        pattern = re.compile(QASMPatterns.TWO_QUBIT_GATE)
        match = pattern.search(original_line)

        if not match:
            raise ValueError(f"Could not find two-qubit gate at line {location.line_number}")

        gate, reg1, qubit1, reg2, qubit2 = match.groups()

        has_comma = "," in match.group(0)
        sep = ", " if has_comma else " "

        if qubit1 is None and qubit2 is None:
            # Bare identifiers — replace second operand with first
            mutated_line = pattern.sub(rf"{gate} {reg1}{sep}{reg1};", original_line)
            description = f"Changed {gate} {reg1}, {reg2} to {gate} {reg1}, {reg1}"
            metadata = {
                "original_gate": match.group(0),
                "gate_type": gate,
                "original_operands": [reg1, reg2],
                "mutated_operands": [reg1, reg1],
            }
        else:
            # Indexed identifiers — replace second index with first
            mutated_line = pattern.sub(
                rf"{gate} {reg1}[{qubit1}]{sep}{reg2}[{qubit1}];", original_line
            )
            description = (
                f"Changed {gate} {reg1}[{qubit1}], {reg2}[{qubit2}]"
                f" to {gate} {reg1}[{qubit1}], {reg2}[{qubit1}]"
            )
            metadata = {
                "original_gate": match.group(0),
                "gate_type": gate,
                "register": reg1,
                "original_qubits": [qubit1, qubit2],
                "mutated_qubits": [qubit1, qubit1],
            }

        lines[location.line_number - 1] = mutated_line
        mutated_code = "\n".join(lines)

        return MutationResult(
            mutated_code=mutated_code,
            mutation_type=self.name,
            location=location,
            description=description,
            metadata=metadata,
        )
