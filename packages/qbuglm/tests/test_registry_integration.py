"""Integration tests for mutation registry."""

from qbuglm.mutations import MutationRegistry


class TestRegistryIntegration:
    def test_all_strategies_registered(self):
        names = sorted(MutationRegistry.list_strategy_names())
        assert names == [
            "gate_duplication",
            "gate_insert",
            "gate_removal",
            "gate_replacement",
            "measurement_gate_delete",
            "measurement_gate_insert",
            "parameter_change",
            "qubit_index_error",
            "syntax_regression",
        ]
