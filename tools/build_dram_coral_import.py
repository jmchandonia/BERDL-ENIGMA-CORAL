#!/usr/bin/env python3
"""Build separate CORAL DRAM-distill fraction and Boolean pathway ndarrays."""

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
STATIC = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv"
DEFAULT_OUTPUT = ROOT / "coral_import/phenotype_predictions_20260924"
JAVA_CLASSES = Path("/h/jmc/src/java/classes")
CHECK_SOURCE = ROOT / "tools/java/gov/lbl/enigma/app/CheckGenericProduction.java"
JAVA_JARS = [
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar"),
    Path("/h/jmc/.m2/repository/org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar"),
]
TERMS = {
    "data_type": ("DA:0000076", "Microbial Phenotype Prediction", "Microbial Phenotype Prediction"),
    "genome": ("ME:0000245", "Genome", "genome"), "genome_id": ("ME:0000246", "Genome ID", "genome ID"),
    "pathway": ("ME:0000493", "Pathway", "pathway"), "category": ("ME:0000013", "Category", "category"),
    "completeness": ("ME:0000498", "Completeness", "completeness"), "presence": ("ME:0000144", "Presence", "presence"),
    "method": ("ME:0000007", "Method", "method"), "version": ("ME:0000491", "Version", "version"),
    "comment": ("ME:0000011", "Comment", "comment"), "link": ("ME:0000203", "Link", "link"),
    "data_variables_type": ("ME:0000293", "Data Variables Type", "data variables type"),
    "fraction": ("UO:0000191", "fraction", "fraction"),
}


def term(key: str) -> dict[str, str]:
    ref, display, canonical = TERMS[key]
    return {"term_name": display, "oterm_ref": ref, "oterm_name": canonical}


def prop(key: str, scalar: str, value: Any) -> dict[str, Any]:
    field = {"string": "string_value", "oterm_ref": "oterm_ref"}[scalar]
    return {"value_type": term(key), "value": {"scalar_type": scalar, field: value}}


def values(key: str, scalar: str, data: list[Any], *, units: str | None = None,
           context: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    field = {"string": "string_values", "float": "float_values", "boolean": "boolean_values", "object_ref": "object_refs"}[scalar]
    payload: dict[str, Any] = {"scalar_type": scalar, field: data}
    if scalar == "object_ref": payload["string_values"] = list(data)
    result: dict[str, Any] = {"value_type": term(key), "values": payload}
    if units: result["value_units"] = term(units)
    if context: result["value_context"] = context
    return result


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle: return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""): digest.update(block)
    return digest.hexdigest()


def parse_product(path: Path, genome_name: str) -> tuple[list[dict[str, Any]], list[str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        headers = reader.fieldnames or []
        if not headers or headers[0] != "genome" or len(headers) != 99:
            raise AssertionError(f"Unexpected DRAM product schema in {path}: {len(headers)} fields")
        source_rows = list(reader)
    if len(source_rows) != 1:
        raise AssertionError(f"Expected one DRAM product row in {path}, found {len(source_rows)}")
    source_row = source_rows[0]
    output = []
    for label in headers[1:]:
        raw = source_row[label].strip()
        group = label.split(":", 1)[0] if ":" in label else ""
        if raw in {"True", "False"}:
            kind, value = "boolean", 1 if raw == "True" else 0
        else:
            try: value = float(raw)
            except ValueError as error: raise AssertionError(f"Invalid DRAM product value in {path}, {label}: {raw!r}") from error
            if not 0 <= value <= 1: raise AssertionError(f"DRAM completeness outside 0-1 in {path}: {value}")
            kind = "fraction"
        output.append({"genome_name": genome_name, "source_genome_label": source_row["genome"],
                       "pathway": label, "source_group": group, "value_kind": kind, "value": value})
    return output, headers[1:]


def check_generic(json_path: Path, check_path: Path) -> str:
    entries = [JAVA_CLASSES, *JAVA_JARS]
    with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as temp:
        result = subprocess.run(["javac", "-cp", os.pathsep.join(map(str, entries)), "-d", temp, str(CHECK_SOURCE)],
                                cwd=ROOT, capture_output=True, text=True)
        if result.returncode: raise RuntimeError(result.stdout + result.stderr)
        result = subprocess.run(["java", "-Xmx4g", "-cp", os.pathsep.join([temp, *map(str, entries)]),
                                 "gov.lbl.enigma.app.CheckGenericProduction", str(json_path)],
                                cwd=ROOT, capture_output=True, text=True)
    check_path.parent.mkdir(parents=True, exist_ok=True); check_path.write_text(result.stdout + result.stderr)
    if result.returncode: raise AssertionError(f"CheckGeneric failed; see {check_path}")
    return "passed"


def build(args: argparse.Namespace) -> dict[str, Any]:
    inventory = read_tsv(args.inventory); genomes = {r["name"]: r for r in read_tsv(args.genome_tsv)}
    strains = {r["name"] for r in read_tsv(args.strain_tsv)}
    selected = sorted((r for r in inventory if r.get("dram_distill_product") == "1"), key=lambda r: r["genome_name"])
    normalized: list[dict[str, Any]] = []; manifest: list[dict[str, Any]] = []; pathway_axis: list[str] | None = None
    for row in selected:
        genome_name, strain_name = row["genome_name"], row["strain_name"]
        if genome_name not in genomes or strain_name not in strains or genomes[genome_name].get("strain_id") != strain_name:
            raise AssertionError(f"DRAM genome is not an exact ENIGMA-isolate Genome match: {genome_name}")
        source = Path(row["annotation_version_path"]) / "dram/distill/product.tsv"
        parsed, pathways = parse_product(source, genome_name)
        if pathway_axis is None: pathway_axis = pathways
        elif pathways != pathway_axis: raise AssertionError(f"DRAM product header drift in {source}")
        normalized.extend(parsed)
        manifest.append({"genome_name": genome_name, "strain_name": strain_name, "source_path": str(source),
                         "source_modified_date": source_file_date(source),
                         "file_size_bytes": source.stat().st_size, "sha256": sha256(source), "source_rows": 1})
    assert pathway_axis is not None
    genome_axis = [r["genome_name"] for r in selected]
    if len(genome_axis) != 1929 or len(pathway_axis) != 98: raise AssertionError(f"Unexpected DRAM shape {len(genome_axis)} x {len(pathway_axis)}")
    cells = {(r["genome_name"], r["pathway"]): r for r in normalized}
    if len(cells) != len(genome_axis) * len(pathway_axis): raise AssertionError("Duplicate or incomplete DRAM matrix")
    metadata = {}
    for row in normalized:
        key = row["pathway"]; current = (row["source_group"], row["value_kind"])
        if key in metadata and metadata[key] != current: raise AssertionError(f"DRAM pathway metadata drift: {key}")
        metadata[key] = current
    fraction_pathways = [pathway for pathway in pathway_axis if metadata[pathway][1] == "fraction"]
    boolean_pathways = [pathway for pathway in pathway_axis if metadata[pathway][1] == "boolean"]
    if len(fraction_pathways) != 32 or len(boolean_pathways) != 66:
        raise AssertionError(
            f"Unexpected DRAM value-kind partition: {len(fraction_pathways)} fraction, "
            f"{len(boolean_pathways)} boolean"
        )
    if set(fraction_pathways) & set(boolean_pathways) or set(fraction_pathways) | set(boolean_pathways) != set(pathway_axis):
        raise AssertionError("DRAM fraction and Boolean pathway axes do not partition the source headers")
    completeness = [cells[(genome, pathway)]["value"] for genome in genome_axis for pathway in fraction_pathways]
    presence = [cells[(genome, pathway)]["value"] for genome in genome_axis for pathway in boolean_pathways]
    comment = lambda text: [prop("comment", "string", text)]

    def make_document(kind: str) -> dict[str, Any]:
        if kind == "fraction":
            axis = fraction_pathways
            name = "dram_distill_genome_pathway_completeness_20260924.ndarray"
            description = "DRAM-distill metabolic pathway completeness fractions for 1,929 ENIGMA isolate genomes"
            kind_comment = (
                "This brick contains only the 32 native fraction-valued DRAM product fields; "
                "the 66 native Boolean fields are stored in the companion pathway-presence brick."
            )
            data_variables = [values(
                "completeness", "float", completeness, units="fraction",
                context=comment("Native DRAM fraction, not rescaled"),
            )]
        elif kind == "boolean":
            axis = boolean_pathways
            name = "dram_distill_genome_pathway_presence_20260924.ndarray"
            description = "DRAM-distill Boolean metabolic pathway predictions for 1,929 ENIGMA isolate genomes"
            kind_comment = (
                "This brick contains only the 66 native Boolean DRAM product fields; "
                "the 32 native fraction-valued fields are stored in the companion pathway-completeness brick."
            )
            data_variables = [values(
                "presence", "boolean", presence,
                context=comment("Native DRAM Boolean pathway prediction"),
            )]
        else:
            raise AssertionError(f"Unsupported DRAM value kind: {kind}")
        return {
            "name": name,
            "description": description,
            "data_type": term("data_type"),
            "array_context": [
                prop("data_variables_type", "oterm_ref", TERMS["data_type"][0]),
                prop("method", "string", "DRAM"),
                prop("version", "string", "1.4.6"),
                prop("link", "string", "https://genomics.lbl.gov/enigma-data/genome_processing/"),
                prop("comment", "string", (
                    "Generated by DRAM 1.4.6. The EDR runner executes DRAM.py annotate followed by "
                    "DRAM.py distill; this brick uses distill/product.tsv. The DRAM database release "
                    f"is not recorded by the runner. {kind_comment}"
                )),
            ],
            "n_dimensions": 2,
            "dim_context": [
                {"data_type": term("genome"), "size": len(genome_axis), "typed_values": [
                    values("genome_id", "object_ref", genome_axis)
                ]},
                {"data_type": term("pathway"), "size": len(axis), "typed_values": [
                    values("pathway", "string", axis),
                    values(
                        "category", "string", [metadata[pathway][0] or None for pathway in axis],
                        context=comment("Exact prefix before the first colon when the DRAM product header contains one; otherwise null"),
                    ),
                ]},
            ],
            "typed_values": data_variables,
        }

    documents = {"completeness": make_document("fraction"), "presence": make_document("boolean")}
    output = args.output_dir
    normalized_path = output / "normalized/dram_distill_genome_pathway.tsv"; manifest_path = output / "manifests/dram_source_manifest.tsv"
    schema_paths = {
        "completeness": output / "schemas/dram_distill_genome_pathway_completeness.schema.json",
        "presence": output / "schemas/dram_distill_genome_pathway_presence.schema.json",
    }
    json_paths = {
        "completeness": output / "json/dram_distill_genome_pathway_completeness_20260924.json",
        "presence": output / "json/dram_distill_genome_pathway_presence_20260924.json",
    }
    check_paths = {key: output / "check" / f"{path.name}.check" for key, path in json_paths.items()}
    report_path = output / "validation/dram_build_report.json"
    protocol_path = output / "static/Protocol_dram_20260924.tsv"; process_path = output / "process/process_dram_phenotype_prediction_20260924.tsv"
    write_tsv(normalized_path, list(normalized[0]), normalized); write_tsv(manifest_path, list(manifest[0]), manifest)
    for key, document in documents.items():
        axis = fraction_pathways if key == "completeness" else boolean_pathways
        data_variable = (
            {"name": "completeness", "id": "ME:0000498", "scalar_type": "float", "unit": "UO:0000191", "domain": [0, 1]}
            if key == "completeness"
            else {"name": "presence", "id": "ME:0000144", "scalar_type": "boolean"}
        )
        schema = {
            "brick_name": document["name"],
            "data_type": {"id": "DA:0000076", "name": "Microbial Phenotype Prediction"},
            "shape": [len(genome_axis), len(axis)],
            "dimensions": [
                {"name": "genome", "id": "ME:0000245", "variables": [
                    {"name": "genome ID", "id": "ME:0000246", "scalar_type": "object_ref", "foreign_key": "Genome.name"}
                ]},
                {"name": "pathway", "id": "ME:0000493", "variables": [
                    {"name": "pathway", "id": "ME:0000493", "source": "exact product.tsv header"},
                    {"name": "category", "id": "ME:0000013", "source": "header prefix"},
                ]},
            ],
            "data_variables": [data_variable],
            "null_semantics": "No structural value-kind nulls; zero and false remain real source predictions.",
            "uniqueness": ["genome_name", "pathway"],
            "data_variables_type_marker": "ME:0000293",
        }
        schema_paths[key].parent.mkdir(parents=True, exist_ok=True)
        schema_paths[key].write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
        json_paths[key].parent.mkdir(parents=True, exist_ok=True)
        json_paths[key].write_text(json.dumps(document, separators=(",", ":"), allow_nan=False) + "\n")
    protocol_name = "dram-distill-1.4.6-edr-product"
    if protocol_name in {r["name"] for r in read_tsv(args.protocol_tsv)}: raise AssertionError(f"Protocol already exists: {protocol_name}")
    write_tsv(protocol_path, ["name", "description", "link"], [{"name": protocol_name,
        "description": "DRAM 1.4.6 two-step annotation and distillation; native 0-1 completeness fractions and Boolean calls from distill/product.tsv are preserved in separate single-variable CORAL bricks. Exact per-genome command templates from genome_processing/scripts/run_dram.pl: `cd {dram_dir} && conda run --prefix /auto/sahara/namib/home/gtl/enigma-data-repository/genome_processing/local_apps/dram/conda/dram DRAM.py annotate -i {genome_dir}/{strain}_contigs.fasta -o annotation`; then `cd {dram_dir} && conda run --prefix /auto/sahara/namib/home/gtl/enigma-data-repository/genome_processing/local_apps/dram/conda/dram DRAM.py distill -i annotation/annotations.tsv -o distill --trna_path annotation/trnas.tsv --rrna_path annotation/rrnas.tsv`. Braces denote per-genome substitutions made by the runner. The DRAM database release is not recorded by the runner.",
        "link": "https://github.com/WrightonLabCSU/DRAM"}])
    date_start, date_end = source_file_date_range(Path(row["source_path"]) for row in manifest)
    write_tsv(process_path, ["process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"], [{
        "process": "Computation <PROCESS:0000036>", "person": PROCESS_PERSON, "campaign": PROCESS_CAMPAIGN, "protocol": protocol_name,
        "date_start": date_start, "date_end": date_end, "input_objects": ", ".join(f"Genome: {g}" for g in genome_axis),
        "output_objects": ", ".join(f"Generic: {documents[key]['name']}" for key in ("completeness", "presence"))}])
    checked = (
        {key: "skipped" for key in documents}
        if args.skip_checkgeneric
        else {key: check_generic(json_paths[key], check_paths[key]) for key in documents}
    )
    report = {"generated_utc": datetime.now(timezone.utc).isoformat(), "status": "built", "genomes": len(genome_axis), "pathways": len(pathway_axis),
              "pathways_by_value_kind": dict(sorted(Counter(metadata[p][1] for p in pathway_axis).items())),
              "brick_shapes": {"completeness": [len(genome_axis), len(fraction_pathways)], "presence": [len(genome_axis), len(boolean_pathways)]},
              "completeness_nonnull": len(completeness), "presence_nonnull": len(presence),
              "structural_nulls": {"completeness": sum(v is None for v in completeness), "presence": sum(v is None for v in presence)},
              "completeness_range": [min(v for v in completeness if v is not None), max(v for v in completeness if v is not None)],
              "presence_values": sorted({v for v in presence if v is not None}), "checkgeneric": checked,
              "review_required": ["The DRAM database release is not recorded by the EDR runner or selected product.tsv artifacts."]}
    report_path.parent.mkdir(parents=True, exist_ok=True); report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(); parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--genome-tsv", type=Path, default=STATIC / "Genome.tsv"); parser.add_argument("--strain-tsv", type=Path, default=STATIC / "Strain.tsv")
    parser.add_argument("--protocol-tsv", type=Path, default=STATIC / "Protocol.tsv"); parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--skip-checkgeneric", action="store_true"); return parser.parse_args()


if __name__ == "__main__": print(json.dumps(build(parse_args()), indent=2, sort_keys=True))
