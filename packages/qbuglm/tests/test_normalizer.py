"""Tests for QASM normalizer."""

from qbuglm.core.parser import normalize_qasm
from qbuglm.mutations.gate_duplication import GateDuplicationMutation


class TestNormalizeQasm:
    """Unit tests for normalize_qasm()."""

    def test_rotation_gates_on_one_line(self):
        """Parenthesized params must not confuse the semicolon splitter."""
        code = "rx(pi/4) q[0]; rz(pi/2) q[1];"
        result = normalize_qasm(code)
        lines = result.split("\n")
        assert lines[0] == "rx(pi/4) q[0];"
        assert lines[1] == "rz(pi/2) q[1];"

    def test_complex_circuit(self, multi_statement_qasm):
        """End-to-end: gate defs, comments, multi-statement lines, declarations."""
        result = normalize_qasm(multi_statement_qasm)
        lines = result.split("\n")

        # Idempotent
        assert normalize_qasm(result) == result

        # Gate def header with brace stays intact
        assert "gate bell q0, q1 {" in lines

        # Gate def body is split
        assert any(ln.strip() == "h q0;" for ln in lines)
        assert any(ln.strip() == "cx q0, q1;" for ln in lines)

        # Multi-statement gate line is split into 3 separate lines
        assert "h q[0];" in lines
        assert "rx(pi/4) q[1];" in lines
        # Last statement on that line gets the comment
        assert any("cx q[1], q[2];" in ln and "// apply gates" in ln for ln in lines)

        # Multi-statement declaration line is split
        assert any("qubit[1] anc;" in ln for ln in lines)
        assert any("bit[1] ac;" in ln and "// ancilla" in ln for ln in lines)

        # Single-statement lines pass through
        assert "bell q[0], q[1];" in lines
        assert "h anc[0];" in lines
        assert "measure q -> c;" in lines


class TestNormalizeWithStrategies:
    """Integration: the original motivating bug — duplicate mutants on packed lines."""

    def test_gate_duplication_distinct_mutants(self):
        """gate_duplication on 'h q[0]; cx q[0], q[1];' must find 2 distinct sites."""
        code = (
            "OPENQASM 3.0;\n"
            'include "stdgates.inc";\n'
            "qubit[2] q;\n"
            "h q[0]; cx q[0], q[1];"
        )
        normalized = normalize_qasm(code)
        strategy = GateDuplicationMutation()
        sites = strategy.find_mutation_sites(normalized)

        assert len(sites) == 2
        mutants = [strategy.apply_mutation(normalized, site) for site in sites]
        assert mutants[0].mutated_code != mutants[1].mutated_code
