"""Tests for gate insertion mutation."""

import random

from qbuglm.mutations.gate_insert import GateInsertMutation


class TestGateInsert:
    def setup_method(self):
        self.strategy = GateInsertMutation(rand=random.Random(42))

    def test_inserted_gate_is_from_single_qubit_pool(self, basic_bell_qasm):
        """Inserted gate after h q[0] must be from SINGLE_QUBIT_GATES, not 'h'."""
        from qbuglm.mutations.constants import SINGLE_QUBIT_GATES

        sites = self.strategy.find_mutation_sites(basic_bell_qasm)
        h_site = [s for s in sites if "h q[0]" in s.original_text][0]
        result = self.strategy.apply_mutation(basic_bell_qasm, h_site)
        inserted_line = result.mutated_code.split("\n")[h_site.line_number]
        gate_name = inserted_line.strip().split()[0]
        assert gate_name in SINGLE_QUBIT_GATES
        assert gate_name != "h"
        assert "q[0]" in inserted_line

    def test_inserted_gate_is_from_two_qubit_pool(self, basic_bell_qasm):
        """Inserted gate after cx must be from TWO_QUBIT_GATES, not 'cx'."""
        from qbuglm.mutations.constants import TWO_QUBIT_GATES

        sites = self.strategy.find_mutation_sites(basic_bell_qasm)
        cx_site = [s for s in sites if "cx q[0]" in s.original_text][0]
        result = self.strategy.apply_mutation(basic_bell_qasm, cx_site)
        inserted_line = result.mutated_code.split("\n")[cx_site.line_number]
        gate_name = inserted_line.strip().split()[0]
        assert gate_name in TWO_QUBIT_GATES
        assert gate_name != "cx"
        assert "q[0]" in inserted_line
        assert "q[1]" in inserted_line
