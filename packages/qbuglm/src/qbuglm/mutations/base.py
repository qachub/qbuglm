"""Base abstractions for mutation strategies."""

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class MutationLocation:
    """Represents where a mutation can occur in QASM code."""

    line_number: int
    original_text: str
    start_pos: int
    end_pos: int
    context: str  # Surrounding lines for context

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "line_number": self.line_number,
            "original_text": self.original_text,
            "start_pos": self.start_pos,
            "end_pos": self.end_pos,
            "context": self.context,
        }


@dataclass
class MutationResult:
    """Represents the result of applying a mutation."""

    mutated_code: str
    mutation_type: str
    location: MutationLocation
    description: str
    metadata: dict[str, Any]  # Additional mutation-specific data


class MutationStrategy(ABC):
    """Abstract base class for all mutation strategies."""

    name: str  # Subclasses set as class attribute
    category: str  # Subclasses set as class attribute
    description: str  # Subclasses set as class attribute

    def __init__(
        self,
        rand: random.Random | None = None,
    ):
        self.rand = rand or random.Random()

    @staticmethod
    def _is_non_gate_line(line: str) -> bool:
        """Check if a line is not a gate operation (header, comment, declaration, etc.)."""
        stripped = line.strip()
        return (
            not stripped
            or stripped.startswith("//")
            or stripped.startswith("OPENQASM")
            or stripped.startswith("include")
            or stripped.startswith("qubit")
            or stripped.startswith("bit")
            or stripped.startswith("}")
            or stripped.startswith("gate ")
        )

    @abstractmethod
    def find_mutation_sites(self, qasm_code: str) -> list[MutationLocation]:
        """
        Find all locations where this mutation can be applied.

        Args:
            qasm_code: The complete QASM source code

        Returns:
            List of possible mutation locations
        """
        pass

    @abstractmethod
    def apply_mutation(self, qasm_code: str, location: MutationLocation) -> MutationResult:
        """
        Apply this mutation at a specific location.

        Args:
            qasm_code: The complete QASM source code
            location: Where to apply the mutation

        Returns:
            MutationResult with mutated code and metadata
        """
        pass

    def _get_context(self, lines: list[str], line_num: int, context_size: int = 2) -> str:
        """
        Get surrounding lines for context.

        Args:
            lines: All lines in the file
            line_num: Line number (1-indexed)
            context_size: Number of lines before and after to include

        Returns:
            Context string with surrounding lines
        """
        start = max(0, line_num - context_size - 1)
        end = min(len(lines), line_num + context_size)
        return "\n".join(lines[start:end])
