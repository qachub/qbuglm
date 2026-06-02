"""Tests for measurement gate delete mutation."""

from qbuglm.mutations.measurement_gate_delete import MeasurementGateDeleteMutation

GATE_DEF_QASM = """\
OPENQASM 3.0;
include "stdgates.inc";
gate mygate _a {
  h _a;
}
qubit[1] q;
bit[1] c;
mygate q[0];
c[0] = measure q[0];
"""


class TestMeasurementGateDelete:
    def setup_method(self):
        self.strategy = MeasurementGateDeleteMutation()

    def test_apply_removes_measurement(self, measurement_qasm):
        sites = self.strategy.find_mutation_sites(measurement_qasm)
        result = self.strategy.apply_mutation(measurement_qasm, sites[0])
        lines = result.mutated_code.split("\n")
        assert len(lines) == len(measurement_qasm.split("\n")) - 1
        # First measurement removed, second still present
        assert "meas[1] = measure q[1]" in result.mutated_code

    def test_find_sites_skips_gate_body(self):
        sites = self.strategy.find_mutation_sites(GATE_DEF_QASM)
        assert len(sites) == 1
        assert "measure" in sites[0].original_text
