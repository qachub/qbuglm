"""Tests for gate removal mutation."""

from qbuglm.mutations.gate_removal import GateRemovalMutation


class TestGateRemoval:
    def setup_method(self):
        self.strategy = GateRemovalMutation()

    def test_apply_mutation_removes_line(self, basic_bell_qasm):
        sites = self.strategy.find_mutation_sites(basic_bell_qasm)
        h_site = [s for s in sites if "h q[0]" in s.original_text][0]
        result = self.strategy.apply_mutation(basic_bell_qasm, h_site)
        assert "h q[0]" not in result.mutated_code
        # Other lines preserved
        assert "cx q[0], q[1]" in result.mutated_code
