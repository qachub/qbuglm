"""
Common regex patterns for parsing OpenQASM 3.0.

This module provides compiled regex patterns for matching various QASM constructs.
"""


class QASMPatterns:
    """Collection of regex patterns for QASM parsing."""

    # Version declaration
    VERSION = r"OPENQASM\s+(\d+\.\d+);"

    # Include statements
    INCLUDE = r'include\s+"([^"]+)";'

    # Qubit declarations
    QUBIT_DECL = r"qubit\[(\d+)\]\s+(\w+);"

    # Classical bit declarations
    BIT_DECL = r"\bbit\[(\d+)\]\s+(\w+);"

    # Single qubit gates (no parameters) — index is optional for bare identifiers
    SINGLE_GATE = r"\b(h|x|y|z|s|t|sdg|tdg|sx|id)\s+(\w+)(?:\[(\d+)\])?;"

    # Single qubit gates with rotation parameter — index is optional
    ROTATION_GATE = r"\b(rx|ry|rz|p|u1|u2|u3)\s*\(\s*([^)]+)\s*\)\s+(\w+)(?:\[(\d+)\])?;"

    # Two qubit gates — index is optional for bare identifiers
    TWO_QUBIT_GATE = (
        r"\b(cx|cy|cz|cnot|swap|iswap|dcx|csx)\s+(\w+)(?:\[(\d+)\])?\s*,?\s*(\w+)(?:\[(\d+)\])?;"
    )

    # Three qubit gates — index is optional for bare identifiers
    THREE_QUBIT_GATE = (
        r"\b(ccx|ccz|toffoli|cswap)\s+"
        r"(\w+)(?:\[(\d+)\])?\s*,?\s*(\w+)(?:\[(\d+)\])?\s*,?\s*(\w+)(?:\[(\d+)\])?;"
    )

    # Controlled rotation gates (two-qubit with parameter) — index is optional
    CONTROLLED_ROTATION_GATE = (
        r"\b(crx|cry|crz|cp)\s*\(\s*([^)]+)\s*\)\s+(\w+)(?:\[(\d+)\])?\s*,?\s*(\w+)(?:\[(\d+)\])?;"
    )

    # Measurement statement keyword (general detector)
    MEASURE_STMT = r"\bmeasure\b"

    # Measurement
    MEASURE = r"measure\s+(\w+)(?:\[(\d+)\])?\s*->\s*(\w+)(?:\[(\d+)\])?;"

    # Barrier
    BARRIER = r"barrier\s+([^;]+);"

    # Reset
    RESET = r"reset\s+(\w+)(?:\[(\d+)\])?;"

    # Comments
    COMMENT = r"//.*$"

    # Blank lines
    BLANK = r"^\s*$"

    # Gate definition (for custom gates)
    GATE_DEF = r"gate\s+(\w+)(?:\s*\([^)]*\))?\s+([^{]+)\s*\{"

    # Any gate operation (general pattern)
    ANY_GATE = r"(\w+)(?:\s*\([^)]*\))?\s+([^;]+);"
