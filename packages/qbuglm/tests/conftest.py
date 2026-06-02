"""Shared test fixtures for qbuglm mutation tests."""

import pytest


@pytest.fixture
def basic_bell_qasm():
    """Basic two-qubit bell-state circuit (h + cx)."""
    return """
OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
h q[0];
cx q[0], q[1];
"""


@pytest.fixture
def measurement_qasm():
    """Two-qubit circuit with measurements."""
    return """
OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
bit[2] meas;
h q[0];
cx q[0], q[1];
meas[0] = measure q[0];
meas[1] = measure q[1];
"""


@pytest.fixture
def comment_measure_qasm():
    """Circuit with commented-out measurement."""
    return """
OPENQASM 3.0;
include "stdgates.inc";
qubit[2] q;
bit[2] meas;
h q[0];
// meas[0] = measure q[0];
meas[1] = measure q[1];
"""


@pytest.fixture
def no_measure_qasm():
    """Minimal circuit without measurements."""
    return """
OPENQASM 3.0;
include "stdgates.inc";
qubit[1] q;
h q[0];
"""


@pytest.fixture
def comprehensive_qasm():
    """Circuit with all gate types for contract testing."""
    return """
OPENQASM 3.0;
include "stdgates.inc";
qubit[3] q;
bit[2] meas;
h q[0];
cx q[0], q[1];
rx(pi/4) q[1];
crz(pi/8) q[0], q[1];
p(pi/4) q[2];
meas[0] = measure q[0];
meas[1] = measure q[1];
"""


@pytest.fixture
def multi_statement_qasm():
    """Circuit with multiple statements per line, gate definitions, and comments."""
    return (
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
