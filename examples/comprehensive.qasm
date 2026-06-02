OPENQASM 3.0;
include "stdgates.inc";
qubit[3] q;
bit[3] c;

// Single qubit gates
h q[0];
x q[1];

// Two-qubit gate
cx q[0], q[1];

// Rotation gates
rx(0.5) q[2];
ry(1.0) q[0];

// Measurement
measure q -> c;
