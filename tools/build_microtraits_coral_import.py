#!/usr/bin/env python3
"""Build a source-faithful CORAL MicroTraits genome x assertion ndarray."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from phenotype_process_metadata import (
    PROCESS_CAMPAIGN,
    PROCESS_PERSON,
    source_file_date,
    source_file_date_range,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INVENTORY = ROOT / "phenotype_predictions/edr_annotation_version_inventory.tsv"
DEFAULT_GENOME_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Genome.tsv"
DEFAULT_STRAIN_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Strain.tsv"
DEFAULT_PROTOCOL_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Protocol.tsv"
DEFAULT_OUTPUT = ROOT / "coral_import/phenotype_predictions_20260924"
JAVA_CLASSES = Path("/h/jmc/src/java/classes")
CHECK_GENERIC_SOURCE = ROOT / "tools/java/gov/lbl/enigma/app/CheckGenericProduction.java"
JAVA_JARS = [
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar"),
    Path("/h/jmc/.m2/repository/org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar"),
]

HEADERS = [
    "microtrait_trait-name", "microtrait_trait-value", "microtrait_trait-displaynameshort",
    "microtrait_trait-displaynamelong", "microtrait_trait-strategy", "microtrait_trait-type",
    "microtrait_trait-granularity", "microtrait_trait-version", "microtrait_trait-displayorder",
    "microtrait_trait-value1",
]

TERMS = {
    "data_type": ("DA:0000076", "Microbial Phenotype Prediction", "Microbial Phenotype Prediction"),
    "genome": ("ME:0000245", "Genome", "genome"),
    "genome_id": ("ME:0000246", "Genome ID", "genome ID"),
    "trait": ("ME:0000492", "Trait", "trait"),
    "description": ("ME:0000202", "Description", "description"),
    "category": ("ME:0000013", "Category", "category"),
    "index": ("ME:0000468", "Index", "index"),
    "count": ("ME:0000126", "Count", "count"),
    "presence": ("ME:0000144", "Presence", "presence"),
    "method": ("ME:0000007", "Method", "method"),
    "version": ("ME:0000491", "Version", "version"),
    "comment": ("ME:0000011", "Comment", "comment"),
    "link": ("ME:0000203", "Link", "link"),
    "data_variables_type": ("ME:0000293", "Data Variables Type", "data variables type"),
    "count_unit": ("UO:0000189", "count unit", "count unit"),
}


def term(key: str) -> dict[str, str]:
    ref, display, canonical = TERMS[key]
    return {"term_name": display, "oterm_ref": ref, "oterm_name": canonical}


def scalar_property(key: str, scalar_type: str, value: Any) -> dict[str, Any]:
    field = {"string": "string_value", "oterm_ref": "oterm_ref"}[scalar_type]
    return {"value_type": term(key), "value": {"scalar_type": scalar_type, field: value}}


def typed_values(key: str, scalar_type: str, values: list[Any], *, units: str | None = None,
                 context: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    field = {"string": "string_values", "int": "int_values", "boolean": "boolean_values", "object_ref": "object_refs"}[scalar_type]
    payload: dict[str, Any] = {"scalar_type": scalar_type, field: values}
    if scalar_type == "object_ref":
        payload["string_values"] = list(values)
    result: dict[str, Any] = {"value_type": term(key), "values": payload}
    if units:
        result["value_units"] = term(units)
    if context:
        result["value_context"] = context
    return result


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_int(value: str, field: str, source: Path) -> int:
    try:
        number = float(value)
    except ValueError as error:
        raise AssertionError(f"Non-numeric {field} in {source}: {value!r}") from error
    if not number.is_integer():
        raise AssertionError(f"Non-integer {field} in {source}: {value!r}")
    return int(number)


def parse_source(source: Path, genome_name: str, expected_granularity: int) -> list[dict[str, Any]]:
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames != HEADERS:
            raise AssertionError(f"Unexpected MicroTraits columns in {source}: {reader.fieldnames}")
        output = []
        for row in reader:
            granularity = parse_int(row["microtrait_trait-granularity"], "granularity", source)
            display_order = parse_int(row["microtrait_trait-displayorder"], "displayorder", source)
            value = parse_int(row["microtrait_trait-value"], "value", source)
            value1 = parse_int(row["microtrait_trait-value1"], "value1", source)
            if granularity != expected_granularity:
                raise AssertionError(f"MicroTraits granularity mismatch in {source}: {granularity}")
            value_type = row["microtrait_trait-type"]
            if value_type not in {"count", "binary"}:
                raise AssertionError(f"Unexpected MicroTraits value type in {source}: {value_type!r}")
            if value < 0 or value1 < 0:
                raise AssertionError(f"Negative MicroTraits source value in {source}: {row}")
            if value_type == "count" and value != value1:
                raise AssertionError(f"MicroTraits count value/value1 mismatch in {source}: {row}")
            if value_type == "binary" and value1 not in {0, 1}:
                raise AssertionError(f"Invalid MicroTraits binary value1 in {source}: {value1}")
            output.append({
                "genome_name": genome_name,
                "granularity": granularity,
                "display_order": display_order,
                "trait_name": row["microtrait_trait-name"],
                "display_name_short": row["microtrait_trait-displaynameshort"],
                "display_name_long": row["microtrait_trait-displaynamelong"],
                "strategy": row["microtrait_trait-strategy"],
                "value_type": value_type,
                "source_version": row["microtrait_trait-version"],
                "value": value if value_type == "count" else value1,
                "source_value": value,
                "source_value1": value1,
            })
    return output


def run_checkgeneric(json_path: Path, check_path: Path) -> str:
    entries = [JAVA_CLASSES, *JAVA_JARS]
    missing = [str(path) for path in entries if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing Java classpath entries: {missing}")
    check_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as temp_dir:
        compiled = subprocess.run(
            ["javac", "-cp", os.pathsep.join(map(str, entries)), "-d", temp_dir, str(CHECK_GENERIC_SOURCE)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if compiled.returncode:
            raise RuntimeError(compiled.stdout + compiled.stderr)
        checked = subprocess.run(
            ["java", "-Xmx4g", "-cp", os.pathsep.join([temp_dir, *map(str, entries)]),
             "gov.lbl.enigma.app.CheckGenericProduction", str(json_path)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
    check_path.write_text(checked.stdout + checked.stderr, encoding="utf-8")
    if checked.returncode:
        raise AssertionError(f"CheckGeneric failed; see {check_path}")
    return "passed"


def build(args: argparse.Namespace) -> dict[str, Any]:
    inventory = read_tsv(args.inventory)
    genomes = {row["name"]: row for row in read_tsv(args.genome_tsv)}
    strains = {row["name"] for row in read_tsv(args.strain_tsv)}
    selected = sorted((row for row in inventory if row.get("microtrait_all_three_granularities") == "1"),
                      key=lambda row: row["genome_name"])
    normalized: list[dict[str, Any]] = []
    source_manifest: list[dict[str, Any]] = []
    for selected_row in selected:
        genome_name = selected_row["genome_name"]
        strain_name = selected_row["strain_name"]
        genome = genomes.get(genome_name)
        if genome is None or strain_name not in strains or genome.get("strain_id") != strain_name:
            raise AssertionError(f"MicroTraits genome is not an exact ENIGMA-isolate Genome match: {genome_name}")
        version_path = Path(selected_row["annotation_version_path"])
        for level in (1, 2, 3):
            source = version_path / "microtrait" / f"trait_counts_atgranularity{level}.tsv"
            rows = parse_source(source, genome_name, level)
            normalized.extend(rows)
            source_manifest.append({
                "genome_name": genome_name, "strain_name": strain_name, "granularity": level,
                "source_path": str(source), "source_modified_date": source_file_date(source),
                "file_size_bytes": source.stat().st_size,
                "sha256": sha256(source), "source_rows": len(rows),
            })

    metadata_fields = [
        "granularity", "display_order", "trait_name", "display_name_short", "display_name_long",
        "strategy", "value_type", "source_version",
    ]
    metadata_by_key: dict[tuple[int, int, str], tuple[Any, ...]] = {}
    value_by_key: dict[tuple[str, int, int, str], int] = {}
    for row in normalized:
        key = (row["granularity"], row["display_order"], row["trait_name"])
        metadata = tuple(row[field] for field in metadata_fields)
        if key in metadata_by_key and metadata_by_key[key] != metadata:
            raise AssertionError(f"MicroTraits assertion metadata drift for {key}")
        metadata_by_key[key] = metadata
        cell_key = (row["genome_name"], *key)
        if cell_key in value_by_key:
            raise AssertionError(f"Duplicate MicroTraits cell: {cell_key}")
        value_by_key[cell_key] = row["value"]
    assertion_axis = [dict(zip(metadata_fields, metadata_by_key[key])) for key in sorted(metadata_by_key)]
    genome_axis = [row["genome_name"] for row in selected]
    if len(genome_axis) != 1985 or len(assertion_axis) != 326:
        raise AssertionError(f"Unexpected MicroTraits shape: {len(genome_axis)} x {len(assertion_axis)}")
    expected_cells = len(genome_axis) * len(assertion_axis)
    if len(value_by_key) != expected_cells:
        raise AssertionError(f"Incomplete MicroTraits dense source matrix: {len(value_by_key)} != {expected_cells}")
    versions = {row["source_version"] for row in assertion_axis}
    if versions != {"production"}:
        raise AssertionError(f"Unexpected MicroTraits source vocabulary versions: {versions}")

    scientific_axis_keys = {
        (assertion["granularity"], assertion["trait_name"])
        for assertion in assertion_axis
    }
    if len(scientific_axis_keys) != len(assertion_axis):
        raise AssertionError("MicroTraits granularity plus trait name is not a unique assertion key")

    count_axis = [assertion for assertion in assertion_axis if assertion["value_type"] == "count"]
    presence_axis = [assertion for assertion in assertion_axis if assertion["value_type"] == "binary"]

    def measured_values(axis: list[dict[str, Any]]) -> list[int]:
        return [
            value_by_key[(genome_name, assertion["granularity"], assertion["display_order"], assertion["trait_name"])]
            for genome_name in genome_axis
            for assertion in axis
        ]

    counts = measured_values(count_axis)
    presences = measured_values(presence_axis)

    comment = lambda text: [scalar_property("comment", "string", text)]
    def make_document(name: str, description: str, axis: list[dict[str, Any]],
                      data_variable: dict[str, Any]) -> dict[str, Any]:
        return {
            "name": name,
            "description": description,
            "data_type": term("data_type"),
            "array_context": [
                scalar_property("data_variables_type", "oterm_ref", TERMS["data_type"][0]),
                scalar_property("method", "string", "microTrait"),
                scalar_property("version", "string", "1.0.0"),
                scalar_property("link", "string", "https://genomics.lbl.gov/enigma-data/genome_processing/"),
                scalar_property("comment", "string", "Generated by microTrait 1.0.0 at Git commit 2b0897cf3714420bd2426ab635e036a0c63c0e57 in protein mode; growth-rate and optimal-temperature prediction were disabled. The source trait-vocabulary label is production."),
            ],
            "n_dimensions": 2,
            "dim_context": [
                {"data_type": term("genome"), "size": len(genome_axis), "typed_values": [typed_values("genome_id", "object_ref", genome_axis)]},
                {"data_type": term("trait"), "size": len(axis), "typed_values": [
                    typed_values("trait", "string", [row["trait_name"] for row in axis]),
                    typed_values("description", "string", [row["display_name_short"] for row in axis], context=comment("MicroTraits source field microtrait_trait-displaynameshort")),
                    typed_values("description", "string", [row["display_name_long"] for row in axis], context=comment("MicroTraits source field microtrait_trait-displaynamelong")),
                    typed_values("category", "string", [row["strategy"] for row in axis], context=comment("MicroTraits source field microtrait_trait-strategy")),
                    typed_values("index", "int", [row["granularity"] for row in axis], units="count_unit", context=comment("MicroTraits source field microtrait_trait-granularity")),
                ]},
            ],
            "typed_values": [data_variable],
        }

    count_document = make_document(
        "microtraits_genome_trait_asserted_rule_count_production_20260924.ndarray",
        "MicroTraits asserted-rule counts for count-valued traits at all three source granularities for 1,985 ENIGMA isolate genomes",
        count_axis,
        typed_values(
            "count", "int", counts, units="count_unit",
            context=comment("Number of asserted MicroTraits rules mapped to this trait"),
        ),
    )
    presence_document = make_document(
        "microtraits_genome_trait_presence_production_20260924.ndarray",
        "MicroTraits binary phenotype predictions at all three source granularities for 1,985 ENIGMA isolate genomes",
        presence_axis,
        typed_values(
            "presence", "boolean", presences,
            context=comment("MicroTraits binary trait call; false means zero asserted mapped rules and true means at least one asserted mapped rule"),
        ),
    )

    output = args.output_dir
    normalized_path = output / "normalized/microtraits_genome_trait.tsv"
    manifest_path = output / "manifests/microtraits_source_manifest.tsv"
    count_schema_path = output / "schemas/microtraits_genome_trait_asserted_rule_count.schema.json"
    presence_schema_path = output / "schemas/microtraits_genome_trait_presence.schema.json"
    count_json_path = output / "json/microtraits_genome_trait_asserted_rule_count_production_20260924.json"
    presence_json_path = output / "json/microtraits_genome_trait_presence_production_20260924.json"
    count_check_path = output / "check" / f"{count_json_path.name}.check"
    presence_check_path = output / "check" / f"{presence_json_path.name}.check"
    report_path = output / "validation/microtraits_build_report.json"
    protocol_path = output / "static/Protocol_microtraits_20260924.tsv"
    process_path = output / "process/process_microtraits_phenotype_prediction_20260924.tsv"
    write_tsv(normalized_path, list(normalized[0]), normalized)
    write_tsv(manifest_path, list(source_manifest[0]), source_manifest)
    def make_schema(document: dict[str, Any], axis: list[dict[str, Any]],
                    data_variable: dict[str, Any]) -> dict[str, Any]:
        return {
        "brick_name": document["name"], "data_type": {"id": "DA:0000076", "name": "Microbial Phenotype Prediction"},
        "shape": [len(genome_axis), len(axis)],
        "dimensions": [
            {"name": "genome", "id": "ME:0000245", "variables": [{"name": "genome ID", "id": "ME:0000246", "scalar_type": "object_ref", "foreign_key": "Genome.name"}]},
            {"name": "trait", "id": "ME:0000492", "variables": [
                {"name": "trait", "id": "ME:0000492", "scalar_type": "string", "source": "microtrait_trait-name"},
                {"name": "description", "id": "ME:0000202", "scalar_type": "string", "source": "microtrait_trait-displaynameshort"},
                {"name": "description", "id": "ME:0000202", "scalar_type": "string", "source": "microtrait_trait-displaynamelong"},
                {"name": "category", "id": "ME:0000013", "scalar_type": "string", "source": "microtrait_trait-strategy"},
                {"name": "index", "id": "ME:0000468", "scalar_type": "int", "unit": "UO:0000189", "source": "microtrait_trait-granularity", "allowed_values": [1, 2, 3]},
            ]},
        ],
        "data_variables": [data_variable],
        "null_semantics": "The source matrix is dense for this value type; source binary zero is false, not null.",
        "uniqueness": ["genome_name", "granularity", "trait_name"],
        "heterogeneous_data_variables_marker": "ME:0000293",
        }

    count_schema = make_schema(count_document, count_axis, {
        "name": "count", "id": "ME:0000126", "scalar_type": "int", "unit": "UO:0000189",
        "meaning": "Number of asserted MicroTraits rules mapped to the trait",
    })
    presence_schema = make_schema(presence_document, presence_axis, {
        "name": "presence", "id": "ME:0000144", "scalar_type": "boolean",
        "meaning": "MicroTraits binary trait call derived by thresholding the asserted mapped-rule count at one",
    })
    count_schema_path.parent.mkdir(parents=True, exist_ok=True)
    count_schema_path.write_text(json.dumps(count_schema, indent=2, sort_keys=True) + "\n")
    presence_schema_path.write_text(json.dumps(presence_schema, indent=2, sort_keys=True) + "\n")
    count_json_path.parent.mkdir(parents=True, exist_ok=True)
    count_json_path.write_text(json.dumps(count_document, separators=(",", ":"), allow_nan=False) + "\n")
    presence_json_path.write_text(json.dumps(presence_document, separators=(",", ":"), allow_nan=False) + "\n")

    protocol_name = "microtrait-1.0.0-production-vocabulary"
    if protocol_name in {row["name"] for row in read_tsv(args.protocol_tsv)}:
        raise AssertionError(f"Protocol already exists: {protocol_name}")
    write_tsv(protocol_path, ["name", "description", "link"], [{
        "name": protocol_name,
        "description": "microTrait 1.0.0 at Git commit 2b0897cf3714420bd2426ab635e036a0c63c0e57, run with R 4.5.2 in single-genome protein mode. Exact per-genome command template from genome_processing/scripts/run_microtrait.pl: `conda run --prefix /auto/sahara/namib/home/gtl/enigma-data-repository/genome_processing/local_apps/microtrait/conda/microtrait Rscript {temporary_run_microtrait.R} {genome_dir}/{strain}_Prodigal_proteins.faa {genome_dir}/microtrait {genome_id}`. The generated R script calls `extract.traits(protein_file, type = \"protein\", growthrate_predict = FALSE, optimalT_predict = FALSE)`. Braces denote runtime substitutions. Trait vocabulary version `production` is preserved. Count-valued traits report the number of asserted MicroTraits rules mapped to the trait; binary calls threshold that rule count at one. These value types are stored in separate single-variable CORAL bricks.",
        "link": "https://github.com/ukaraoz/microtrait/tree/2b0897cf3714420bd2426ab635e036a0c63c0e57",
    }])
    date_start, date_end = source_file_date_range(Path(row["source_path"]) for row in source_manifest)
    write_tsv(process_path, ["process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"], [{
        "process": "Computation <PROCESS:0000036>", "person": PROCESS_PERSON, "campaign": PROCESS_CAMPAIGN, "protocol": protocol_name,
        "date_start": date_start, "date_end": date_end,
        "input_objects": ", ".join(f"Genome: {name}" for name in genome_axis),
        "output_objects": f"Generic: {count_document['name']}, Generic: {presence_document['name']}",
    }])

    check_status = (
        {"count": "skipped", "presence": "skipped"}
        if args.skip_checkgeneric
        else {
            "count": run_checkgeneric(count_json_path, count_check_path),
            "presence": run_checkgeneric(presence_json_path, presence_check_path),
        }
    )
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(), "status": "built",
        "genomes": len(genome_axis), "assertions": len(assertion_axis),
        "brick_shapes": {"count": [len(genome_axis), len(count_axis)], "presence": [len(genome_axis), len(presence_axis)]},
        "assertions_by_granularity": dict(sorted(Counter(row["granularity"] for row in assertion_axis).items())),
        "assertions_by_value_type": dict(sorted(Counter(row["value_type"] for row in assertion_axis).items())),
        "source_rows": len(normalized), "source_versions": sorted(versions),
        "binary_rows_with_distinct_source_value_and_value1": sum(
            row["value_type"] == "binary" and row["source_value"] != row["source_value1"] for row in normalized
        ),
        "count_source_value_value1_mismatches": 0,
        "count_nonnull": len(counts), "presence_nonnull": len(presences),
        "structural_nulls": {"count": 0, "presence": 0},
        "count_range": [min(counts), max(counts)],
        "presence_values": sorted(set(presences)), "checkgeneric": check_status,
        "review_required": [],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--genome-tsv", type=Path, default=DEFAULT_GENOME_TSV)
    parser.add_argument("--strain-tsv", type=Path, default=DEFAULT_STRAIN_TSV)
    parser.add_argument("--protocol-tsv", type=Path, default=DEFAULT_PROTOCOL_TSV)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--skip-checkgeneric", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(build(parse_args()), indent=2, sort_keys=True))
