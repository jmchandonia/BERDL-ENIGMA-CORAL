#!/usr/bin/env python3
"""Release v2 phenotype-prediction bricks with variable comments moved to array context.

CORAL's brick converter composes every BERDL column name from the variable
term plus each context entry, including the full text of a Comment, and for
object/ontology references it drops the term and keeps only the context.  The
2026-09-24 bricks therefore carry column names up to 326 characters long.

This tool derives version-2 bricks from the reviewed v1 JSON documents:

- short variable-level Comments (at most 40 characters) that distinguish
  columns are kept; verbose ones are removed or replaced with a short label
  that keeps same-typed variables distinguishable;
- the full original text is preserved as an array-level Comment prefixed by
  the variable it describes;
- the data (dimension values, typed values, units, non-comment context) is
  asserted unchanged;
- each brick is renamed with a ``_v2`` suffix, validated with the production
  CheckGeneric, and linked from its v1 brick by an ``Update Data`` process.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
V1_PACKAGE = ROOT / "coral_import/phenotype_predictions_20260924"
DEFAULT_OUTPUT = ROOT / "coral_import/phenotype_predictions_v2_20261005"
RELEASE_DATE = "2026-10-05"
PROCESS_PERSON = "John-Marc Chandonia <ENIGMA:0000057>"
PROCESS_CAMPAIGN = "Environmental Atlas <ENIGMA:0000167>"
COMMENT_TERM = {"term_name": "Comment", "oterm_ref": "ME:0000011", "oterm_name": "comment"}
MAX_VARIABLE_COMMENT = 32

JAVA_CLASSES = Path("/h/jmc/src/java/classes")
CHECK_SOURCE = ROOT / "tools/java/gov/lbl/enigma/app/CheckGenericProduction.java"
JARS = [Path("/h/jmc/.m2/repository") / p for p in (
    "com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar",
    "com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar",
    "com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar",
    "com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar",
    "org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar",
)]

# Rules per v1 JSON file.  Each rule names one variable (section, term, start
# of its current comment) and says what happens to that comment:
#   KEEP   - the comment is short and distinguishes the column; it stays as is;
#   a text - the verbose comment is replaced by this short label (needed to
#            keep same-typed variables distinguishable) and the full original
#            text moves to array context;
#   None   - the comment moves to array context and the variable keeps none
#            (unique variables, and every foreign-key or ontology reference,
#            whose column name would otherwise be prefixed with the comment).
KEEP = "<keep>"
KEEP_MAX = 40
RULES: dict[str, list[tuple[str, str, str, str | None]]] = {
    "dram_distill_genome_pathway_completeness_20260924.json": [
        ("dim", "Category", "Exact prefix before the first colon", "product prefix"),
        ("data", "Completeness", "Native DRAM fraction", KEEP),
    ],
    "dram_distill_genome_pathway_presence_20260924.json": [
        ("dim", "Category", "Exact prefix before the first colon", "product prefix"),
        ("data", "Presence", "Native DRAM Boolean", KEEP),
    ],
    "microtraits_genome_trait_asserted_rule_count_production_20260924.json": [
        ("dim", "Description", "MicroTraits source field microtrait_trait-displaynameshort", "displaynameshort"),
        ("dim", "Description", "MicroTraits source field microtrait_trait-displaynamelong", "displaynamelong"),
        ("dim", "Category", "MicroTraits source field microtrait_trait-strategy", "strategy"),
        ("dim", "Index", "MicroTraits source field microtrait_trait-granularity", "granularity"),
        ("data", "Count", "Number of asserted MicroTraits rules", None),
    ],
    "microtraits_genome_trait_presence_production_20260924.json": [
        ("dim", "Description", "MicroTraits source field microtrait_trait-displaynameshort", "displaynameshort"),
        ("dim", "Description", "MicroTraits source field microtrait_trait-displaynamelong", "displaynamelong"),
        ("dim", "Category", "MicroTraits source field microtrait_trait-strategy", "strategy"),
        ("dim", "Index", "MicroTraits source field microtrait_trait-granularity", "granularity"),
        ("data", "Presence", "MicroTraits binary trait call", None),
    ],
    "gapmind_genome_pathway_completeness_20260924.json": [
        ("dim", "Category", "Exact GapMind source Category", KEEP),
        ("data", "GapMind Pathway Completeness Category", "Exact GapMind source Pathway Summary", KEEP),
    ],
    "rgi_card_resistance_determinants_aro_3_2_5_20260924.json": [
        ("dim", "Comment", "RGI source ORF_ID", "RGI source ORF_ID"),
        ("dim", "Sequence Start", "Native RGI 1-based", None),
        ("dim", "Sequence Stop", "Native RGI 1-based", None),
        ("dim", "Category", "RGI source Orientation", KEEP),
        ("dim", "Function", "RGI source Best_Hit_ARO label", KEEP),
        ("dim", "Category", "RGI source Model_type", KEEP),
        ("dim", "Category", "RGI source Drug Class", KEEP),
        ("dim", "Category", "RGI source Resistance Mechanism", KEEP),
        ("dim", "Category", "RGI source AMR Gene Family", KEEP),
        ("dim", "Category", "RGI source Model_ID", "RGI source Model_ID"),
        ("dim", "Description", "RGI source Note", KEEP),
        ("data", "Bit Score", "RGI source Pass_Bitscore", KEEP),
        ("data", "Bit Score", "RGI source Best_Hit_Bitscore", KEEP),
        ("data", "Sequence Length Ratio", "RGI Percentage Length of Reference Sequence", None),
        ("data", "Presence", "False only for a completed zero-hit", None),
    ],
    "bacant_amr_predictions_20260924.json": [
        ("dim", "Sequence Start", "BacAnt query-genome interval", "BacAnt source START"),
        ("dim", "Sequence Stop", "BacAnt query-genome interval", "BacAnt source END"),
        ("dim", "Strand", "BacAnt source STRAND", None),
        ("dim", "Description", "BacAnt ResDB reference gene name", "BacAnt ResDB reference gene name"),
        ("dim", "Description", "BacAnt ResDB reference nucleotide accession", "BacAnt ResDB reference accession"),
        ("dim", "Category", "Predicted phenotype category", "BacAnt ResDB category"),
        ("dim", "Sequence Start", "Inclusive alignment start", "BacAnt ResDB alignment start"),
        ("dim", "Sequence Stop", "Inclusive alignment stop", "BacAnt ResDB alignment stop"),
        ("dim", "Sequence Length", "Length of the BacAnt ResDB reference", "BacAnt ResDB reference length"),
        ("data", "Count", "BacAnt source GAPS", KEEP),
        ("data", "Completeness", "BacAnt source %COVERAGE", KEEP),
        ("data", "Presence", "False only for a completed zero-hit", None),
    ],
    "antismash_8_0_1_genome_biosynthetic_product_capability_20260924.json": [
        ("dim", "Category", "Official antiSMASH detection strictness", KEEP),
        ("dim", "Category", "Normalized antiSMASH 8.0.1 cluster-rule CATEGORY", "antiSMASH rule category"),
        ("data", "Count", "Number of called antiSMASH regions", None),
    ],
    "antismash_8_0_1_biosynthetic_region_evidence_mibig_4_0_20260924.json": [
        ("dim", "Biosynthetic Gene Cluster", "Deterministic genome|contig|region_number identifier", None),
        ("dim", "Sequence Start", "Native antiSMASH zero-based inclusive", None),
        ("dim", "Sequence Stop", "Native antiSMASH zero-based end-exclusive", None),
        ("dim", "Biosynthetic Product Class", "Exact ordered JSON array", None),
        ("dim", "Presence", "antiSMASH contig_edge flag", KEEP),
        ("dim", "Presence", "True when the called region crosses the origin", "antiSMASH wraps origin"),
        ("dim", "MIBiG Accession", "Top-ranked KnownClusterBlast MIBiG 4.0 accession", None),
        ("data", "Presence", "True for every called region record", None),
    ],
    "fama_genome_taxon_function_profile_20221021.json": [
        ("dim", "Taxon ID", "Canonical CORAL Taxon.name", None),
        ("data", "Count", "source columns Score and Raw count", None),
        ("data", "Sequence Identity", "source column Identity", None),
    ],
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def v2_name(name: str) -> str:
    base, ext = name.rsplit(".", 1)
    return f"{base}_v2.{ext}"


def comment_text(context: dict[str, Any]) -> str | None:
    if context["value_type"]["oterm_ref"] != "ME:0000011":
        return None
    return context["value"].get("string_value")


def iter_variables(document: dict[str, Any]):
    for dimension in document["dim_context"]:
        for variable in dimension["typed_values"]:
            yield "dim", variable
    for variable in document["typed_values"]:
        yield "data", variable


def data_signature(document: dict[str, Any]) -> str:
    """Hash everything except names, descriptions, and Comment contexts."""
    clone = copy.deepcopy(document)
    clone.pop("name", None)
    clone.pop("description", None)
    clone["array_context"] = [c for c in clone.get("array_context", []) if comment_text(c) is None]
    for _, variable in iter_variables(clone):
        if "value_context" in variable:
            variable["value_context"] = [c for c in variable["value_context"] if comment_text(c) is None]
            if not variable["value_context"]:
                del variable["value_context"]
    return hashlib.sha256(json.dumps(clone, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def variable_label(section: str, variable: dict[str, Any], dimension_name: str | None) -> str:
    term = variable["value_type"]["term_name"]
    extras = []
    for context in variable.get("value_context", []):
        if comment_text(context) is None:
            value = context["value"]
            extras.append(
                f"{context['value_type']['term_name']} "
                f"{value.get('oterm_name') or value.get('string_value') or value.get('oterm_ref')}"
            )
    where = f"{dimension_name} dimension" if section == "dim" else "data variable"
    suffix = f" ({'; '.join(extras)})" if extras else ""
    return f"{term}{suffix} [{where}]"


def rewrite(document: dict[str, Any], rules: list[tuple[str, str, str, str | None]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    result = copy.deepcopy(document)
    pending = list(rules)
    moved: list[dict[str, Any]] = []
    for dimension in result["dim_context"] + [None]:
        section = "dim" if dimension is not None else "data"
        variables = dimension["typed_values"] if dimension is not None else result["typed_values"]
        dimension_name = dimension["data_type"]["term_name"] if dimension is not None else None
        for variable in variables:
            contexts = variable.get("value_context", [])
            comment_indexes = [i for i, c in enumerate(contexts) if comment_text(c) is not None]
            if not comment_indexes:
                continue
            if len(comment_indexes) != 1:
                raise AssertionError(f"{document['name']}: variable with several comments: {variable['value_type']}")
            index = comment_indexes[0]
            original = comment_text(contexts[index]) or ""
            term = variable["value_type"]["term_name"]
            match = None
            for rule in pending:
                if rule[0] == section and rule[1] == term and original.startswith(rule[2]):
                    match = rule
                    break
            if match is None:
                raise AssertionError(f"{document['name']}: no rule for {section} {term!r} comment {original[:60]!r}")
            pending.remove(match)
            label = match[3]
            scalar_type = variable["values"]["scalar_type"]
            if label == KEEP:
                if scalar_type in {"object_ref", "oterm_ref"}:
                    raise AssertionError(f"{document['name']}: reference variable {term!r} must not keep a comment")
                if len(original) > KEEP_MAX:
                    raise AssertionError(f"{document['name']}: comment kept verbatim is too long: {original[:60]!r}")
                continue
            if scalar_type in {"object_ref", "oterm_ref"} and label is not None:
                raise AssertionError(f"{document['name']}: reference variable {term!r} must not keep a comment")
            if label is not None and len(label) > MAX_VARIABLE_COMMENT:
                raise AssertionError(f"{document['name']}: label too long: {label!r}")
            display = variable_label(section, variable, dimension_name)
            if label is None:
                del contexts[index]
                if not contexts:
                    del variable["value_context"]
                array_prefix = display
            else:
                contexts[index] = {"value_type": dict(COMMENT_TERM), "value": {"scalar_type": "string", "string_value": label}}
                array_prefix = f"{display}, comment '{label}'"
            moved.append({"variable": display, "short_label": label, "original_comment": original})
            result["array_context"].append({
                "value_type": dict(COMMENT_TERM),
                "value": {"scalar_type": "string", "string_value": f"{array_prefix}: {original}"},
            })
    if pending:
        raise AssertionError(f"{document['name']}: unused rules {pending}")
    for _, variable in iter_variables(result):
        for context in variable.get("value_context", []):
            text = comment_text(context)
            if text is not None and len(text) > KEEP_MAX:
                raise AssertionError(f"{document['name']}: long variable comment survived: {text[:60]!r}")
    result["name"] = v2_name(document["name"])
    result["description"] = (
        f"{document['description']} Version 2 of {document['name']}: identical data; "
        "verbose variable-level comments moved to array-level comments so BERDL column names stay short."
    )
    return result, moved


def check_generic(json_path: Path, check_path: Path) -> str:
    entries = [JAVA_CLASSES, *JARS]
    with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as tmp:
        compiled = subprocess.run(["javac", "-cp", os.pathsep.join(map(str, entries)), "-d", tmp, str(CHECK_SOURCE)], cwd=ROOT, capture_output=True, text=True)
        if compiled.returncode:
            raise RuntimeError(compiled.stdout + compiled.stderr)
        run = subprocess.run(["java", "-Xmx4g", "-cp", os.pathsep.join([tmp, *map(str, entries)]), "gov.lbl.enigma.app.CheckGenericProduction", str(json_path)], cwd=ROOT, capture_output=True, text=True)
    output = (run.stdout or "") + (run.stderr or "")
    check_path.parent.mkdir(parents=True, exist_ok=True)
    check_path.write_text(output, encoding="utf-8")
    if run.returncode or "Generic is OK!" not in output or "Exception:" in output:
        raise RuntimeError(f"CheckGeneric failed for {json_path}:\n{output[-2000:]}")
    return "passed"


def write_tsv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(v1_package: Path, output: Path, skip_check: bool) -> dict[str, Any]:
    manifest = [line.strip() for line in (v1_package / "files_to_import.txt").read_text().splitlines() if line.strip().startswith("json/")]
    if sorted(Path(m).name for m in manifest) != sorted(RULES):
        raise AssertionError("v1 package JSON list differs from the release rules")
    (output / "json").mkdir(parents=True, exist_ok=True)
    (output / "check").mkdir(parents=True, exist_ok=True)
    (output / "process").mkdir(parents=True, exist_ok=True)
    (output / "validation").mkdir(parents=True, exist_ok=True)
    bricks: list[dict[str, Any]] = []
    unchanged: list[str] = []
    process_rows: list[dict[str, Any]] = []
    mapping_rows: list[dict[str, Any]] = []
    for relative in manifest:
        source = v1_package / relative
        document = json.loads(source.read_text(encoding="utf-8"))
        v2, moved = rewrite(document, RULES[source.name])
        if data_signature(document) != data_signature(v2):
            raise AssertionError(f"{source.name}: data changed during the rewrite")
        if not moved:
            # Every comment on this brick is already short: no v2 is released.
            unchanged.append(document["name"])
            continue
        target = output / "json" / v2_name(source.name)
        target.write_text(json.dumps(v2, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
        check_status = "skipped" if skip_check else check_generic(target, output / "check" / f"{target.name}.check")
        for row in moved:
            mapping_rows.append({"v2_brick": v2["name"], **row})
        process_rows.append({
            "process": "Update Data <PROCESS:0000053>",
            "person": PROCESS_PERSON,
            "campaign": PROCESS_CAMPAIGN,
            "protocol": "null",
            "date_start": RELEASE_DATE,
            "date_end": RELEASE_DATE,
            "input_objects": f"Generic: {document['name']}",
            "output_objects": f"Generic: {v2['name']}",
        })
        bricks.append({
            "v1_name": document["name"], "v2_name": v2["name"], "v1_json_sha256": sha256(source),
            "v2_json": str(target.relative_to(ROOT)), "v2_json_sha256": sha256(target),
            "variable_comments_moved": len(moved),
            "array_context_entries": len(v2["array_context"]),
            "checkgeneric": check_status,
        })
    process_path = output / "process" / "process_update_data_phenotype_v2_20261005.tsv"
    write_tsv(process_path, ["process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"], process_rows)
    write_tsv(output / "validation" / "comment_relocation_map.tsv", ["v2_brick", "variable", "short_label", "original_comment"], mapping_rows)
    (output / "files_to_import.txt").write_text("\n".join([f"json/{b['v2_name'].rsplit('.', 1)[0]}.json" for b in bricks] + [f"process/{process_path.name}"]) + "\n", encoding="utf-8")
    (output / "import_to_coral.py").write_text(
        "# Paste into the CORAL production Jupyter notebook after copying json/*.json to the\n"
        "# brick import directory and process/*.tsv to the process import directory.\n"
        "# Version-2 bricks carry the same data as the 2026-09-24 bricks; only the\n"
        "# comment placement changed. The Update Data process rows supersede each v1 brick.\n\n"
        "# ---- Cell 1: bricks\n"
        + "".join(f"toolx.upload_brick('{b['v2_name'].rsplit('.', 1)[0]}.json')\n" for b in bricks)
        + "\n# ---- Cell 2: lifecycle links (after all ten bricks exist)\n"
        f"toolx.upload_process('Update Data', '{process_path.name}')\n",
        encoding="utf-8",
    )
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "v1_package": str(v1_package.relative_to(ROOT)),
        "release_date": RELEASE_DATE,
        "bricks": bricks,
        "unchanged_v1_bricks": unchanged,
        "variable_comments_moved": len(mapping_rows),
        "max_variable_comment_length": KEEP_MAX,
        "max_replacement_label_length": MAX_VARIABLE_COMMENT,
        "process_file": str(process_path.relative_to(ROOT)),
    }
    (output / "validation" / "v2_release_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--v1-package", type=Path, default=V1_PACKAGE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--skip-checkgeneric", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.v1_package.resolve(), args.output_dir.resolve(), args.skip_checkgeneric), indent=2))


if __name__ == "__main__":
    main()
