# Dataset - MQT Bench OpenQASM 3.0 circuits

This folder contains the dataset generator and generated OpenQASM 3.0 circuits from [MQT Bench](https://mqt.readthedocs.io/projects/bench/).

## Layout

- **`generate.py`** - Script to generate `.qasm` files by algorithm and qubit range, and a `specs.json` per run when algorithm specs are available.
- **`algorithm_specs.json`** - Spec templates for supported algorithms (dj, grover, bv, ghz, wstate). Each entry is an object with **name**, **description**, and **expected_output**. The latter is a config object that is resolved per qubit count when exporting (see below).
- **`README.md`** - This file.
- **`<name>/`** - One subfolder per generation run. Each run holds files like `{algorithm}_{n}q.qasm` (e.g. `dj_5q.qasm`, `ghz_4q.qasm`) and, when specs exist, a **`specs.json`** keyed by circuit id (e.g. `dj_5q`) with spec text including circuit name and qubit count.

## Requirements

From the project root:

```bash
uv sync
```

## Usage

Run from the **project root** (repository root, not inside `dataset/`):

```bash
# List available MQT Bench algorithms
uv run python dataset/generate.py --list-algorithms

# Generate 5 spec-supported circuits, 5 qubits, 20 sim iterations each, save to 5q_set
uv run python dataset/generate.py -a dj grover bv ghz wstate --qubit-min 5 --qubit-max 5 -n 5q_set --sim-iterations 20

# Generate circuits into a named subfolder (e.g. dataset/small_set/)
uv run python dataset/generate.py --algorithms dj ghz bv --qubit-min 4 --qubit-max 5 --name small_set

# Same, with custom parent output directory
uv run python dataset/generate.py -a dj ghz -o ./my_data --name 4q_circuits --qubit-min 4 --qubit-max 4

# Auto-generated subfolder name (e.g. dataset/run_20250221_143022/)
uv run python dataset/generate.py --algorithms qft grover --qubit-min 3 --qubit-max 6

# Generate all algorithms for a qubit range
uv run python dataset/generate.py --all --qubit-min 3 --qubit-max 5 --name full_3_5
```

## Options

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--algorithms` | `-a` | - | One or more algorithm names (e.g. `dj ghz bv`). Required unless `--all` is used. |
| `--all` | - | - | Use every available MQT Bench algorithm. |
| `--qubit-min` | - | `3` | Minimum number of qubits (inclusive). |
| `--qubit-max` | - | `6` | Maximum number of qubits (inclusive). |
| `--output` | `-o` | `dataset` | Parent directory. Generated files go in `<output>/<name>/`. |
| `--name` | `-n` | *(auto)* | Subfolder name for this run. If omitted, a name like `run_YYYYMMDD_HHMMSS` is used. |
| `--level` | - | `alg` | MQT Bench level: `alg` or `indep`. |
| `--shots` | - | `8192` | Simulation shots per circuit when computing expected_output. |
| `--sim-iterations` | - | `10` | Number of simulation runs per circuit; expected_output shows mean ± stdev across runs. |
| `--no-simulate` | - | - | Do not run circuits; use template-based expected_output only. |
| `--no-specs` | - | - | Do not generate specs.json; only write QASM files. |
| `--list-algorithms` | - | - | Print available algorithm names and exit. |

## Output files

- **QASM:** `{output}/{name}/{algorithm}_{n}q.qasm` - e.g. `dataset/small_set/dj_5q.qasm` (Deutsch-Jozsa, 5 qubits).
- **Specs:** `{output}/{name}/specs.json` - Written only when spec generation is enabled (default; use `--no-specs` to disable), `algorithm_specs.json` exists with structured entries, and at least one generated circuit uses an algorithm that has a spec. **Only algorithms listed in `algorithm_specs.json`** (with a valid name/description/expected_output config) are included in specs.json; requested algorithms without a spec are still generated as QASM but are omitted from specs, and a note is printed. Keys are circuit ids (e.g. `dj_5q`, `ghz_4q`). Each value is an object: **name**, **description**, **expected_output**, **expected_output_description**, **num_qubits**. The **expected_output_description** is always the template text from `algorithm_specs.json` (what the outcome means). By default each circuit is run multiple times on the ideal Aer simulator (`--sim-iterations` 10, `--shots` 8192 per run); **expected_output** is then the empirical outcome distribution: `bitstring: mean ± stdev` (mean and sample standard deviation of the outcome fraction across runs), sorted by bitstring. If simulation is skipped (`--no-simulate`) or `qiskit_aer` is not available, **expected_output** is the same as **expected_output_description** (template only).

Some benchmarks only support fixed sizes (e.g. **shor**: 18, 42, 58, 74; **full_adder**: 4, 6, 8). For those, only sizes that fall inside `--qubit-min` and `--qubit-max` are generated. Specs are only emitted for algorithms listed in `algorithm_specs.json` (dj, grover, bv, ghz, wstate).

### Algorithm spec format (`algorithm_specs.json`)

Each algorithm has **name**, **description**, and **expected_output**. The **expected_output** is a config object with a **type** that controls how it is resolved when exporting:

| type | Meaning | Resolved output |
|------|--------|-----------------|
| `static` | Same for all qubit counts | `text` |
| `template` | Placeholders substituted by qubit count | `text` with `{n}` and `{measured_bits}` (data qubits only; for dj/bv, measured_bits = n - 1) |
| `ghz` | Two outcomes: all zeros and all ones | One line per outcome, e.g. `00000: 0.5`, `11111: 0.5` (length = num_qubits) |
| `wstate` | n outcomes: each weight-1 n-bit string | n lines, each bitstring with probability 1/n (e.g. `10000: 0.20`, …) |

## Example

```bash
# Generate all 5 spec-supported circuits at 5 qubits, 20 sim iterations each, save to 5q_set
uv run python dataset/generate.py -a dj grover bv ghz wstate --qubit-min 5 --qubit-max 5 -n 5q_set --sim-iterations 20
```

After generation, use QBugLM or other tools on the `.qasm` files inside the run subfolder (e.g. `dataset/5q_set/`).
