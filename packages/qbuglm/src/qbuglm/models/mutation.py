"""Data models for mutation information and manifests."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class MutantInfo:
    """Information about a single mutant."""

    id: str
    filename: str
    category: str
    strategy: str
    description: str
    location: dict[str, Any]  # Serialized MutationLocation
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return asdict(self)


@dataclass
class MutationManifest:
    """Complete manifest of all mutations generated."""

    original_circuit: str
    total_mutants: int
    strategies_applied: list[str]
    mutants: list[MutantInfo]
    timestamp: str | None = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now().isoformat()

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "original_circuit": self.original_circuit,
            "total_mutants": self.total_mutants,
            "strategies_applied": self.strategies_applied,
            "timestamp": self.timestamp,
            "mutants": [m.to_dict() for m in self.mutants],
        }

    def to_json(self, indent: int = 2) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=indent)

    def save(self, path: str | Path) -> None:
        """Save manifest to JSON file."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            f.write(self.to_json())

    @classmethod
    def load(cls, path: str | Path) -> MutationManifest:
        """Load manifest from JSON file."""
        with open(path) as f:
            data = json.load(f)

        mutants = [MutantInfo(**m) for m in data["mutants"]]
        return cls(
            original_circuit=data["original_circuit"],
            total_mutants=data["total_mutants"],
            strategies_applied=data["strategies_applied"],
            mutants=mutants,
            timestamp=data.get("timestamp"),
        )
