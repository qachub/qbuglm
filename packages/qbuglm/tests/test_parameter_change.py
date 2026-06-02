"""Tests for parameter change mutation."""

from qbuglm.mutations.parameter_change import ParameterChangeMutation

SAMPLE_QASM = """
OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
rx(pi/4) q[0];
rz(-pi/8) q[1];
crz(pi/8) q[0], q[1];
"""


class TestParameterChange:
    def setup_method(self):
        self.strategy = ParameterChangeMutation()

    def test_positive_to_negative(self):
        sites = self.strategy.find_mutation_sites(SAMPLE_QASM)
        rx_site = [s for s in sites if "rx(pi/4)" in s.original_text][0]
        result = self.strategy.apply_mutation(SAMPLE_QASM, rx_site)
        assert "rx(-pi/4)" in result.mutated_code

    def test_negative_to_positive(self):
        sites = self.strategy.find_mutation_sites(SAMPLE_QASM)
        rz_site = [s for s in sites if "rz(-pi/8)" in s.original_text][0]
        result = self.strategy.apply_mutation(SAMPLE_QASM, rz_site)
        assert "rz(pi/8)" in result.mutated_code
