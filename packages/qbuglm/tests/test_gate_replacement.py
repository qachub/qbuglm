"""Tests for gate replacement mutation — validates replacement mappings and operand preservation."""

import random

from qbuglm.mutations.gate_replacement import GateReplacementMutation

SAMPLE_QASM = """
OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
h q[0];
cx q[0], q[1];
rx(pi/4) q[1];
"""


class TestGateReplacement:
    def setup_method(self):
        self.strategy = GateReplacementMutation(rand=random.Random(42))

    def test_single_gate_replacement_indexed(self):
        """h q[0]; replaced with a gate from SINGLE_GATE_REPLACEMENTS['h'], operands preserved."""
        sites = self.strategy.find_mutation_sites(SAMPLE_QASM)
        h_sites = [s for s in sites if "h q[0]" in s.original_text]
        assert len(h_sites) > 0

        result = self.strategy.apply_mutation(SAMPLE_QASM, h_sites[0])
        mutated_line = result.mutated_code.split("\n")[h_sites[0].line_number - 1]
        gate_name = mutated_line.strip().split()[0]
        assert gate_name in GateReplacementMutation.SINGLE_GATE_REPLACEMENTS["h"]
        assert "q[0]" in mutated_line

    def test_two_qubit_gate_replacement(self):
        """cx replaced with gate from TWO_QUBIT_GATE_REPLACEMENTS['cx'], both operands preserved."""
        sites = self.strategy.find_mutation_sites(SAMPLE_QASM)
        cx_sites = [s for s in sites if "cx q[0]" in s.original_text]
        assert len(cx_sites) > 0

        result = self.strategy.apply_mutation(SAMPLE_QASM, cx_sites[0])
        mutated_line = result.mutated_code.split("\n")[cx_sites[0].line_number - 1]
        gate_name = mutated_line.strip().split()[0]
        assert gate_name in GateReplacementMutation.TWO_QUBIT_GATE_REPLACEMENTS["cx"]
        assert "q[0]" in mutated_line
        assert "q[1]" in mutated_line

    def test_rotation_gate_replacement(self):
        """rx(pi/4) replaced with gate from ROTATION_GATE_REPLACEMENTS['rx']."""
        sites = self.strategy.find_mutation_sites(SAMPLE_QASM)
        rx_sites = [s for s in sites if "rx(pi/4)" in s.original_text]
        assert len(rx_sites) > 0

        result = self.strategy.apply_mutation(SAMPLE_QASM, rx_sites[0])
        mutated_line = result.mutated_code.split("\n")[rx_sites[0].line_number - 1]
        assert "pi/4" in mutated_line
        gate_name = mutated_line.strip().split("(")[0]
        assert gate_name in GateReplacementMutation.ROTATION_GATE_REPLACEMENTS["rx"]
