#!/usr/bin/env python3
"""Build the two approved antiSMASH 8 CORAL phenotype-prediction bricks."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from phenotype_process_metadata import PROCESS_CAMPAIGN, PROCESS_PERSON, source_file_date, source_file_date_range


ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "phenotype_predictions/edr_annotation_version_inventory.tsv"
STATIC = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv"
OUTPUT = ROOT / "coral_import/phenotype_predictions_20260924"
CACHE = ROOT / "coral_import/phenotype_predictions_20260904"
MIBIG = ROOT / "phenotype_predictions/ontology_update_20260903/generated/mibig.obo"
GLOSSARY = OUTPUT / "mappings/antismash_product_glossary_8_0_1.tsv"
JAVA_CLASSES = Path("/h/jmc/src/java/classes")
CHECK = ROOT / "tools/java/gov/lbl/enigma/app/CheckGenericProduction.java"
JARS = [
    Path("/h/jmc/.m2/repository") / path
    for path in (
        "com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar",
        "com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar",
        "com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar",
        "com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar",
        "org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar",
    )
]

T = {
    "data": ("DA:0000076", "Microbial Phenotype Prediction", "Microbial Phenotype Prediction"),
    "genome": ("ME:0000245", "Genome", "genome"),
    "genome_id": ("ME:0000246", "Genome ID", "genome ID"),
    "bgc": ("ME:0000500", "Biosynthetic Gene Cluster", "biosynthetic gene cluster"),
    "product_class": ("ME:0000505", "Biosynthetic Product Class", "biosynthetic product class"),
    "mibig": ("ME:0000502", "MIBiG Accession", "MIBiG accession"),
    "category": ("ME:0000013", "Category", "category"),
    "context": ("ME:0000001", "Context", "context"),
    "description": ("ME:0000202", "Description", "description"),
    "comment": ("ME:0000011", "Comment", "comment"),
    "contig": ("ME:0000240", "Contig", "contig"),
    "start": ("ME:0000242", "Sequence Start", "sequence start"),
    "stop": ("ME:0000243", "Sequence Stop", "sequence stop"),
    "length": ("ME:0000244", "Sequence Length", "sequence length"),
    "index": ("ME:0000468", "Index", "index"),
    "presence": ("ME:0000144", "Presence", "presence"),
    "count": ("ME:0000126", "Count", "count"),
    "dvt": ("ME:0000293", "Data Variables Type", "data variables type"),
    "method": ("ME:0000007", "Method", "method"),
    "version": ("ME:0000491", "Version", "version"),
    "link": ("ME:0000203", "Link", "link"),
    "basepair": ("ME:0000400", "Base Pairs", "base pairs"),
    "countunit": ("UO:0000189", "count unit", "count unit"),
}

RULE_CATEGORY_NORMALIZATION = {
    "NRPS": "nonribosomal peptide",
    "PKS": "polyketide",
    "RiPP": "ribosomally synthesized and post-translationally modified peptide",
    "saccharide": "saccharide",
    "terpene": "terpene",
    "other": "other",
}


def term(key: str) -> dict[str, str]:
    ref, name, canonical = T[key]
    return {"term_name": name, "oterm_ref": ref, "oterm_name": canonical}


def prop(key: str, scalar: str, value: Any) -> dict[str, Any]:
    field = {"string": "string_value", "oterm_ref": "oterm_ref"}[scalar]
    return {"value_type": term(key), "value": {"scalar_type": scalar, field: value}}


def values(
    key: str,
    scalar: str,
    data: list[Any],
    unit: str | None = None,
    context: list[dict[str, Any]] | None = None,
    source_strings: list[Any] | None = None,
) -> dict[str, Any]:
    field = {
        "string": "string_values",
        "int": "int_values",
        "boolean": "boolean_values",
        "object_ref": "object_refs",
        "oterm_ref": "oterm_refs",
    }[scalar]
    payload: dict[str, Any] = {"scalar_type": scalar, field: data}
    if scalar in {"object_ref", "oterm_ref"}:
        payload["string_values"] = list(data if source_strings is None else source_strings)
    result: dict[str, Any] = {"value_type": term(key), "values": payload}
    if unit:
        result["value_units"] = term(unit)
    if context:
        result["value_context"] = context
    return result


def comment(text: str) -> list[dict[str, Any]]:
    return [prop("comment", "string", text)]


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def obo_ids(path: Path) -> set[str]:
    return {line[4:].strip() for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("id: ")}


def compact(source: list[Any]) -> str:
    return json.dumps(source, ensure_ascii=False, separators=(",", ":"))


def checker(document: Path, output: Path) -> str:
    entries = [JAVA_CLASSES, *JARS]
    with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as tmp:
        compiled = subprocess.run(
            ["javac", "-cp", os.pathsep.join(map(str, entries)), "-d", tmp, str(CHECK)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        if compiled.returncode:
            raise RuntimeError(compiled.stdout + compiled.stderr)
        checked = subprocess.run(
            [
                "java", "-Xmx4g", "-cp", os.pathsep.join([tmp, *map(str, entries)]),
                "gov.lbl.enigma.app.CheckGenericProduction", str(document),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(checked.stdout + checked.stderr, encoding="utf-8")
    if checked.returncode:
        raise AssertionError(f"CheckGeneric failed: {output}")
    return "passed"


def source_json_path(row: dict[str, str]) -> Path:
    paths = sorted(Path(row["annotation_version_path"]).glob("antismash-8.0/*/*.json"))
    if len(paths) != 1:
        raise AssertionError(f"Expected exactly one antiSMASH 8 JSON for {row['genome_name']}: {paths}")
    return paths[0]


def parse_source(row: dict[str, str], mibig_ids: set[str]) -> tuple[dict[str, Any], list[dict[str, Any]], Counter[str]]:
    path = source_json_path(row)
    raw = path.read_bytes()
    document = json.loads(raw)
    if document.get("version") != "8.0.1":
        raise AssertionError(f"Unexpected antiSMASH version in {path}: {document.get('version')!r}")

    source_regions: list[dict[str, Any]] = []
    products: Counter[str] = Counter()
    known_data_versions: set[str] = set()
    for record in document.get("records", []):
        features = [feature for feature in record.get("features", []) if feature.get("type") == "region"]
        areas = record.get("areas", [])
        if len(features) != len(areas):
            raise AssertionError(f"Region feature/area mismatch in {path}: {record.get('id')}")
        known = record.get("modules", {}).get("antismash.modules.clusterblast", {}).get("knowncluster", {})
        if known:
            known_data_versions.add(str(known.get("data_version")))
        rankings = {int(result["region_number"]): result.get("ranking", []) for result in known.get("results", [])}
        if len(rankings) != len(known.get("results", [])):
            raise AssertionError(f"Duplicate KnownClusterBlast region number in {path}: {record.get('id')}")

        for feature, area in zip(features, areas):
            qualifiers = feature.get("qualifiers", {})
            number_values = qualifiers.get("region_number", [])
            if len(number_values) != 1:
                raise AssertionError(f"Missing/ambiguous antiSMASH region_number in {path}")
            region_number = int(number_values[0])
            product_values = list(qualifiers.get("product", []))
            if product_values != list(area.get("products", [])) or not product_values:
                raise AssertionError(f"Region product mismatch/absence in {path}: {record.get('id')} region {region_number}")
            for product in set(product_values):
                products[product] += 1

            start, stop = area.get("start"), area.get("end")
            sequence = record.get("seq", {}).get("data")
            sequence_length = len(sequence) if isinstance(sequence, str) else None
            if (
                not isinstance(start, int)
                or not isinstance(stop, int)
                or sequence_length is None
                or start < 0
                or stop < 0
                or start >= sequence_length
                or stop > sequence_length
            ):
                raise AssertionError(f"Invalid antiSMASH region coordinates in {path}: {start}, {stop}")
            wraps_origin = int(stop <= start)
            if wraps_origin and record.get("annotations", {}).get("topology") != "circular":
                raise AssertionError(f"Wrapped antiSMASH region on non-circular sequence in {path}: {start}, {stop}")
            region_length = stop - start if not wraps_origin else sequence_length - start + stop
            if region_length <= 0:
                raise AssertionError(f"Non-positive antiSMASH region length in {path}: {start}, {stop}")
            ranking = rankings.get(region_number, [])
            accessions: list[str] = []
            descriptions: list[str] = []
            for pair in ranking:
                if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], dict):
                    raise AssertionError(f"Unexpected KnownClusterBlast ranking structure in {path}")
                accession = pair[0].get("accession")
                if not accession or accession in accessions:
                    if accession in accessions:
                        continue
                    raise AssertionError(f"Missing MIBiG accession in {path}")
                curie = f"mibig:{accession}"
                if curie not in mibig_ids:
                    raise AssertionError(f"MIBiG 4.0 accession absent from pinned OBO: {curie} ({path})")
                accessions.append(accession)
                descriptions.append(str(pair[0].get("description") or ""))

            contig_edge_values = qualifiers.get("contig_edge", [])
            if len(contig_edge_values) != 1 or contig_edge_values[0] not in {"True", "False"}:
                raise AssertionError(f"Unexpected contig_edge value in {path}")
            candidate_ids = list(qualifiers.get("candidate_cluster_numbers", []))
            rules = list(qualifiers.get("rules", []))
            source_regions.append(
                {
                    "genome_name": row["genome_name"],
                    "contig": record.get("id"),
                    "region_number": region_number,
                    "region_id": f"{row['genome_name']}|{record.get('id')}|region_{region_number}",
                    "start": start,
                    "stop": stop,
                    "length": region_length,
                    "wraps_origin": wraps_origin,
                    "products_json": compact(product_values),
                    "candidate_clusters_json": compact(candidate_ids),
                    "rules_json": compact(rules),
                    "contig_edge": int(contig_edge_values[0] == "True"),
                    "top_mibig_accession": accessions[0] if accessions else None,
                    "top_mibig_curie": f"mibig:{accessions[0]}" if accessions else None,
                    "top_mibig_description": descriptions[0] if descriptions else None,
                    "ordered_mibig_accessions_json": compact(accessions),
                    "ordered_mibig_descriptions_json": compact(descriptions),
                }
            )

    if known_data_versions - {"4.0"}:
        raise AssertionError(f"Unexpected KnownClusterBlast database version in {path}: {known_data_versions}")
    region_gbk_count = len(list(path.parent.glob("*region*.gbk")))
    manifest = {
        "genome_name": row["genome_name"],
        "strain_name": row["strain_name"],
        "source_path": str(path),
        "source_modified_date": source_file_date(path),
        "file_size_bytes": len(raw),
        "sha256": sha256_bytes(raw),
        "antismash_version": document["version"],
        "knownclusterblast_data_versions": compact(sorted(known_data_versions)),
        "record_count": len(document.get("records", [])),
        "region_count": len(source_regions),
        "region_gbk_count": region_gbk_count,
        "generation_status": "completed_with_regions" if source_regions else "completed_zero_regions",
    }
    return manifest, source_regions, products


def glossary(path: Path) -> dict[str, dict[str, str]]:
    rows = read_tsv(path)
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        prior = result.get(row["label"])
        if prior and prior != row:
            raise AssertionError(f"Conflicting antiSMASH glossary entries: {row['label']}")
        result[row["label"]] = row
    return result


def load_validated_cache(
    cache_dir: Path | None,
    selected: list[dict[str, str]],
) -> tuple[dict[str, tuple[dict[str, Any], list[dict[str, Any]], Counter[str]]], dict[str, Any]]:
    """Reuse an older validated parse only when its source file is unchanged.

    The older manifest contains the exact source path, size, and SHA-256 but
    predates the source-modified-date column. A cached parse is eligible only
    when the current file has the same path and size and its mtime is no later
    than the older build timestamp. Files that fail any test are parsed and
    hashed again normally.
    """
    if cache_dir is None:
        return {}, {"enabled": False, "reused_genomes": 0}
    manifest_path = cache_dir / "manifests/antismash_source_manifest.tsv"
    regions_path = cache_dir / "normalized/antismash_region_evidence.tsv"
    capability_path = cache_dir / "normalized/antismash_genome_product_capability.tsv"
    report_path = cache_dir / "validation/antismash_build_report.json"
    required = [manifest_path, regions_path, capability_path, report_path]
    if not all(path.is_file() for path in required):
        return {}, {"enabled": True, "reused_genomes": 0, "reason": "cache artifacts incomplete"}

    old_report = json.loads(report_path.read_text(encoding="utf-8"))
    cutoff = datetime.fromisoformat(old_report["generated_utc"]).timestamp()
    old_manifests = {row["genome_name"]: row for row in read_tsv(manifest_path)}
    selected_by_genome = {row["genome_name"]: row for row in selected}
    eligible: set[str] = set()
    for genome, old in old_manifests.items():
        current = selected_by_genome.get(genome)
        if current is None or old["strain_name"] != current["strain_name"]:
            continue
        source = Path(old["source_path"])
        try:
            stat = source.stat()
        except OSError:
            continue
        if not source.is_relative_to(Path(current["annotation_version_path"])):
            continue
        if stat.st_size != int(old["file_size_bytes"]) or stat.st_mtime > cutoff:
            continue
        eligible.add(genome)

    regions_by_genome: dict[str, list[dict[str, Any]]] = {genome: [] for genome in eligible}
    nullable = {"top_mibig_accession", "top_mibig_curie", "top_mibig_description"}
    integer = {"region_number", "start", "stop", "length", "contig_edge", "record_index", "wraps_origin"}
    for raw in read_tsv(regions_path):
        genome = raw["genome_name"]
        if genome not in eligible:
            continue
        region = {
            key: (None if key in nullable and value == "" else int(value) if key in integer else value)
            for key, value in raw.items()
        }
        region.setdefault("wraps_origin", 0)
        regions_by_genome[genome].append(region)

    products_by_genome: dict[str, Counter[str]] = {genome: Counter() for genome in eligible}
    for row in read_tsv(capability_path):
        genome = row["genome_name"]
        if genome in eligible and int(row["region_count"]):
            products_by_genome[genome][row["product_class"]] = int(row["region_count"])

    cached: dict[str, tuple[dict[str, Any], list[dict[str, Any]], Counter[str]]] = {}
    for genome in eligible:
        old = old_manifests[genome]
        source = Path(old["source_path"])
        manifest: dict[str, Any] = dict(old)
        for key in ("file_size_bytes", "record_count", "region_count", "region_gbk_count"):
            manifest[key] = int(manifest[key])
        manifest["source_modified_date"] = source_file_date(source)
        genome_regions = regions_by_genome[genome]
        if len(genome_regions) != manifest["region_count"]:
            raise AssertionError(f"Cached antiSMASH region count mismatch for {genome}")
        cached[genome] = (manifest, genome_regions, products_by_genome[genome])

    cache_info = {
        "enabled": True,
        "cache_dir": str(cache_dir),
        "cache_build_generated_utc": old_report["generated_utc"],
        "eligibility_rule": "same source path and byte size; source mtime no later than cached build",
        "reused_genomes": len(cached),
        "reused_source_sha256_from_validated_manifest": True,
    }
    return cached, cache_info


def build(args: argparse.Namespace) -> dict[str, Any]:
    inventory = read_tsv(args.inventory)
    genomes = {row["name"]: row for row in read_tsv(args.genome_tsv)}
    strains = {row["name"] for row in read_tsv(args.strain_tsv)}
    mibig_ids = obo_ids(args.mibig)
    product_glossary = glossary(args.glossary)
    selected: list[dict[str, str]] = []
    excluded: list[dict[str, str]] = []
    for row in sorted((item for item in inventory if item.get("antismash8_json") == "1"), key=lambda item: item["genome_name"]):
        genome, strain = row["genome_name"], row["strain_name"]
        if genome not in genomes:
            excluded.append({"genome_name": genome, "strain_name": strain, "reason": "exact_genome_name_absent_from_current_coral_genome_export"})
            continue
        if strain not in strains or genomes[genome].get("strain_id") != strain:
            raise AssertionError(f"antiSMASH genome/strain mismatch: {genome}, {strain}")
        selected.append(row)
    if len(selected) != 2989 or excluded:
        raise AssertionError(f"Unexpected antiSMASH intersection: included={len(selected)}, excluded={len(excluded)}")

    parsed, cache_info = load_validated_cache(args.cache_dir, selected)
    pending = [row for row in selected if row["genome_name"] not in parsed]
    print(f"reused {len(parsed)}/{len(selected)} validated antiSMASH parses; parsing {len(pending)} source JSON files", flush=True)
    pool = ThreadPoolExecutor(max_workers=args.workers)
    try:
        futures = {pool.submit(parse_source, row, mibig_ids): row["genome_name"] for row in pending}
        for completed, future in enumerate(as_completed(futures), 1):
            genome = futures[future]
            parsed[genome] = future.result()
            if completed % 50 == 0 or completed == len(futures):
                print(f"parsed {completed}/{len(futures)} uncached antiSMASH JSON files", flush=True)
    except BaseException:
        for future in futures:
            future.cancel()
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)

    manifests: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    by_genome: dict[str, Counter[str]] = {}
    for row in selected:
        manifest, genome_regions, product_counts = parsed[row["genome_name"]]
        manifests.append(manifest)
        regions.extend(genome_regions)
        by_genome[row["genome_name"]] = product_counts
    regions.sort(key=lambda row: (row["genome_name"], row["contig"], row["region_number"]))
    for index, region in enumerate(regions, 1):
        region["record_index"] = index
    if len({region["region_id"] for region in regions}) != len(regions):
        raise AssertionError("antiSMASH deterministic region identifiers are not unique")

    products = sorted({product for counts in by_genome.values() for product in counts})
    missing_descriptions = sorted(set(products) - set(product_glossary))
    if missing_descriptions:
        raise AssertionError(f"Observed antiSMASH products absent from official glossary: {missing_descriptions}")
    genome_names = [row["genome_name"] for row in selected]
    count_cells = [by_genome[genome].get(product, 0) for genome in genome_names for product in products]

    base_context = [
        prop("dvt", "oterm_ref", T["data"][0]),
        prop("method", "string", "antiSMASH"),
        prop("version", "string", "8.0.1"),
        prop("link", "string", "https://genomics.lbl.gov/enigma-data/genome_processing/"),
    ]
    capability_context = [
        *base_context,
        prop("comment", "string", "Native antiSMASH 8 JSON; KnownClusterBlast uses MIBiG 4.0."),
    ]
    region_context = [
        *base_context,
        prop("comment", "string", "Native antiSMASH 8 JSON; KnownClusterBlast uses MIBiG 4.0. Coordinates are native zero-based, end-exclusive intervals."),
    ]
    capability_name = "antismash_8_0_1_genome_biosynthetic_product_capability_20260924.ndarray"
    capability = {
        "name": capability_name,
        "description": "antiSMASH 8.0.1 biosynthetic-region counts by exact genome and predictor-native product class",
        "data_type": term("data"),
        "array_context": capability_context,
        "n_dimensions": 2,
        "dim_context": [
            {"data_type": term("genome"), "size": len(genome_names), "typed_values": [values("genome_id", "object_ref", genome_names)]},
            {
                "data_type": term("product_class"),
                "size": len(products),
                "typed_values": [
                    values("product_class", "string", products),
                    values(
                        "description",
                        "string",
                        [product_glossary[p]["description"] for p in products],
                        context=[prop("context", "oterm_ref", T["product_class"][0])],
                    ),
                    values("category", "string", [product_glossary[p]["detection_strictness"] for p in products], context=comment("Official antiSMASH detection strictness")),
                    values(
                        "category",
                        "string",
                        [RULE_CATEGORY_NORMALIZATION[product_glossary[p]["rule_category"]] for p in products],
                        context=comment("Normalized antiSMASH 8.0.1 cluster-rule CATEGORY; original codes and deterministic expansions are retained in the audit crosswalk"),
                    ),
                ],
            },
        ],
        "typed_values": [values("count", "int", count_cells, "countunit", comment("Number of called antiSMASH regions containing the product class; a multi-product region contributes once to each distinct class"))],
    }

    region_name = "antismash_8_0_1_biosynthetic_region_evidence_mibig_4_0_20260924.ndarray"
    top_curies = [region["top_mibig_curie"] for region in regions]
    top_accessions = [region["top_mibig_accession"] for region in regions]
    region_document = {
        "name": region_name,
        "description": "One record per antiSMASH 8.0.1 called biosynthetic region with its top-ranked KnownClusterBlast MIBiG 4.0 match",
        "data_type": term("data"),
        "array_context": region_context,
        "n_dimensions": 1,
        "dim_context": [{
            "data_type": term("bgc"),
            "size": len(regions),
            "typed_values": [
                values("bgc", "string", [r["region_id"] for r in regions], context=comment("Deterministic genome|contig|region_number identifier that preserves the native antiSMASH region label for source traceability; not a static-object foreign key")),
                values("genome_id", "object_ref", [r["genome_name"] for r in regions]),
                values("contig", "string", [r["contig"] for r in regions]),
                values("start", "int", [r["start"] for r in regions], "basepair", comment("Native antiSMASH zero-based inclusive region start")),
                values("stop", "int", [r["stop"] for r in regions], "basepair", comment("Native antiSMASH zero-based end-exclusive region stop")),
                values("length", "int", [r["length"] for r in regions], "basepair"),
                values("product_class", "string", [r["products_json"] for r in regions], context=comment("Exact ordered JSON array of antiSMASH product classes; JSON is retained because one region can have multiple product classes")),
                values("presence", "boolean", [r["contig_edge"] for r in regions], context=comment("antiSMASH contig_edge flag")),
                values("presence", "boolean", [r["wraps_origin"] for r in regions], context=comment("True when the called region crosses the origin of a circular sequence; native start and stop are retained")),
                values("mibig", "oterm_ref", top_curies, source_strings=top_accessions, context=comment("Top-ranked KnownClusterBlast MIBiG 4.0 accession; null when no match. This is a similarity-search result, not an assertion that the region produces the MIBiG compound.")),
            ],
        }],
        "typed_values": [values("presence", "boolean", [1] * len(regions), context=comment("True for every called region record; zero-region genomes remain represented by all-zero capability rows and Process inputs"))],
    }

    output = args.output_dir
    capability_json = output / "json/antismash_8_0_1_genome_biosynthetic_product_capability_20260924.json"
    region_json = output / "json/antismash_8_0_1_biosynthetic_region_evidence_mibig_4_0_20260924.json"
    for path, document in ((capability_json, capability), (region_json, region_document)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    write_tsv(output / "normalized/antismash_region_evidence.tsv", list(regions[0]), regions)
    write_tsv(output / "normalized/antismash_genome_product_capability.tsv", ["genome_name", "product_class", "region_count"], [
        {"genome_name": genome, "product_class": product, "region_count": by_genome[genome].get(product, 0)}
        for genome in genome_names for product in products
    ])
    write_tsv(
        output / "mappings/antismash_rule_category_normalization.tsv",
        ["source_value", "normalized_value"],
        [
            {"source_value": source, "normalized_value": normalized}
            for source, normalized in RULE_CATEGORY_NORMALIZATION.items()
        ],
    )
    write_tsv(output / "manifests/antismash_source_manifest.tsv", list(manifests[0]), manifests)
    write_tsv(output / "manifests/antismash_excluded_genomes.tsv", ["genome_name", "strain_name", "reason"], excluded)

    schemas = {
        output / "schemas/antismash_genome_biosynthetic_product_capability.schema.json": {
            "brick_name": capability_name,
            "data_type": {"id": "DA:0000076"},
            "shape": [len(genome_names), len(products)],
            "dimensions": ["Genome.name", "biosynthetic product class <ME:0000505>"],
            "product_class_rule_category": "Category <ME:0000013> containing normalized full names; exact source codes are retained in mappings/antismash_rule_category_normalization.tsv",
            "measured_variable": "region count",
            "zero_region_rule": "completed genomes have an all-zero product row",
        },
        output / "schemas/antismash_biosynthetic_region_evidence.schema.json": {
            "brick_name": region_name,
            "data_type": {"id": "DA:0000076"},
            "shape": [len(regions)],
            "dimension": "one called antiSMASH region",
            "uniqueness": "genome_name + contig + region_number",
            "coordinates": "zero-based, start-inclusive, stop-exclusive; wrapped circular intervals retain start > stop, carry wraps_origin=true, and store their computed positive length",
            "mibig_rule": "top-ranked accession only, represented as an oterm_ref to the pinned MIBiG 4.0 OBO projection; a match is not an assertion that the region produces the reference compound",
            "retained_multivalue_json": "exact ordered antiSMASH product classes only",
            "excluded_source_fields": [
                "row-major record index",
                "standalone region number (retained only inside the stable region identifier)",
                "candidate-cluster numbers",
                "detection-rule expressions",
                "redundant top-match description",
                "complete ranked MIBiG accession and description lists",
            ],
            "measured_variable": "presence=true",
        },
    }
    for path, schema in schemas.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    protocol_name = "antismash-8.0.1-native-json-mibig-4.0"
    write_tsv(output / "static/Protocol_antismash_20260924.tsv", ["name", "description", "link"], [{
        "name": protocol_name,
        "description": "antiSMASH 8.0.1 native JSON biosynthetic-region prediction with KnownClusterBlast against MIBiG 4.0. Exact per-genome command template from genome_processing/scripts/run_antismash-8.0.pl: `mkdir {antismash_dir} && cd {antismash_dir} && conda run --prefix /auto/sahara/namib/home/gtl/enigma-data-repository/genome_processing//local_apps/antismash-8.0/conda/antismash antismash --cpus 8 --cb-general --cb-knownclusters --cb-subclusters --asf --pfam2go --smcog-trees {genome_dir}/{strain}.gbff --genefinding-tool prodigal`. Braces denote per-genome substitutions made by the runner. Product definitions use the exact antiSMASH 8.0.1 cluster rules at source commit c527ef421c54f986ecbe76e4ed259547d20b89d0.",
        "link": "https://docs.antismash.secondarymetabolites.org/",
    }])
    date_start, date_end = source_file_date_range(Path(row["source_path"]) for row in manifests)
    write_tsv(output / "process/process_antismash_phenotype_prediction_20260924.tsv", ["process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"], [{
        "process": "Computation <PROCESS:0000036>",
        "person": PROCESS_PERSON,
        "campaign": PROCESS_CAMPAIGN,
        "protocol": protocol_name,
        "date_start": date_start,
        "date_end": date_end,
        "input_objects": ", ".join(f"Genome: {genome}" for genome in genome_names),
        "output_objects": f"Generic: {capability_name}, Generic: {region_name}",
    }])

    checks: dict[str, str] = {}
    for path in (capability_json, region_json):
        checks[path.name] = "skipped" if args.skip_checkgeneric else checker(path, output / "check" / f"{path.name}.check")
    source_regions = sum(manifest["region_count"] for manifest in manifests)
    zero_region_genomes = sum(manifest["region_count"] == 0 for manifest in manifests)
    result = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "status": "built",
        "available_source_genomes": len(selected) + len(excluded),
        "included_genomes": len(selected),
        "excluded_genomes": len(excluded),
        "antismash_versions": sorted({manifest["antismash_version"] for manifest in manifests}),
        "knownclusterblast_data_versions": sorted({version for manifest in manifests for version in json.loads(manifest["knownclusterblast_data_versions"])}),
        "source_regions": source_regions,
        "region_records": len(regions),
        "zero_region_genomes": zero_region_genomes,
        "product_classes": len(products),
        "product_class_counts": dict(sorted(Counter(product for counts in by_genome.values() for product, count in counts.items() for _ in range(count)).items())),
        "regions_with_mibig_match": sum(value is not None for value in top_curies),
        "total_ranked_mibig_matches": sum(len(json.loads(region["ordered_mibig_accessions_json"])) for region in regions),
        "maximum_ranked_mibig_matches_per_region": max((len(json.loads(region["ordered_mibig_accessions_json"])) for region in regions), default=0),
        "distinct_mibig_accessions": len({curie for region in regions for curie in json.loads(region["ordered_mibig_accessions_json"])}),
        "region_gbk_count": sum(manifest["region_gbk_count"] for manifest in manifests),
        "glossary": {
            "source_commit": next(iter(product_glossary.values()))["source_commit"],
            "source_paths": sorted({row["source_path"] for row in product_glossary.values()}),
            "source_file_sha256": dict(sorted({row["source_path"]: row["source_file_sha256"] for row in product_glossary.values()}.items())),
            "observed_products_missing_description": missing_descriptions,
        },
        "validated_parse_cache": cache_info,
        "checkgeneric": checks,
        "review_required": (
            [
                "Install Biosynthetic Product Class <ME:0000505> in production CORAL, then rerun this builder without --skip-checkgeneric and require both antiSMASH bricks to pass.",
            ]
            if args.skip_checkgeneric
            else []
        ),
    }
    report = output / "validation/antismash_build_report.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=INVENTORY)
    parser.add_argument("--genome-tsv", type=Path, default=STATIC / "Genome.tsv")
    parser.add_argument("--strain-tsv", type=Path, default=STATIC / "Strain.tsv")
    parser.add_argument("--mibig", type=Path, default=MIBIG)
    parser.add_argument("--glossary", type=Path, default=GLOSSARY)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--cache-dir", type=Path, default=CACHE)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--skip-checkgeneric", action="store_true")
    args = parser.parse_args()
    if args.no_cache:
        args.cache_dir = None
    return args


if __name__ == "__main__":
    print(json.dumps(build(parse_args()), indent=2, sort_keys=True))
