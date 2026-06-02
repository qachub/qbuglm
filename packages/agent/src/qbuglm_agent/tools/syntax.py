"""Syntax checking tool for QASM 3.0 circuits."""

from strands import tool


@tool
def check_qasm_syntax(code: str) -> str:
    """Check if QASM 3.0 code is syntactically valid.

    Args:
        code: The QASM 3.0 source code to validate.

    Returns:
        'Valid' if the code parses successfully, or a description of the syntax error.
    """
    try:
        from qiskit.qasm3 import loads

        loads(code)
        return "Valid"
    except Exception as e:
        return f"Syntax error: {e}"
