"""Tests for qubit index error mutation — including bare identifier fix."""

from qbuglm.mutations.qubit_index_error import QubitIndexErrorMutation

INDEXED_QASM = """
OPENQASM 3.0;
include "stdgates.inc";
qubit[3] q;
cx q[0], q[1];
cx q[1], q[2];
"""

COMMENT_QASM = """
OPENQASM 3.0;
include "stdgates.inc";
qubit[3] q;
// cx q[0], q[1];
cx q[1], q[2];
"""

BARE_IDENT_QASM = """
OPENQASM 3.0;
include "stdgates.inc";
gate mygate _a, _b {
  cx _a, _b;
}
qubit[2] q;
mygate q[0], q[1];
"""


class TestQubitIndexError:
    def setup_method(self):
        self.strategy = QubitIndexErrorMutation()

    def test_apply_mutation_indexed(self):
        sites = self.strategy.find_mutation_sites(INDEXED_QASM)
        result = self.strategy.apply_mutation(INDEXED_QASM, sites[0])
        assert "q[0], q[0];" in result.mutated_code

    def test_find_sites_skips_comments(self):
        sites = self.strategy.find_mutation_sites(COMMENT_QASM)
        assert len(sites) == 1
        assert "q[1], q[2]" in sites[0].original_text

    def test_apply_mutation_bare_identifiers(self):
        sites = self.strategy.find_mutation_sites(BARE_IDENT_QASM)
        result = self.strategy.apply_mutation(BARE_IDENT_QASM, sites[0])
        # Second operand should become same as first
        assert "cx _a, _a;" in result.mutated_code
        # Should NOT produce indexed syntax like _a[None]
        assert "[None]" not in result.mutated_code
