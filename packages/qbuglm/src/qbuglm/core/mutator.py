"""Main mutation orchestrator."""

import logging
import random
from dataclasses import dataclass
from pathlib import Path

from ..models.mutation import MutantInfo, MutationManifest
from ..mutations import MutationRegistry
from .parser import normalize_qasm


@dataclass
class MutationConfig:
    """Configuration for mutation generation."""

    output_dir: Path
    strategies: list[str] | None = None
    max_mutations_per_strategy: int | None = None
    seed: int | None = None


class CircuitMutator:
    """
    Main orchestrator for generating circuit mutations.

    Coordinates mutation strategies and output generation.
    """

    def __init__(self, config: MutationConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.rand = random.Random(config.seed) if config.seed is not None else random.Random()
        self.strategies = MutationRegistry.create_strategies(
            strategy_names=config.strategies, rand=self.rand
        )

    def mutate_circuit(self, qasm_code: str, circuit_name: str) -> MutationManifest:
        """
        Generate all mutations for a circuit.

        Args:
            qasm_code: Original QASM source code
            circuit_name: Name/identifier for the circuit

        Returns:
            MutationManifest containing all generated mutants
        """
        self.logger.info(f"Starting mutation of circuit: {circuit_name}")

        qasm_code = normalize_qasm(qasm_code)

        mutants: list[MutantInfo] = []

        # Save original
        original_path = self.config.output_dir / f"{circuit_name}_original.qasm"
        self._save_circuit(qasm_code, original_path)
        self.logger.info(f"Saved original circuit to {original_path}")

        # Apply each strategy
        for strategy in self.strategies:
            self.logger.info(f"Applying strategy: {strategy.name}")

            try:
                mutation_sites = strategy.find_mutation_sites(qasm_code)
                self.logger.debug(f"Found {len(mutation_sites)} mutation sites")

                # Shuffle sites for random selection (seeded if --seed provided)
                if self.config.max_mutations_per_strategy:
                    self.rand.shuffle(mutation_sites)

                # Limit mutations if configured
                if self.config.max_mutations_per_strategy:
                    mutation_sites = mutation_sites[: self.config.max_mutations_per_strategy]
                    self.logger.debug(f"Limited to {len(mutation_sites)} mutations per strategy")

                # Generate mutants
                for idx, site in enumerate(mutation_sites):
                    try:
                        result = strategy.apply_mutation(qasm_code, site)

                        # Save mutated circuit
                        mutant_filename = (
                            f"{circuit_name}_{strategy.category}_{strategy.name}_{idx}.qasm"
                        )
                        mutant_path = self.config.output_dir / mutant_filename

                        self._save_circuit(result.mutated_code, mutant_path)

                        # Record metadata
                        mutant_info = MutantInfo(
                            id=f"{strategy.category}_{strategy.name}_{idx}",
                            filename=mutant_filename,
                            category=strategy.category,
                            strategy=strategy.name,
                            description=result.description,
                            location=result.location.to_dict(),
                            metadata=result.metadata,
                        )
                        mutants.append(mutant_info)

                        self.logger.debug(f"Created mutant {mutant_filename}: {result.description}")

                    except Exception as e:
                        self.logger.error(
                            f"Failed to apply {strategy.name} at line {site.line_number}: {e}"
                        )
                        continue

            except Exception as e:
                self.logger.error(f"Error with strategy {strategy.name}: {e}", exc_info=True)
                continue

        # Create manifest
        manifest = MutationManifest(
            original_circuit=circuit_name,
            total_mutants=len(mutants),
            strategies_applied=[s.name for s in self.strategies],
            mutants=mutants,
        )

        self.logger.info(
            f"Generated {len(mutants)} mutants using {len(self.strategies)} strategies"
        )
        return manifest

    def _save_circuit(self, code: str, path: Path) -> None:
        """
        Save circuit code to file.

        Args:
            code: QASM code to save
            path: Path where to save the file
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code)
        self.logger.debug(f"Saved circuit to {path}")
