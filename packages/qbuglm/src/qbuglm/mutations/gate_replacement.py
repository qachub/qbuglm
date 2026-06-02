"""Gate replacement mutation — replace gates with semantically different ones."""

import re

from ..utils.regex_patterns import QASMPatterns
from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class GateReplacementMutation(MutationStrategy):
    """
    Replaces gates with different gates acting on the same qubits.

    This changes the quantum logic while preserving the structure.
    Parameters are preserved when possible.

    Example transformations:
        rx(0.5) q[0] -> rz(0.5) q[0]  (rotation on different axis)
        h q[1] -> x q[1]                (different single-qubit gate)
        cx q[0], q[1] -> cz q[0], q[1]  (different two-qubit gate)
    """

    # Gate replacement mappings
    SINGLE_GATE_REPLACEMENTS: dict[str, list[str]] = {
        "h": ["x", "y", "z"],
        "x": ["y", "z", "h"],
        "y": ["x", "z", "h"],
        "z": ["x", "y", "h"],
        "s": ["t", "sdg", "tdg"],
        "t": ["s", "tdg", "sdg"],
        "sdg": ["s", "tdg", "t"],
        "tdg": ["t", "sdg", "s"],
        "sx": ["x", "h", "s"],
        "id": ["x", "z", "h"],
    }

    ROTATION_GATE_REPLACEMENTS: dict[str, list[str]] = {
        "rx": ["ry", "rz"],
        "ry": ["rx", "rz"],
        "rz": ["rx", "ry", "p"],
        "p": ["rz", "rx"],
        "u1": ["p", "rz"],
        "u2": ["u3"],
        "u3": ["u2"],
    }

    TWO_QUBIT_GATE_REPLACEMENTS: dict[str, list[str]] = {
        "cx": ["cy", "cz", "swap", "dcx", "csx", "iswap"],
        "cy": ["cx", "cz", "swap"],
        "cz": ["cx", "cy", "swap"],
        "cnot": ["cz", "cy", "swap"],
        "swap": ["iswap", "dcx", "cx"],
        "iswap": ["swap", "dcx", "cx"],
        "dcx": ["cx", "swap", "csx"],
        "csx": ["cx", "dcx"],
    }

    CONTROLLED_ROTATION_REPLACEMENTS: dict[str, list[str]] = {
        "crx": ["cry", "crz", "cp"],
        "cry": ["crx", "crz", "cp"],
        "crz": ["crx", "cry", "cp"],
        "cp": ["crx", "cry", "crz"],
    }

    THREE_QUBIT_GATE_REPLACEMENTS: dict[str, list[str]] = {
        "ccx": ["cswap"],
        "cswap": ["ccx"],
    }

    # (pattern, replacements_dict, category) — used by find_mutation_sites and apply_mutation
    GATE_CATEGORIES: list[tuple[str, dict[str, list[str]], str]] = [
        (QASMPatterns.SINGLE_GATE, SINGLE_GATE_REPLACEMENTS, "single_qubit"),
        (QASMPatterns.ROTATION_GATE, ROTATION_GATE_REPLACEMENTS, "rotation"),
        (QASMPatterns.TWO_QUBIT_GATE, TWO_QUBIT_GATE_REPLACEMENTS, "two_qubit"),
        (
            QASMPatterns.CONTROLLED_ROTATION_GATE,
            CONTROLLED_ROTATION_REPLACEMENTS,
            "controlled_rotation",
        ),
        (QASMPatterns.THREE_QUBIT_GATE, THREE_QUBIT_GATE_REPLACEMENTS, "three_qubit"),
    ]

    name = "gate_replacement"
    category = "semantic_deviation"
    description = "Gate replacement with semantically different gates"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find all gates that can be replaced with semantically different ones."""
        sites = []
        lines = qasm_code.split("\n")

        for pattern_str, replacements, _category in self.GATE_CATEGORIES:
            pattern = re.compile(pattern_str)
            for line_num, line in enumerate(lines, start=1):
                if self._is_non_gate_line(line):
                    continue

                for match in pattern.finditer(line):
                    gate = match.group(1)
                    if gate in replacements:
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
        """Apply semantic deviation mutation by replacing gate."""
        lines = qasm_code.split("\n")
        original_line = lines[location.line_number - 1]

        for pattern_str, replacements, category in self.GATE_CATEGORIES:
            match = re.search(pattern_str, original_line)
            if not match:
                continue

            gate = match.group(1)
            gate_replacements = replacements.get(gate, [])
            if not gate_replacements:
                continue

            new_gate = self.rand.choice(gate_replacements)

            # Replace only the gate name using match spans (handles any whitespace)
            gate_start, gate_end = match.start(1), match.end(1)
            mutated_line = original_line[:gate_start] + new_gate + original_line[gate_end:]

            if category in ("rotation", "controlled_rotation"):
                parameter = match.group(2)
                description = f"Replaced {gate}({parameter}) with {new_gate}({parameter})"
                metadata = {
                    "original_gate": gate,
                    "replacement_gate": new_gate,
                    "parameter": parameter,
                    "gate_category": category,
                }
            else:
                description = f"Replaced {gate} with {new_gate}"
                metadata = {
                    "original_gate": gate,
                    "replacement_gate": new_gate,
                    "gate_category": category,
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

        raise ValueError(f"Could not identify gate type at line {location.line_number}")
