"""Mutation strategies and registry."""

import random

from .base import MutationLocation, MutationResult, MutationStrategy


class MutationRegistry:
    """
    Central registry for all mutation strategies.
    Enables plugin-style architecture for extensibility.
    """

    _strategies: dict[str, type[MutationStrategy]] = {}

    @classmethod
    def register(cls, strategy_class: type[MutationStrategy]) -> type[MutationStrategy]:
        """
        Register a mutation strategy (used as decorator).

        Usage:
            @MutationRegistry.register
            class MyMutation(MutationStrategy):
                name = "my_mutation"
                category = "my_category"
                description = "Description of mutation"
                ...
        """
        cls._strategies[strategy_class.name] = strategy_class
        return strategy_class

    @classmethod
    def get_strategy(cls, name: str) -> type[MutationStrategy] | None:
        """Get a strategy class by name."""
        return cls._strategies.get(name)

    @classmethod
    def get_strategies_by_category(cls, category: str) -> list[type[MutationStrategy]]:
        """Get all strategy classes with a matching category."""
        return [s for s in cls._strategies.values() if s.category == category]

    @classmethod
    def list_strategy_names(cls) -> list[str]:
        """List all registered strategy names."""
        return list(cls._strategies.keys())

    @classmethod
    def create_strategies(
        cls,
        strategy_names: list[str] | None = None,
        rand: random.Random | None = None,
    ) -> list[MutationStrategy]:
        """
        Create instances of specified strategies.

        Names are resolved as strategy names first, then as category names.

        Args:
            strategy_names: Names of strategies or categories to create (None = all)
            rand: Seeded random instance for deterministic mutation selection

        Returns:
            List of instantiated strategy objects

        Raises:
            ValueError: If a name doesn't match any strategy or category
        """
        if strategy_names is None:
            strategy_names = cls.list_strategy_names()

        strategies = []
        seen: set[str] = set()
        for name in strategy_names:
            # Try exact strategy name first
            strategy_class = cls.get_strategy(name)
            if strategy_class:
                if strategy_class.name not in seen:
                    strategies.append(strategy_class(rand=rand))
                    seen.add(strategy_class.name)
                continue

            # Try as category name
            category_strategies = cls.get_strategies_by_category(name)
            if category_strategies:
                for sc in category_strategies:
                    if sc.name not in seen:
                        strategies.append(sc(rand=rand))
                        seen.add(sc.name)
                continue

            raise ValueError(f"Unknown mutation strategy or category: {name}")

        return strategies

    @classmethod
    def resolve_names(cls, names: list[str]) -> list[str]:
        """
        Resolve a list of strategy/category names to strategy names.

        Used for validation before creating strategies.
        """
        resolved = []
        for name in names:
            if cls.get_strategy(name):
                resolved.append(name)
            elif category_strategies := cls.get_strategies_by_category(name):
                resolved.extend(s.name for s in category_strategies)
            else:
                raise ValueError(f"Unknown mutation strategy or category: {name}")
        return resolved


# Import mutation strategies to trigger registration.
# These must live after MutationRegistry is defined (noqa: E402 — not at top of file)
# and are imported only for their side-effect of registering (noqa: F401 — unused import).
from . import (  # noqa: E402
    gate_duplication,  # noqa: F401
    gate_insert,  # noqa: F401
    gate_removal,  # noqa: F401
    gate_replacement,  # noqa: F401
    measurement_gate_delete,  # noqa: F401
    measurement_gate_insert,  # noqa: F401
    parameter_change,  # noqa: F401
    qubit_index_error,  # noqa: F401
    syntax_regression,  # noqa: F401
)

__all__ = [
    "MutationStrategy",
    "MutationLocation",
    "MutationResult",
    "MutationRegistry",
]
