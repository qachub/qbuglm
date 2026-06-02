"""Prepare input folder structure for the agent pipeline."""

import json
import logging
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any

from qbuglm.models.mutation import MutationManifest

logger = logging.getLogger(__name__)

SPEC_TEMPLATE = """\
# {name}

## Description
{description}

## Circuit Info
- **Number of qubits:** {num_qubits}

## Expected Outputs
{expected_output}

## Expected Output Description
{expected_output_description}
"""

SPEC_STUB_TEMPLATE = """\
# {circuit_name}

## Description
<!-- Describe what this circuit should do. The bug finder agent will use this
     spec (along with the buggy circuit) to locate the bug — it will NOT have
     access to the original circuit, so be as precise as possible. -->

## Expected Outputs
<!-- List the expected measurement outcomes and their probabilities, e.g.
|00⟩: 0.50
|11⟩: 0.50
-->
"""


def prepare_inputs(
    mutants_dir: Path,
    output_dir: Path,
    specs_file: Path | None = None,
) -> Path:
    """Scaffold input folders for the agent pipeline.

    Reads the QBugLM manifest from mutants_dir, then for each circuit creates:
        <output_dir>/<circuit_name>/
            spec.md        — program specification (stub or from specs_file)
            truth.qasm     — copied from *_original.qasm
            mutants/       — copies of actual mutant .qasm files

    Also writes a top-level manifest.json mapping the structure.

    Returns:
        Path to the output directory.
    """
    manifest_path = mutants_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found at {manifest_path}")

    manifest = MutationManifest.load(manifest_path)
    specs = _load_specs(specs_file) if specs_file else {}

    output_dir.mkdir(parents=True, exist_ok=True)

    circuit_name = manifest.original_circuit
    circuit_dir = output_dir / circuit_name
    circuit_dir.mkdir(parents=True, exist_ok=True)

    # Copy original circuit as truth.qasm
    original_file = mutants_dir / f"{circuit_name}_original.qasm"
    if not original_file.exists():
        raise FileNotFoundError(
            f"Original circuit not found at {original_file}. "
            f"Ensure 'qbuglm mutate' was run with the source circuit."
        )

    truth_path = circuit_dir / "truth.qasm"
    shutil.copy2(original_file, truth_path)
    logger.info(f"Copied truth circuit: {truth_path}")

    # Write spec.md
    spec_path = circuit_dir / "spec.md"
    if circuit_name in specs:
        spec_path.write_text(specs[circuit_name])
        logger.info(f"Wrote spec from specs file: {spec_path}")
    else:
        spec_path.write_text(SPEC_STUB_TEMPLATE.format(circuit_name=circuit_name))
        logger.info(f"Wrote stub spec: {spec_path}")

    # Copy mutant files
    mutants_out = circuit_dir / "mutants"
    mutants_out.mkdir(parents=True, exist_ok=True)

    prepared_mutants: list[dict[str, Any]] = []
    for mutant_info in manifest.mutants:
        src = mutants_dir / mutant_info.filename
        if not src.exists():
            logger.warning(f"Mutant file not found, skipping: {src}")
            continue
        dst = mutants_out / mutant_info.filename
        shutil.copy2(src, dst)
        prepared_mutants.append(
            {
                **asdict(mutant_info),
                "subfolder": circuit_name,
                "path": str(dst.relative_to(output_dir)),
            }
        )

    logger.info(f"Copied {len(prepared_mutants)} mutants to {mutants_out}")

    # Write top-level manifest
    top_manifest = {
        "circuits": [
            {
                "name": circuit_name,
                "spec": str((circuit_dir / "spec.md").relative_to(output_dir)),
                "truth": str((circuit_dir / "truth.qasm").relative_to(output_dir)),
                "mutants_dir": str(mutants_out.relative_to(output_dir)),
            }
        ],
        "mutants": prepared_mutants,
        "total_mutants": len(prepared_mutants),
    }

    manifest_out = output_dir / "manifest.json"
    manifest_out.write_text(json.dumps(top_manifest, indent=2))
    logger.info(f"Wrote input manifest: {manifest_out}")

    return output_dir


def _load_specs(specs_file: Path) -> dict[str, str]:
    """Load pre-written specs from a JSON file.

    Supports two formats:
    - Old format: values are raw markdown strings.
    - New format: values are dicts with name, description, expected_output,
      num_qubits, expected_output_description — rendered via SPEC_TEMPLATE.
    """
    with open(specs_file) as f:
        raw: dict[str, Any] = json.load(f)

    specs: dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(value, str):
            specs[key] = value
        elif isinstance(value, dict):
            specs[key] = SPEC_TEMPLATE.format(**value)
        else:
            logger.warning(f"Unexpected spec value type for '{key}', skipping")
    return specs
