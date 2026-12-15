#!/usr/bin/env python3
"""Normalize FAMA profiles and build the CORAL genome x taxon x function brick.

The aggregate workbook is the scientific source.  ``proteins_list.txt`` is
hashed as supporting hit-level evidence but is not collapsed into a single
function description because one function can have multiple source descriptions.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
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

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INVENTORY = ROOT / "phenotype_predictions/edr_annotation_version_inventory.tsv"
DEFAULT_TAXON_CROSSWALK = ROOT / "coral_import/phenotype_predictions_20260924/mappings/fama_taxon_crosswalk.tsv"
DEFAULT_GENOME_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Genome.tsv"
DEFAULT_STRAIN_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Strain.tsv"
DEFAULT_TAXON_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Taxon.tsv"
DEFAULT_TAXON_ADDITIONS = ROOT / "coral_import/phenotype_predictions_20260924/static/Taxon_fama_additions.tsv"
DEFAULT_OUTPUT = ROOT / "coral_import/phenotype_predictions_20260924"
DEFAULT_KBASE_FAMA_BATCH = Path(
    "/scratch/jmc/enigma-data-repository/genome_processing/"
    "kbase_analysis_output/fama/enigma-batch-220610"
)

JAVA_CLASSES = Path("/h/jmc/src/java/classes")
CHECK_GENERIC_SOURCE = ROOT / "tools/java/gov/lbl/enigma/app/CheckGenericProduction.java"
JAVA_JARS = [
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar"),
    Path("/h/jmc/.m2/repository/com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar"),
    Path("/h/jmc/.m2/repository/org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar"),
]

FUNCTION_HEADER = re.compile(r"^(.+)\.(1|2|3)\.(Score|Identity|Raw count)$")
EXPECTED_MEASURE_ORDINALS = {"Score": "1", "Identity": "2", "Raw count": "3"}
RANK_ORDER = {name: index for index, name in enumerate((
    "norank", "superkingdom", "phylum", "class", "order", "family", "genus", "species"
))}


TERMS: dict[str, tuple[str, str, str]] = {
    "data_type": ("DA:0000076", "Microbial Phenotype Prediction", "Microbial Phenotype Prediction"),
    "genome": ("ME:0000245", "Genome", "genome"),
    "genome_id": ("ME:0000246", "Genome ID", "genome ID"),
    "taxon": ("ME:0000045", "Taxon", "taxon"),
    "taxon_id": ("ME:0000047", "Taxon ID", "taxon ID"),
    "taxon_name": ("ME:0000046", "Taxon Name", "taxon name"),
    "taxonomic_level": ("ME:0000090", "Taxonomic Level", "taxonomic level"),
    "function": ("ME:0000494", "Function", "function"),
    "count": ("ME:0000126", "Count", "count"),
    "protein": ("ME:0000066", "Protein", "protein"),
    "sequence_identity": ("ME:0000429", "Sequence Identity", "sequence identity"),
    "method": ("ME:0000007", "Method", "method"),
    "version": ("ME:0000491", "Version", "version"),
    "comment": ("ME:0000011", "Comment", "comment"),
    "link": ("ME:0000203", "Link", "link"),
    "data_variables_type": ("ME:0000293", "Data Variables Type", "data variables type"),
    "context": ("ME:0000001", "Context", "context"),
    "count_unit": ("UO:0000189", "count unit", "count unit"),
    "percent": ("UO:0000187", "percent", "percent"),
}


def term(key: str) -> dict[str, str]:
    ref, display, canonical = TERMS[key]
    return {"term_name": display, "oterm_ref": ref, "oterm_name": canonical}


def scalar_property(key: str, scalar_type: str, value: Any) -> dict[str, Any]:
    value_key = {"string": "string_value", "oterm_ref": "oterm_ref"}[scalar_type]
    return {"value_type": term(key), "value": {"scalar_type": scalar_type, value_key: value}}


def typed_values(
    key: str,
    scalar_type: str,
    values: list[Any],
    *,
    units: str | None = None,
    context: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    value_key = {
        "string": "string_values",
        "int": "int_values",
        "float": "float_values",
        "object_ref": "object_refs",
        "oterm_ref": "oterm_refs",
    }[scalar_type]
    value_doc: dict[str, Any] = {"scalar_type": scalar_type, value_key: values}
    if scalar_type in {"object_ref", "oterm_ref"}:
        value_doc["string_values"] = list(values)
    result: dict[str, Any] = {"value_type": term(key), "values": value_doc}
    if units:
        result["value_units"] = term(units)
    if context:
        result["value_context"] = context
    return result


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_number(value: object, *, integer: bool, field: str, source: Path) -> int | float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise AssertionError(f"Non-numeric {field} in {source}: {value!r}") from error
    if integer:
        if not number.is_integer():
            raise AssertionError(f"Non-integer {field} in {source}: {value!r}")
        return int(number)
    return number


def parse_workbook(
    workbook_path: Path,
    genome_name: str,
    taxon_lookup: dict[tuple[str, str], dict[str, str]],
) -> tuple[list[dict[str, Any]], set[str]]:
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    if len(workbook.worksheets) != 1:
        raise AssertionError(f"Expected one FAMA worksheet in {workbook_path}")
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    try:
        headers = list(next(rows))
        blank_row = list(next(rows))
    except StopIteration as error:
        raise AssertionError(f"Incomplete FAMA workbook {workbook_path}") from error
    if headers[:3] != [None, ".Rank", ".Taxon name"]:
        raise AssertionError(f"Unexpected FAMA leading headers in {workbook_path}: {headers[:3]}")
    if any(value is not None for value in blank_row):
        raise AssertionError(f"Expected blank second FAMA row in {workbook_path}")

    columns: dict[str, dict[str, int]] = {}
    for index, header in enumerate(headers[3:], start=3):
        if not isinstance(header, str):
            raise AssertionError(f"Blank/non-string FAMA function header in {workbook_path}: {header!r}")
        match = FUNCTION_HEADER.fullmatch(header)
        if not match:
            raise AssertionError(f"Unexpected FAMA function header in {workbook_path}: {header!r}")
        function, ordinal, measure = match.groups()
        if ordinal != EXPECTED_MEASURE_ORDINALS[measure]:
            raise AssertionError(f"Unexpected FAMA measure ordinal in {workbook_path}: {header!r}")
        if measure in columns.setdefault(function, {}):
            raise AssertionError(f"Duplicate FAMA function measure in {workbook_path}: {header!r}")
        columns[function][measure] = index
    if not columns or any(set(measures) != set(EXPECTED_MEASURE_ORDINALS) for measures in columns.values()):
        raise AssertionError(f"Incomplete FAMA function triplet in {workbook_path}")

    output: list[dict[str, Any]] = []
    seen_taxa: set[tuple[str, str]] = set()
    for values in rows:
        rank = "" if len(values) < 2 or values[1] is None else str(values[1]).strip()
        source_taxon = "" if len(values) < 3 or values[2] is None else str(values[2]).strip()
        if not rank and not source_taxon and all(value is None for value in values[3:]):
            continue
        taxon_key = (rank, source_taxon)
        if taxon_key in seen_taxa:
            raise AssertionError(f"Duplicate FAMA rank/taxon in {workbook_path}: {taxon_key}")
        seen_taxa.add(taxon_key)
        if taxon_key not in taxon_lookup:
            raise AssertionError(f"FAMA taxon absent from approved crosswalk: {taxon_key}")
        mapping = taxon_lookup[taxon_key]
        for function, measures in columns.items():
            score = parse_number(values[measures["Score"]], integer=True, field="Score", source=workbook_path)
            raw_count = parse_number(values[measures["Raw count"]], integer=True, field="Raw count", source=workbook_path)
            identity = parse_number(values[measures["Identity"]], integer=False, field="Identity", source=workbook_path)
            if score != raw_count:
                raise AssertionError(
                    f"FAMA Score/Raw count mismatch in {workbook_path}, {taxon_key}, {function}: {score!r} != {raw_count!r}"
                )
            if score is not None and score < 0:
                raise AssertionError(f"Negative FAMA protein count in {workbook_path}")
            if identity is not None and not 0 <= identity <= 100:
                raise AssertionError(f"FAMA identity outside 0-100 in {workbook_path}: {identity}")
            # FAMA writes Identity as the hit-weighted mean identity of the hits
            # assigned to the node, and leaves 0.0 when no identity is attached
            # to that node/function (composite multi-function hits).  A zero
            # identity with a positive protein count is undefined, not measured.
            source_identity = identity
            identity_undefined = score is not None and score > 0 and identity == 0
            if identity_undefined:
                identity = None
            output.append({
                "genome_name": genome_name,
                "source_rank": rank,
                "source_taxon_name": source_taxon,
                "target_taxon_name": mapping["target_taxon_name"] or None,
                "rank_oterm_id": mapping["rank_oterm_id"],
                "rank_oterm_name": mapping["rank_oterm_name"],
                "function": function,
                "protein_count": score,
                "sequence_identity_percent": identity,
                "source_score": score,
                "source_raw_count": raw_count,
                "source_identity": source_identity,
                "identity_undefined": int(identity_undefined),
            })
    workbook.close()
    return output, set(columns)


def parse_kbase_fama_run(batch_dir: Path) -> list[dict[str, Any]]:
    """Recover the exact KBase Fama input set and mapped-sequence counts."""
    report_path = batch_dir / "fama_report.html"
    manifest_path = batch_dir / "manifest.tsv"
    report_text = report_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r'Input object: <a href="https://narrative\.kbase\.us/#dataview/([^"]+)">([^<]+)</a></h4>\s*'
        r'<p>Total number of input sequences: (\d+)</p>\s*'
        r'<p>Number of mapped sequences: (\d+)</p>'
    )
    report_rows = pattern.findall(report_text)
    if len(report_rows) != 22:
        raise AssertionError(f"Expected 22 KBase Fama inputs in {report_path}, found {len(report_rows)}")
    observed_refs = {row[0] for row in report_rows}
    expected_refs = {f"125042/{object_id}/1" for object_id in range(3, 25)}
    if observed_refs != expected_refs:
        raise AssertionError(
            f"Unexpected KBase Fama input-object set in {report_path}: "
            f"missing={sorted(expected_refs - observed_refs)}, extra={sorted(observed_refs - expected_refs)}"
        )

    genome_manifest_rows: dict[str, list[dict[str, str]]] = {}
    for row in read_tsv(manifest_path):
        if row.get("Data Type") == "Genome" and row.get("Inputs", "").startswith("KBase:"):
            genome_manifest_rows.setdefault(row["Isolate ID"], []).append(row)

    output: list[dict[str, Any]] = []
    for object_ref, object_name, total_sequences, mapped_sequences in report_rows:
        if not object_name.endswith(".genome"):
            raise AssertionError(f"Unexpected KBase Fama input name: {object_name}")
        strain_name = object_name.removesuffix(".genome")
        matches = genome_manifest_rows.get(strain_name, [])
        if len(matches) != 1:
            raise AssertionError(
                f"Expected one KBase-backed Genome manifest row for {strain_name}, found {len(matches)}"
            )
        parts = Path(matches[0]["File Name"]).parts
        if len(parts) < 4 or parts[1] != "assembliesAndAnnotations":
            raise AssertionError(f"Unexpected Genome path in KBase Fama manifest: {matches[0]['File Name']}")
        output.append({
            "strain_name": strain_name,
            "genome_name": parts[2],
            "kbase_input_object": object_ref,
            "kbase_input_name": object_name,
            "total_input_sequences": int(total_sequences),
            "mapped_sequences": int(mapped_sequences),
        })
    if len({row["genome_name"] for row in output}) != len(output):
        raise AssertionError("Duplicate Genome resolved from KBase Fama inputs")
    return sorted(output, key=lambda row: row["genome_name"])


def build(args: argparse.Namespace) -> dict[str, Any]:
    inventory = read_tsv(args.inventory)
    genome_rows = read_tsv(args.genome_tsv)
    strain_rows = read_tsv(args.strain_tsv)
    current_taxa = {row["name"] for row in read_tsv(args.taxon_tsv)}
    staged_taxa = {row["name"] for row in read_tsv(args.taxon_additions)}
    genome_by_name = {row["name"]: row for row in genome_rows}
    strain_names = {row["name"] for row in strain_rows}
    protocol_name = "fama-genome-profiling-1.1.1-nitrogen-1.5"
    protocol_tsv = args.output_dir / "static" / "Protocol_fama_20260924.tsv"
    process_tsv = args.output_dir / "process" / "process_fama_functional_taxonomic_profiling_20260924.tsv"
    # Keep the family fragment separate; the package-level files_to_import.txt
    # is assembled across all completed predictor builders.
    files_to_import = args.output_dir / "files_to_import_fama.txt"
    crosswalk_rows = read_tsv(args.taxon_crosswalk)
    taxon_lookup = {(row["source_rank"], row["source_taxon_name"]): row for row in crosswalk_rows}
    if len(taxon_lookup) != 68:
        raise AssertionError(f"Expected 68 FAMA taxon mappings, found {len(taxon_lookup)}")

    inventory_by_genome = {row["genome_name"]: row for row in inventory}
    kbase_run = parse_kbase_fama_run(args.kbase_fama_batch)
    if sum(row["mapped_sequences"] > 0 for row in kbase_run) != 20:
        raise AssertionError("Expected 20 mapped and 2 zero-hit genomes in the KBase Fama run")

    batch_report_path = args.kbase_fama_batch / "fama_report.html"
    batch_zip_path = args.kbase_fama_batch / "Fama_result.zip"
    batch_report_link = (
        "https://genomics.lbl.gov/enigma-data/genome_processing/"
        "kbase_analysis_output/fama/enigma-batch-220610/fama_report.html"
    )
    source_paths = [batch_report_path, batch_zip_path]
    report_sha256 = sha256(batch_report_path)

    normalized: list[dict[str, Any]] = []
    source_manifest: list[dict[str, Any]] = []
    functions: set[str] = set()
    for run_row in kbase_run:
        genome_name = run_row["genome_name"]
        strain_name = run_row["strain_name"]
        genome = genome_by_name.get(genome_name)
        if genome is None:
            raise AssertionError(f"FAMA genome is absent from current CORAL Genome names: {genome_name}")
        if strain_name not in strain_names or genome["strain_id"] != strain_name:
            raise AssertionError(f"FAMA genome/ENIGMA isolate mismatch: {genome_name}, {strain_name}, {genome}")
        base_link = genome["link"].rstrip("/")
        inventory_row = inventory_by_genome.get(genome_name)
        workbook_path: Path | None = None
        proteins_path: Path | None = None
        if run_row["mapped_sequences"] > 0:
            if inventory_row is None or inventory_row.get("fama_profile") != "1":
                raise AssertionError(f"Mapped KBase Fama input lacks an EDR workbook: {genome_name}")
            version_path = Path(inventory_row["annotation_version_path"])
            workbooks = sorted(version_path.glob("fama/*genome_function_taxonomy_profile*.xlsx"))
            if len(workbooks) != 1:
                raise AssertionError(f"Expected one FAMA workbook for {genome_name}, found {len(workbooks)}")
            workbook_path = workbooks[0]
            proteins_path = version_path / "fama" / "proteins_list.txt"
            if not proteins_path.is_file():
                raise AssertionError(f"Missing FAMA proteins_list evidence: {proteins_path}")
            source_paths.extend((workbook_path, proteins_path))
            parsed, workbook_functions = parse_workbook(workbook_path, genome_name, taxon_lookup)
            functions.update(workbook_functions)
            normalized.extend(parsed)
        elif inventory_row is None:
            raise AssertionError(f"Zero-hit KBase Fama input is absent from EDR inventory: {genome_name}")

        source_manifest.append({
            "genome_name": genome_name,
            "strain_name": strain_name,
            "coral_genome_link": base_link,
            "kbase_input_object": run_row["kbase_input_object"],
            "kbase_input_name": run_row["kbase_input_name"],
            "kbase_total_input_sequences": run_row["total_input_sequences"],
            "kbase_mapped_sequences": run_row["mapped_sequences"],
            "kbase_report_edr_link": batch_report_link,
            "kbase_report_modified_date": source_file_date(batch_report_path),
            "kbase_report_sha256": report_sha256,
            "workbook_edr_link": f"{base_link}/fama/{workbook_path.name}" if workbook_path else "",
            "workbook_file_name": workbook_path.name if workbook_path else "",
            "workbook_modified_date": source_file_date(workbook_path) if workbook_path else "",
            "workbook_size_bytes": workbook_path.stat().st_size if workbook_path else "",
            "workbook_sha256": sha256(workbook_path) if workbook_path else "",
            "proteins_list_edr_link": f"{base_link}/fama/proteins_list.txt" if proteins_path else "",
            "proteins_list_modified_date": source_file_date(proteins_path) if proteins_path else "",
            "proteins_list_size_bytes": proteins_path.stat().st_size if proteins_path else "",
            "proteins_list_sha256": sha256(proteins_path) if proteins_path else "",
            "tool_version": "1.1.1",
            "reference_data_version": "1.5",
            "version_mapping_basis": "KBase Fama output bundle; tool/data versions inferred from the last upstream FamaProfiling release before the 2022-10-21 bundle creation date and the matching nitrogen/proteincount output schema",
            "inclusion_status": "include_with_predictions" if workbook_path else "include_completed_zero_hit",
        })

    if len(functions) != 32:
        raise AssertionError(f"Expected 32 FAMA functions, found {len(functions)}")
    taxon_axis = sorted(
        crosswalk_rows,
        key=lambda row: (RANK_ORDER[row["source_rank"]], row["source_taxon_name"].casefold(), row["source_taxon_name"]),
    )
    genome_axis = [row["genome_name"] for row in source_manifest]
    function_axis = sorted(functions, key=lambda value: (value.casefold(), value))
    cell_by_key = {
        (row["genome_name"], row["source_rank"], row["source_taxon_name"], row["function"]): row
        for row in normalized
    }
    if len(cell_by_key) != len(normalized):
        raise AssertionError("Duplicate normalized FAMA genome/taxon/function cell")

    # CORAL HNDArray JSON encodes each data variable as one flat row-major
    # vector.  The declared dimension sizes reconstruct genome x taxon x
    # function; nested JSON arrays are not part of the KBaseGenerics wire type.
    counts: list[int | None] = []
    identities: list[float | None] = []
    for genome_name in genome_axis:
        for taxon in taxon_axis:
            for function in function_axis:
                row = cell_by_key.get((genome_name, taxon["source_rank"], taxon["source_taxon_name"], function))
                counts.append(None if row is None else row["protein_count"])
                identities.append(None if row is None else row["sequence_identity_percent"])

    taxon_object_refs = [row["target_taxon_name"] or None for row in taxon_axis]
    unresolved = sorted({value for value in taxon_object_refs if value is not None} - current_taxa - staged_taxa)
    if unresolved:
        raise AssertionError(f"Unresolved FAMA Taxon object refs: {unresolved}")
    rank_refs = [row["rank_oterm_id"] for row in taxon_axis]
    rank_names = [row["rank_oterm_name"] for row in taxon_axis]
    context_protein = [scalar_property("context", "oterm_ref", TERMS["protein"][0])]
    source_count_context = [scalar_property("comment", "string", "source columns Score and Raw count; equality verified for every non-null cell. Counts at each taxonomic level are hierarchical aggregates; select one level rather than summing across levels")]
    source_identity_context = [scalar_property("comment", "string", "source column Identity: hit-count-weighted mean percent identity of the FAMA hits assigned to the taxon and function; native 0-100 percent scale. Null where the source wrote 0 with a positive protein count, which FAMA emits for composite multi-function hits and is undefined rather than measured")]
    taxon_id_context = [scalar_property("comment", "string", "Canonical CORAL Taxon.name; null for the FAMA Unknown row and for FAMA 'Unclassified <taxon>' rows, which are remainder buckets of proteins assigned to the parent taxon and no deeper rather than NCBI unclassified taxa. The exact FAMA label is in taxon name")]
    document = {
        "name": "fama_genome_taxon_function_profile_20221021.ndarray",
        "description": "KBase Fama-predicted taxonomically resolved protein-function counts and sequence identities for 22 ENIGMA isolate genomes, including 2 completed zero-hit inputs",
        "data_type": term("data_type"),
        "array_context": [
            scalar_property("data_variables_type", "oterm_ref", TERMS["data_type"][0]),
            scalar_property("method", "string", "FamaProfiling"),
            scalar_property("version", "string", "1.1.1"),
            scalar_property("link", "string", "https://genomics.lbl.gov/enigma-data/genome_processing/"),
            scalar_property("comment", "string", "KBase Fama application output generated 2022-10-21 from 22 KBase Genome objects in workspace 125042 using reference data set nitrogen; 20 inputs had mapped proteins and 2 are retained as all-null completed zero-hit rows. FamaProfiling 1.1.1 and nitrogen reference data 1.5 are inferred from the last upstream release before the bundle date because the preserved report does not embed the app/module version."),
        ],
        "n_dimensions": 3,
        "dim_context": [
            {"data_type": term("genome"), "size": len(genome_axis), "typed_values": [
                typed_values("genome_id", "object_ref", genome_axis)
            ]},
            {"data_type": term("taxon"), "size": len(taxon_axis), "typed_values": [
                typed_values("taxon_id", "object_ref", taxon_object_refs, context=taxon_id_context),
                {
                    "value_type": term("taxonomic_level"),
                    "values": {"scalar_type": "oterm_ref", "oterm_refs": rank_refs, "string_values": rank_names},
                },
                typed_values("taxon_name", "string", [row["source_taxon_name"] for row in taxon_axis]),
            ]},
            {"data_type": term("function"), "size": len(function_axis), "typed_values": [
                typed_values("function", "string", function_axis)
            ]},
        ],
        "typed_values": [
            typed_values("count", "int", counts, units="count_unit", context=context_protein + source_count_context),
            typed_values("sequence_identity", "float", identities, units="percent", context=source_identity_context),
        ],
    }

    output = args.output_dir
    normalized_path = output / "normalized" / "fama_genome_taxon_function.tsv"
    manifest_path = output / "manifests" / "fama_source_manifest.tsv"
    schema_path = output / "schemas" / "fama_genome_taxon_function.schema.json"
    json_path = output / "json" / "fama_genome_taxon_function_profile_20221021.json"
    check_path = output / "check" / f"{json_path.name}.check"
    report_path = output / "validation" / "fama_build_report.json"
    normalized_fields = [
        "genome_name", "source_rank", "source_taxon_name", "target_taxon_name", "rank_oterm_id",
        "rank_oterm_name", "function", "protein_count", "sequence_identity_percent", "source_score", "source_raw_count",
        "source_identity", "identity_undefined",
    ]
    write_tsv(normalized_path, normalized_fields, normalized)
    write_tsv(manifest_path, list(source_manifest[0]), source_manifest)
    schema = {
        "brick_name": document["name"],
        "data_type": {"id": "DA:0000076", "name": "Microbial Phenotype Prediction"},
        "shape": [len(genome_axis), len(taxon_axis), len(function_axis)],
        "dimensions": [
            {"name": "genome", "id": "ME:0000245", "size": len(genome_axis), "variables": [
                {"name": "genome ID", "id": "ME:0000246", "scalar_type": "object_ref", "foreign_key": "Genome.name"}
            ]},
            {"name": "taxon", "id": "ME:0000045", "size": len(taxon_axis), "variables": [
                {"name": "taxon ID", "id": "ME:0000047", "scalar_type": "object_ref", "foreign_key": "Taxon.name", "nullable_for_source_values": ["Unknown", "Unclassified <taxon> remainder rows"], "remainder_rule": "FAMA 'Unclassified <taxon>' rows are proteins assigned to the parent taxon and no deeper; they carry no Taxon object reference"},
                {"name": "taxonomic level", "id": "ME:0000090", "scalar_type": "oterm_ref", "source": "FAMA .Rank mapped by mappings/fama_rank_crosswalk.tsv"},
                {"name": "taxon name", "id": "ME:0000046", "scalar_type": "string", "source": "exact FAMA .Taxon name"},
            ]},
            {"name": "function", "id": "ME:0000494", "size": len(function_axis), "variables": [
                {"name": "function", "id": "ME:0000494", "scalar_type": "string", "source": "exact FAMA function header token"}
            ]},
        ],
        "data_variables": [
            {"name": "count", "id": "ME:0000126", "scalar_type": "int", "unit": "UO:0000189", "context": "ME:0000066 protein", "source": ["Score", "Raw count"], "rule": "must be equal"},
            {"name": "sequence identity", "id": "ME:0000429", "scalar_type": "float", "unit": "UO:0000187", "source": "Identity", "domain": [0, 100], "rule": "null when source Identity is 0 with a positive protein count (FAMA composite multi-function hit; identity undefined)"},
        ],
        "null_semantics": "A null cell means the genome lacks that source taxon/function cell, the source cell is blank, or the KBase Fama report records zero mapped sequences for that completed input; source zeros remain zero.",
        "zero_hit_rule": "GW821-FHT04F02.1 and GW821-FHT02D01.1 were KBase Fama inputs with zero mapped sequences and are retained as all-null genome rows.",
        "uniqueness": ["genome_name", "source_rank", "source_taxon_name", "function"],
        "heterogeneous_data_variables_marker": "ME:0000293",
    }
    schema_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(document, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")

    existing_protocol_names = {row["name"] for row in read_tsv(args.protocol_tsv)}
    if protocol_name in existing_protocol_names:
        raise AssertionError(f"Protocol already exists in referenced CORAL export: {protocol_name}")
    protocol_description = (
        "KBase Fama application run whose preserved report and Fama_result.zip were generated "
        "2022-10-21 and are archived in the EDR at https://genomics.lbl.gov/enigma-data/"
        "genome_processing/kbase_analysis_output/fama/enigma-batch-220610/. "
        "The report identifies 22 KBase Genome inputs in workspace 125042 (objects 3/1 through "
        "24/1), reference data set `nitrogen`, and proteincount outputs; 20 inputs have mapped "
        "proteins and two completed inputs have zero mapped sequences. KBase abstracted the "
        "underlying shell command, and the preserved report does not record the app/module "
        "version or submitter. FamaProfiling 1.1.1 and nitrogen reference data 1.5 are therefore "
        "still inferred from upstream commit f93bd0ab04dbe3ace51a3b2d173c2fd6defbbfd2, the last "
        "release before bundle creation, and the matching output schema."
    )
    write_tsv(protocol_tsv, ["name", "description", "link"], [{
        "name": protocol_name,
        "description": protocol_description,
        "link": "https://github.com/aekazakov/FamaProfiling/tree/f93bd0ab04dbe3ace51a3b2d173c2fd6defbbfd2",
    }])
    date_start, date_end = source_file_date_range(source_paths)
    write_tsv(process_tsv, [
        "process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"
    ], [{
        "process": "Functional and Taxonomic Profiling <PROCESS:0000043>",
        "person": PROCESS_PERSON,
        "campaign": PROCESS_CAMPAIGN,
        "protocol": protocol_name,
        "date_start": date_start,
        "date_end": date_end,
        "input_objects": ", ".join(f"Genome: {name}" for name in genome_axis),
        "output_objects": f"Generic: {document['name']}",
    }])
    files_to_import.parent.mkdir(parents=True, exist_ok=True)
    files_to_import.write_text(
        "\n".join([
            "static/Taxon_fama_additions.tsv",
            "static/Protocol_fama_20260924.tsv",
            "json/fama_genome_taxon_function_profile_20221021.json",
            "process/process_fama_functional_taxonomic_profiling_20260924.tsv",
        ]) + "\n",
        encoding="utf-8",
    )

    check_status = "skipped"
    if not args.skip_checkgeneric:
        entries = [JAVA_CLASSES, *JAVA_JARS]
        missing = [str(path) for path in entries if not path.exists()]
        if missing:
            raise FileNotFoundError(f"Missing Java classpath entries: {missing}")
        check_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as temp_dir:
            compile_result = subprocess.run(
                ["javac", "-cp", os.pathsep.join(str(path) for path in entries), "-d", temp_dir, str(CHECK_GENERIC_SOURCE)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if compile_result.returncode != 0:
                raise RuntimeError(f"Could not compile production CheckGeneric launcher:\n{compile_result.stdout}{compile_result.stderr}")
            result = subprocess.run(
                ["java", "-Xmx4g", "-cp", os.pathsep.join([temp_dir, *(str(path) for path in entries)]), "gov.lbl.enigma.app.CheckGenericProduction", str(json_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        check_output = (result.stdout or "") + (result.stderr or "")
        check_path.write_text(check_output, encoding="utf-8")
        if result.returncode != 0 or "Generic is OK!" not in check_output or "Exception:" in check_output:
            raise RuntimeError(f"CheckGeneric failed for {json_path}:\n{check_output}")
        check_status = "passed"

    nonnull_counts = [row["protein_count"] for row in normalized if row["protein_count"] is not None]
    nonnull_identity = [row["sequence_identity_percent"] for row in normalized if row["sequence_identity_percent"] is not None]
    undefined_identity = [row for row in normalized if row["identity_undefined"]]
    if len(undefined_identity) != 8:
        raise AssertionError(f"Expected 8 undefined FAMA identity cells, found {len(undefined_identity)}")
    report = {
        "status": "built",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "genomes": len(genome_axis),
        "taxon_axis_assignments": len(taxon_axis),
        "functions": len(function_axis),
        "normalized_cells": len(normalized),
        "dense_cells_per_variable": len(genome_axis) * len(taxon_axis) * len(function_axis),
        "nonnull_protein_counts": len(nonnull_counts),
        "protein_count_range": [min(nonnull_counts), max(nonnull_counts)],
        "protein_count_frequency": dict(sorted(Counter(nonnull_counts).items())),
        "nonnull_sequence_identities": len(nonnull_identity),
        "undefined_identity_cells_nulled": len(undefined_identity),
        "sequence_identity_percent_range": [min(nonnull_identity), max(nonnull_identity)],
        "source_score_raw_count_mismatches": 0,
        "kbase_input_genomes": len(kbase_run),
        "kbase_completed_zero_hit_genomes": [
            row["genome_name"] for row in kbase_run if row["mapped_sequences"] == 0
        ],
        "null_taxon_object_ref_source_labels": [row["source_taxon_name"] for row in taxon_axis if not row["target_taxon_name"]],
        "checkgeneric": check_status,
        "version_provenance": {
            "software_version": "1.1.1",
            "reference_data_version": "1.5",
            "upstream_commit": "f93bd0ab04dbe3ace51a3b2d173c2fd6defbbfd2",
            "confidence": "strong inference, not directly embedded in source",
            "review": "accepted by the project owner on 2026-10-01; the array version is recorded as 1.1.1",
        },
        "review_required": [],
        "live_dependency_snapshot": {
            "genome_tsv": str(args.genome_tsv),
            "taxon_tsv": str(args.taxon_tsv),
            "protocol_tsv": str(args.protocol_tsv),
            "taxon_tsv_sha256": sha256(args.taxon_tsv),
        },
        "outputs": {str(path.relative_to(ROOT)): sha256(path) for path in (
            normalized_path, manifest_path, schema_path, json_path, protocol_tsv, process_tsv, files_to_import
        )},
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--taxon-crosswalk", type=Path, default=DEFAULT_TAXON_CROSSWALK)
    parser.add_argument("--genome-tsv", type=Path, default=DEFAULT_GENOME_TSV)
    parser.add_argument("--strain-tsv", type=Path, default=DEFAULT_STRAIN_TSV)
    parser.add_argument(
        "--protocol-tsv",
        type=Path,
        default=ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Protocol.tsv",
    )
    parser.add_argument("--taxon-tsv", type=Path, default=DEFAULT_TAXON_TSV)
    parser.add_argument("--taxon-additions", type=Path, default=DEFAULT_TAXON_ADDITIONS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--kbase-fama-batch", type=Path, default=DEFAULT_KBASE_FAMA_BATCH)
    parser.add_argument("--skip-checkgeneric", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
