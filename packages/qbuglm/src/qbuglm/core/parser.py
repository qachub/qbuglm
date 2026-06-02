"""QASM file parser and validator."""

import re
from pathlib import Path

from ..utils.regex_patterns import QASMPatterns


def normalize_qasm(qasm_code: str) -> str:
    """Normalize QASM so each statement is on its own line.

    Handles comments (preserves them, won't split on semicolons inside comments),
    empty lines (preserved), and structural tokens like { and }.
    Idempotent — already-normalized code passes through unchanged.
    """
    result = []
    for line in qasm_code.split("\n"):
        code, has_comment, comment = line.partition("//")
        # Fast path: 0 or 1 semicolons means nothing to split
        if code.count(";") <= 1:
            result.append(line)
            continue
        # Skip lines containing braces (gate definition bodies) — these are
        # structural and rare enough in practice to leave as-is
        if "{" in code or "}" in code:
            result.append(line)
            continue
        # Multi-statement line: split on ";" and emit one per line
        indent = code[: len(code) - len(code.lstrip())]
        parts = code.split(";")
        for i, part in enumerate(parts):
            stmt = part.strip()
            if not stmt:
                continue
            is_last = all(not p.strip() for p in parts[i + 1 :])
            trailing = f" //{comment}" if (has_comment and is_last) else ""
            result.append(f"{indent}{stmt};{trailing}")
    return "\n".join(result)


class QASMParseError(Exception):
    """Raised when QASM file cannot be parsed."""

    pass


class QASMParser:
    """
    Parser for OpenQASM files.

    Handles reading and basic validation of QASM code.
    """

    def __init__(self):
        self.version_pattern = re.compile(QASMPatterns.VERSION, re.MULTILINE)

    def read_file(self, file_path: str | Path) -> str:
        """
        Read QASM code from a file.

        Args:
            file_path: Path to the QASM file

        Returns:
            Contents of the file as a string

        Raises:
            QASMParseError: If file cannot be read
        """
        try:
            path = Path(file_path)
            return path.read_text()
        except Exception as e:
            raise QASMParseError(f"Failed to read file {file_path}: {e}") from e

    def validate(self, qasm_code: str) -> None:
        """
        Perform basic validation on QASM code.

        Args:
            qasm_code: The QASM source code to validate

        Raises:
            QASMParseError: If validation fails
        """
        # Check for OPENQASM version declaration
        version_match = self.version_pattern.search(qasm_code)
        if not version_match:
            raise QASMParseError("Missing OPENQASM version declaration")

        version = version_match.group(1)

        # Check if it's a supported version (we target 3.0, but allow flexibility)
        major_version = version.split(".")[0]
        if major_version not in ["2", "3"]:
            raise QASMParseError(f"Unsupported OPENQASM version: {version}. Expected 2.x or 3.x")

    def extract_version(self, qasm_code: str) -> str | None:
        """
        Extract the OPENQASM version from code.

        Args:
            qasm_code: The QASM source code

        Returns:
            Version string (e.g., "3.0") or None if not found
        """
        match = self.version_pattern.search(qasm_code)
        return match.group(1) if match else None
