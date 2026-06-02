"""Contract tests for the MutationStrategy ABC — parametrized over all registered strategies."""

import pytest
from qbuglm.mutations import MutationRegistry
from qbuglm.mutations.base import MutationLocation, MutationResult

ALL_STRATEGY_NAMES = MutationRegistry.list_strategy_names()


@pytest.fixture(params=ALL_STRATEGY_NAMES)
def strategy(request):
    """Create an instance of each registered strategy."""
    strategies = MutationRegistry.create_strategies([request.param])
    return strategies[0]


class TestMutationContract:
    def test_find_sites_returns_valid_locations(self, strategy, comprehensive_qasm):
        sites = strategy.find_mutation_sites(comprehensive_qasm)
        assert len(sites) >= 1, f"{strategy.name} found no sites in comprehensive fixture"

        for site in sites:
            assert isinstance(site, MutationLocation)
            assert site.line_number > 0
            assert site.original_text != ""
            assert site.start_pos >= 0
            assert site.end_pos > site.start_pos

    def test_apply_returns_valid_result(self, strategy, comprehensive_qasm):
        sites = strategy.find_mutation_sites(comprehensive_qasm)
        assert len(sites) >= 1

        result = strategy.apply_mutation(comprehensive_qasm, sites[0])
        assert isinstance(result, MutationResult)
        assert result.mutation_type == strategy.name
        assert isinstance(result.metadata, dict) and len(result.metadata) > 0
        assert isinstance(result.description, str) and len(result.description) > 0
        assert result.location is sites[0]

    def test_mutation_changes_code(self, strategy, comprehensive_qasm):
        sites = strategy.find_mutation_sites(comprehensive_qasm)
        assert len(sites) >= 1

        result = strategy.apply_mutation(comprehensive_qasm, sites[0])
        assert result.mutated_code != comprehensive_qasm
