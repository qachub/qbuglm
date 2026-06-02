"""Syntax regression mutation — use QASM 2.0 include in QASM 3.0 code."""

from . import MutationRegistry
from .base import MutationLocation, MutationResult, MutationStrategy


@MutationRegistry.register
class SyntaxRegressionMutation(MutationStrategy):
    """
    Replaces the QASM 3.0 include directive with the QASM 2.0 equivalent.

    This introduces a real parse error: ``stdgates.inc`` is the standard
    library for QASM 3.0, while ``qelib1.inc`` belongs to QASM 2.0 and is
    not recognised by QASM 3.0 parsers.
    """

    QASM3_INCLUDE = 'include "stdgates.inc";'
    QASM2_INCLUDE = 'include "qelib1.inc";'

    name = "syntax_regression"
    category = "deprecated_gates"
    description = "Replace QASM 3.0 include with QASM 2.0 include (qelib1.inc)"

    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """Find include statements that can be replaced."""
        sites = []
        lines = qasm_code.split("\n")

        for line_num, line in enumerate(lines, start=1):
            if self.QASM3_INCLUDE in line:
                sites.append(
                    MutationLocation(
                        line_number=line_num,
                        original_text=line,
                        start_pos=line.find(self.QASM3_INCLUDE),
                        end_pos=line.find(self.QASM3_INCLUDE) + len(self.QASM3_INCLUDE),
                        context=self._get_context(lines, line_num),
                    )
                )

        return sites

    def apply_mutation(self, qasm_code: str, location: MutationLocation) -> MutationResult:
        """Replace the QASM 3.0 include with the QASM 2.0 include."""
        lines = qasm_code.split("\n")
        original_line = lines[location.line_number - 1]

        if self.QASM3_INCLUDE not in original_line:
            raise ValueError(f"Could not identify mutation target at line {location.line_number}")

        mutated_line = original_line.replace(self.QASM3_INCLUDE, self.QASM2_INCLUDE)
        lines[location.line_number - 1] = mutated_line

        return MutationResult(
            mutated_code="\n".join(lines),
            mutation_type=self.name,
            location=location,
            description="Replaced QASM 3 include with QASM 2 include (qelib1.inc)",
            metadata={
                "mutation_type": "include_replacement",
                "original": self.QASM3_INCLUDE,
                "replacement": self.QASM2_INCLUDE,
            },
        )
