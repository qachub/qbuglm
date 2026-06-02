"""Tests for gate count validation helpers."""

from qbuglm_agent.core.validator import _compare_gate_counts, _count_gates


def test_count_gates_oneliner():
    """Exercises semicolon splitting, all prefix types, and measurement filtering."""
    qasm = (
        'OPENQASM 3.0; include "stdgates.inc"; bit[4] c; qreg q[5]; '
        "x q[0]; h q[1]; h q[2]; h q[3]; h q[4]; cz q[2], q[0]; cz q[4], q[0]; "
        "h q[1]; h q[2]; h q[3]; h q[4]; "
        "c[0] = measure q[1]; c[1] = measure q[2]; c[2] = measure q[3]; c[3] = measure q[4];"
    )
    assert _count_gates(qasm) == 11


def test_count_gates_skips_comments_and_blank():
    qasm = "OPENQASM 3.0;\n// comment\n\nqubit[1] q;\nh q[0];\n"
    assert _count_gates(qasm) == 1


def test_count_gates_custom_gate_definition():
    """Gate body lines are counted; the definition line and closing brace are not."""
    qasm = (
        "OPENQASM 3.0;\n"
        'include "stdgates.inc";\n'
        "// Define a custom gate for creating a Bell state\n"
        "gate bell q0, q1 {\n"
        "  h q0; cx q0, q1;\n"
        "}\n"
        "qubit[3] q;\n"
        "bit[3] c;\n"
        "bell q[0], q[1];\n"
        "h q[0]; rx(pi/4) q[1]; cx q[1], q[2]; // apply gates\n"
        "qubit[1] anc; bit[1] ac; // ancilla\n"
        "h anc[0];\n"
        "measure q -> c;\n"
    )
    assert _count_gates(qasm) == 7


def test_compare_gate_counts_match():
    source = "OPENQASM 3.0;\nqubit[2] q;\nh q[0];\ncx q[0], q[1];"
    fixed = "OPENQASM 3.0;\nqubit[2] q;\nh q[1];\ncx q[0], q[1];"
    passed, details = _compare_gate_counts(source, fixed)
    assert passed is True
    assert "(match)" in details


def test_compare_gate_counts_mismatch():
    source = "OPENQASM 3.0;\nqubit[2] q;\nh q[0];\ncx q[0], q[1];"
    fixed = "OPENQASM 3.0;\nqubit[2] q;\nh q[0];\nh q[0];\nh q[0];\ncx q[0], q[1];"
    passed, details = _compare_gate_counts(source, fixed)
    assert passed is False
    assert "mismatch" in details
    assert "+2" in details
