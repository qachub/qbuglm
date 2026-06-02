"""Tests for syntax regression mutation."""

from qbuglm.mutations.syntax_regression import SyntaxRegressionMutation

SAMPLE_QASM = """
OPENQASM 3.0;
include "stdgates.inc";
qubit[5] q;
bit[5] meas;
h q[0];
meas[0] = measure q[0];
"""


class TestSyntaxRegression:
    def setup_method(self):
        self.strategy = SyntaxRegressionMutation()

    def test_find_sites_include(self):
        sites = self.strategy.find_mutation_sites(SAMPLE_QASM)
        assert len(sites) == 1
        assert "stdgates.inc" in sites[0].original_text

    def test_apply_include_replacement(self):
        sites = self.strategy.find_mutation_sites(SAMPLE_QASM)
        result = self.strategy.apply_mutation(SAMPLE_QASM, sites[0])
        assert 'include "qelib1.inc";' in result.mutated_code
        assert 'include "stdgates.inc";' not in result.mutated_code
