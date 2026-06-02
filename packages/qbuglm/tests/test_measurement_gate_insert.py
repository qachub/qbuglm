"""Tests for measurement gate insert mutation."""

from qbuglm.mutations.measurement_gate_insert import MeasurementGateInsertMutation

GATE_DEF_QASM = """
OPENQASM 3.0;
include "stdgates.inc";
gate mygate _a, _b {
  h _a;
  cx _a, _b;
}
qubit[2] q;
bit[1] c;
h q[0];
c[0] = measure q[0];
"""


class TestMeasurementGateInsert:
    def setup_method(self):
        self.strategy = MeasurementGateInsertMutation()

    def test_apply_inserts_measurement(self, measurement_qasm):
        sites = self.strategy.find_mutation_sites(measurement_qasm)
        h_site = [s for s in sites if "h q[0]" in s.original_text][0]
        result = self.strategy.apply_mutation(measurement_qasm, h_site)
        lines = result.mutated_code.split("\n")
        assert len(lines) == len(measurement_qasm.split("\n")) + 1
        # The inserted line should be an exact copy of the first measurement
        inserted = lines[h_site.line_number]
        assert "meas[0] = measure q[0];" in inserted.strip()

    def test_find_sites_skips_gate_body(self):
        sites = self.strategy.find_mutation_sites(GATE_DEF_QASM)
        # Only h q[0]; outside gate def should be found, not h _a; or cx _a, _b; inside
        for site in sites:
            assert "_a" not in site.original_text
            assert "_b" not in site.original_text

    def test_apply_fails_without_measurement(self, measurement_qasm, no_measure_qasm):
        """If somehow called with no measurements, apply should raise."""
        import pytest

        sites = self.strategy.find_mutation_sites(measurement_qasm)
        with pytest.raises(ValueError):
            self.strategy.apply_mutation(no_measure_qasm, sites[0])
