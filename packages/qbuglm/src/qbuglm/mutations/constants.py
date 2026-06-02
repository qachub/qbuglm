"""Shared gate sets used by multiple mutation strategies."""

# Single-qubit gates (no parameters)
SINGLE_QUBIT_GATES = ("h", "id", "s", "sdg", "sx", "t", "tdg", "x", "y", "z")

# Rotation gates (single-qubit with parameter)
ROTATION_GATES = ("p", "rx", "ry", "rz", "u1", "u2", "u3")

# Two-qubit gates (no parameters)
TWO_QUBIT_GATES = ("cnot", "csx", "cx", "cy", "cz", "dcx", "iswap", "swap")

# Controlled rotation gates (two-qubit with parameter)
CONTROLLED_ROTATION_GATES = ("cp", "crx", "cry", "crz")

# Three-qubit gates
THREE_QUBIT_GATES = ("ccx", "ccz", "cswap", "toffoli")

# Gate arity mapping: category -> number of qubit operands
GATE_ARITY: dict[str, int] = {
    "single_qubit": 1,
    "rotation": 1,
    "two_qubit": 2,
    "controlled_rotation": 2,
    "three_qubit": 3,
}
