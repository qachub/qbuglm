"""File tools for the bug finder and fixer agents."""

import difflib
from pathlib import Path

from strands import tool


def _has_path_traversal(file_path: str) -> bool:
    """Check if a path contains traversal components."""
    return ".." in Path(file_path).parts


@tool
def read_qasm_file(file_path: str) -> str:
    """Read a QASM file and return its content with line numbers.

    Args:
        file_path: Path to the .qasm file to read.

    Returns:
        File content with line numbers prefixed to each line.
    """
    if _has_path_traversal(file_path):
        return f"Error: Path traversal not allowed: {file_path}"
    path = Path(file_path)
    if not path.exists():
        return f"Error: File not found: {file_path}"
    if not path.suffix == ".qasm":
        return f"Error: Not a QASM file: {file_path}"
    content = path.read_text()
    lines = content.split("\n")
    numbered = [f"{i + 1:4d} | {line}" for i, line in enumerate(lines)]
    return "\n".join(numbered)


@tool
def write_qasm_file(file_path: str, content: str) -> str:
    """Write content to a QASM file.

    Args:
        file_path: Path where the fixed .qasm file should be written.
        content: The corrected QASM circuit code to write.

    Returns:
        Confirmation message with the file path.
    """
    if _has_path_traversal(file_path):
        return f"Error: Path traversal not allowed: {file_path}"
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Normalize literal escape sequences that some LLMs emit instead of real characters.
    # Only apply when no real newlines exist (the entire content is a single line),
    # which is a strong signal the LLM serialized escape sequences as literal text.
    if "\n" not in content:
        content = content.replace("\\n", "\n").replace("\\t", "\t")
    path.write_text(content)
    return f"Successfully wrote fixed circuit to {file_path}"


@tool
def diff_qasm_files(file_path_a: str, file_path_b: str) -> str:
    """Show line-by-line differences between two QASM files.

    Args:
        file_path_a: Path to the first .qasm file.
        file_path_b: Path to the second .qasm file.

    Returns:
        A unified diff of the two files, or a message if they are identical.
    """
    for fp in (file_path_a, file_path_b):
        if _has_path_traversal(fp):
            return f"Error: Path traversal not allowed: {fp}"

    path_a, path_b = Path(file_path_a), Path(file_path_b)
    for p in (path_a, path_b):
        if not p.exists():
            return f"Error: File not found: {p}"
        if p.suffix != ".qasm":
            return f"Error: Not a QASM file: {p}"

    lines_a = path_a.read_text().splitlines(keepends=True)
    lines_b = path_b.read_text().splitlines(keepends=True)

    diff = list(difflib.unified_diff(lines_a, lines_b, fromfile=file_path_a, tofile=file_path_b))
    if not diff:
        return "Files are identical."
    return "".join(diff)
