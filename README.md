# QBugLM

### An Agentic Benchmarking Framework for LLM-based Quantum Software Debugging

Quantum software bugs often produce silent, incorrect outputs rather than explicit errors, making them difficult to detect and repair with conventional techniques. Although large language models (LLMs) have shown strong performance on classical software engineering tasks, their ability to debug quantum code, especially in a quantum SDK-agnostic setting, remains largely unexplored. QBugLM addresses this gap with a multi-agent framework that automates the end-to-end quantum software debugging pipeline for framework-agnostic [OpenQASM 3.0](https://openqasm.com/) programs: taxonomy-driven bug injection, LLM-based detection and repair, and simulation-based validation with ground-truth comparison.

![Overview of the QBugLM Framework](examples/qbuglm-diagram.png "Overview of the QBugLM Framework")

## Features of QBugLM

- **Taxonomy-Driven Bug Injection (QBugGen):** Systematically injects single, well-defined bugs drawn from a four-category quantum bug taxonomy: deprecated syntax errors, structural circuit errors, gate overuse/redundancy, and semantic deviation, into valid OpenQASM 3.0 programs, producing a controlled evaluation dataset with ground-truth annotations.
- **Multi-Agent Detection and Repair (QBugFind & QBugFix):** Uses separate LLM agents for bug finding and repair. QBugFind produces a structured bug report from the buggy program and its specification; QBugFix applies corrective edits while preserving intended algorithmic semantics, enabling independent evaluation of each capability.
- **Simulation-Based Validation (QBugCheck):** Validates repaired programs on a noiseless simulator by comparing measurement distributions and transpiled gate counts against the original ground-truth circuit, with configurable tolerance thresholds.
- **Iterative Feedback Loop:** When validation fails, QBugCheck feeds diagnostic context back into QBugFind and QBugFix for retry attempts—iterative feedback.
- **Configurable Benchmarking:** Supports multiple LLM providers and models, three prompting strategies (`structured`, `cot`, `react`), and parallel execution for reproducible benchmarking studies.

For technical documentation and more details, please see our paper available on [arXiv](https://arxiv.org/abs/2606.07314).


## Getting Started

```bash
git clone https://github.com/qachub/qbuglm.git
cd qbuglm
uv sync
```

Requires Python 3.14+ and [uv](https://github.com/astral-sh/uv).

### Authentication for LLM Providers

```bash
cp .env.example .env
# Edit .env with your credentials
```

Model ID resolution (highest priority first):

1. `--model` / `--finder-model` / `--fixer-model` CLI flags
2. Agent-specific env vars: `QBUGLM_FINDER_MODEL_ID`, `QBUGLM_FIXER_MODEL_ID`
3. Shared env var: `QBUGLM_MODEL_ID`



### Pipeline

```bash
# 1. Generate mutants
uv run --package qbuglm qbuglm mutate examples/bell_state.qasm -o ./mutants

# 2. Scaffold input folders
uv run --package qbuglm-agent qbuglm-agent prepare ./mutants \
  -o ./inputs --specs examples/specs.json

# 3. Run agents
uv run --package qbuglm-agent qbuglm-agent run ./inputs -o ./results -v
uv run --package qbuglm-agent qbuglm-agent report ./results/report.json
```

---



## Packages

This is a uv workspace monorepo with two packages.

### `qbuglm` - Mutation Testing

Generates mutated variants of quantum circuits using regex-based transformations. Works directly on `.qasm` files, making it framework-agnostic (Qiskit, Cirq, Q#, etc.).

**Nine mutation strategies across four categories:**


| Category           | Strategy                  | What it does                                           | Example                                       |
| ------------------ | ------------------------- | ------------------------------------------------------ | --------------------------------------------- |
| Semantic Deviation | `gate_replacement`        | Replace a gate with a different same-arity gate        | `rx(0.5) q[0]` → `ry(0.5) q[0]`               |
| Semantic Deviation | `gate_removal`            | Remove a gate from the circuit                         | `h q[0];` → *(deleted)*                       |
| Semantic Deviation | `gate_insert`             | Insert a random same-arity gate after an existing gate | `h q[0];` → `h q[0]; x q[0];`                 |
| Semantic Deviation | `parameter_change`        | Toggle the sign of rotation gate parameters            | `rx(0.5) q[0]` → `rx(-0.5) q[0]`              |
| Semantic Deviation | `measurement_gate_delete` | Remove a measurement statement                         | `meas[0] = measure q[0];` → *(deleted)*       |
| Semantic Deviation | `measurement_gate_insert` | Insert a copy of an existing measurement after a gate  | `h q[0];` → `h q[0]; meas[0] = measure q[0];` |
| Overuse/Misuse     | `gate_duplication`        | Duplicate involutory gate (tests error accumulation)   | `h q[0]` → `h q[0]; h q[0]; h q[0]`           |
| Structural Error   | `qubit_index_error`       | Identical qubit indices on control gates               | `cx q[0], q[1]` → `cx q[0], q[0]`             |
| Deprecated Gates   | `syntax_regression`       | OpenQASM 3.0 → 2.0 syntax                              | `qubit[4] q` → `qreg q[4]`                    |


```bash
# All strategies
uv run --package qbuglm qbuglm mutate circuit.qasm -o ./mutants

# Specific strategies (by name or category)
uv run --package qbuglm qbuglm mutate circuit.qasm -s gate_replacement -s parameter_change
uv run --package qbuglm qbuglm mutate circuit.qasm -s semantic_deviation -s structural_error

# Limit per strategy
uv run --package qbuglm qbuglm mutate circuit.qasm --max-per-strategy 5

# Reproducible mutations
uv run --package qbuglm qbuglm mutate circuit.qasm --seed 42

# List strategies
uv run --package qbuglm qbuglm mutate circuit.qasm --list-strategies
```

Output:

```
mutants/
├── manifest.json
├── circuit_original.qasm
├── circuit_structural_error_0.qasm
├── circuit_semantic_deviation_0.qasm
└── ...
```



### `qbuglm-agent` - Multi-Agent Bug Fixing

Built with [Strands SDK](https://github.com/strands-agents/sdk-python). Uses a blind bug-finding approach where the finder agent reasons from a program specification only - it never sees the original circuit.

**Three prompting strategies** control how the agents reason and format output:


| Strategy               | Finder behavior                                   | Fixer behavior                          |
| ---------------------- | ------------------------------------------------- | --------------------------------------- |
| `structured` (default) | Minimal instructions with role and task           | Minimal instructions with role and task |
| `cot`                  | Explicit reasoning steps before structured output | Step-by-step analysis before fix        |
| `react`                | Iterative tool-use investigation loop             | Iterative investigation with tools      |


All strategies enforce a strict output format to keep retry context compact.

#### `prepare` - Scaffold Input Folders

```bash
uv run --package qbuglm-agent qbuglm-agent prepare ./mutants \
  -o ./inputs --specs examples/specs.json
```

Creates this structure:

```
inputs/
├── manifest.json
├── bell_state/
│   ├── spec.md              # program specification (edit this!)
│   ├── truth.qasm           # correct circuit (used only for validation)
│   └── mutants/
│       ├── bell_state_structural_error_0.qasm
│       └── bell_state_semantic_deviation_0.qasm
└── comprehensive/
    ├── spec.md
    ├── truth.qasm
    └── mutants/
        └── ...
```

`spec.md` **format:**

```markdown
# Bell State Circuit

## Description
This circuit prepares a 2-qubit Bell state (|00⟩ + |11⟩) / √2.
It should apply a Hadamard gate to qubit 0 to create superposition,
then a CNOT gate with qubit 0 as control and qubit 1 as target to
entangle the two qubits. Both qubits are then measured.

## Expected Outputs
|00⟩: 0.50
|11⟩: 0.50
```

Use `--specs examples/specs.json` to pre-fill specs from a JSON file, or edit the generated stubs manually.

#### `run` - Run the Agent Pipeline

For each mutant, runs a pipeline:

```
Bug Finder agent  →  Bug Fixer agent  →  Qiskit Aer validation
       │                    │                      │
  reads spec + circuit,  applies minimal fix,   compares simulation
  identifies the bug     writes corrected file  output to truth.qasm
  (no access to truth)                              │
                                          FAIL → retry with context
```

```bash
# Run pipeline
uv run --package qbuglm-agent qbuglm-agent run ./inputs -o ./results

# Choose provider and model
uv run --package qbuglm-agent qbuglm-agent run ./inputs -o ./results \
  -p openai --model gpt-4o

# Separate models for finder/fixer
uv run --package qbuglm-agent qbuglm-agent run ./inputs -o ./results \
  --finder-model us.anthropic.claude-sonnet-4-20250514 \
  --fixer-model us.anthropic.claude-sonnet-4-20250514

# Choose a prompting strategy
uv run --package qbuglm-agent qbuglm-agent run ./inputs -o ./results -s cot

# Parallel execution (4 threads)
uv run --package qbuglm-agent qbuglm-agent run ./inputs -o ./results -j 4

# Smoke test (first 3 mutants only)
uv run --package qbuglm-agent qbuglm-agent run ./inputs -o ./results -k 3

# View previous results
uv run --package qbuglm-agent qbuglm-agent report ./results/report.json
```

**Options:**


| Flag                   | Default          | Description                                                               |
| ---------------------- | ---------------- | ------------------------------------------------------------------------- |
| `-o / --output`        | `./agent_output` | Output directory                                                          |
| `-p / --provider`      | `bedrock`        | `anthropic`, `openai`, or `bedrock`                                       |
| `--model`              | Provider default | Model ID for both agents                                                  |
| `--finder-model`       | `--model`        | Override for Bug Finder                                                   |
| `--fixer-model`        | `--model`        | Override for Bug Fixer                                                    |
| `-s / --strategy`      | `structured`     | Prompting strategy: `structured`, `cot`, `react`                          |
| `--margin-of-error`    | `0.05`           | Distribution comparison tolerance                                         |
| `--fidelity-threshold` | `0.99`           | Statevector fidelity threshold                                            |
| `--shots`              | `1024`           | Simulator shots                                                           |
| `--max-retries`        | `2`              | Retry limit per mutant                                                    |
| `-k / --limit`         | None             | Process only first k mutants (smoke test)                                 |
| `-j / --max-workers`   | `1`              | Parallel workers (threads)                                                |
| `--max-agent-turns`    | `15`             | Max tool-calling turns per agent call (`None`=unlimited)                  |
| `--agent-timeout`      | `120`            | Wall-clock timeout per agent call in seconds                              |
| `--max-mutant-tokens`  | Unlimited        | Total token budget per mutant                                             |
| `--no-stream`          | Off              | Disable streaming (for models that don't support streaming with tool use) |
| `-v / --verbose`       | Off              | Show detailed agent I/O                                                   |


---



## Development

```bash
uv sync              # install all dependencies
uv run pytest        # run tests
uv run ruff check    # lint
uv run ruff format   # format
```



## Repository Structure

```
pyproject.toml                          # Workspace root
dataset/                                # Dataset generator + algorithm specs
examples/                               # Example QASM files and specs
packages/
├── qbuglm/                             # Mutation testing
│   └── src/qbuglm/
│       ├── cli.py                      # mutate, info, version
│       ├── core/mutator.py             # CircuitMutator
│       ├── core/parser.py              # QASMParser
│       ├── models/mutation.py          # MutationManifest, MutantInfo
│       ├── mutations/                  # Strategy + registry pattern
│       │   ├── base.py                 # MutationStrategy ABC
│       │   ├── constants.py            # Shared gate definitions
│       │   ├── gate_replacement.py     # semantic_deviation
│       │   ├── gate_removal.py         # semantic_deviation
│       │   ├── gate_insert.py          # semantic_deviation
│       │   ├── gate_duplication.py     # overuse_misuse
│       │   ├── parameter_change.py     # semantic_deviation
│       │   ├── qubit_index_error.py    # structural_error
│       │   ├── measurement_gate_delete.py  # semantic_deviation
│       │   ├── measurement_gate_insert.py  # semantic_deviation
│       │   └── syntax_regression.py    # deprecated_gates
│       └── utils/                      # Regex patterns, logging
└── agent/                              # Multi-agent pipeline
    └── src/qbuglm_agent/
        ├── cli.py                      # prepare, run, report, version
        ├── config.py                   # LLMConfig, PipelineConfig, PrepareConfig
        ├── enums.py                    # LLMProvider, PromptStrategy enums
        ├── providers.py                # build_model() factory (Anthropic, OpenAI, Bedrock)
        ├── display.py                  # Rich-based progress and verbose output
        ├── agents/                     # Bug Finder & Fixer agents
        ├── tools/
        │   ├── file_tools.py           # read_qasm_file, write_qasm_file, diff_qasm_files
        │   ├── syntax.py               # check_qasm_syntax (Qiskit parser)
        │   └── qbuglm_tools.py         # generate_mutants, read_manifest
        ├── core/
        │   ├── errors.py               # Transient error classification
        │   ├── hooks.py                # CutoffHookProvider (turn/timeout limits)
        │   ├── prepare.py              # Input folder scaffolding
        │   ├── runner.py               # PipelineRunner
        │   └── validator.py            # Qiskit Aer simulation validation
        └── models/
            ├── report.py               # PipelineReport aggregation
            └── results.py              # LLMCallRecord, Attempt, MutantResult
```



## Adding Custom Mutation Strategies

Create a new file in `packages/qbuglm/src/qbuglm/mutations/`, subclass `MutationStrategy`, and decorate with `@MutationRegistry.register`:

```python
from .base import MutationStrategy, MutationLocation, MutationResult
from . import MutationRegistry

@MutationRegistry.register
class MyCustomMutation(MutationStrategy):
    name = "my_custom_mutation"
    category = "semantic_deviation"  # or overuse_misuse, structural_error, deprecated_gates
    description = "Description of what this does"

    def find_mutation_sites(self, qasm_code: str):
        # ... find mutation targets
        return sites

    def apply_mutation(self, qasm_code: str, location):
        # ... apply the mutation
        return MutationResult(...)
```

Then import it in `packages/qbuglm/src/qbuglm/mutations/__init__.py`.

> The mutation strategy design in `qbuglm` is inspired by [MutPy](https://github.com/mutpy/mutpy), a mutation testing tool for Python source code.

## Reference

If you used this framework for your research, please kindly cite the following reference:

```
@inproceedings{qbuglm,
  title        = {{QBugLM}: An Agentic Benchmarking Framework for LLM-based Quantum Software Debugging},
  author       = {Pham, An B. B. and Nguyen, Hoa T. and Usman, Muhammad},
  year         = 2026,
  booktitle    = {IEEE International Conference on Quantum Software (QSW)},
  eprint       = {2606.07314},
  eprinttype   = {arxiv},
}
```

