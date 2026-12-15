#!/usr/bin/env python3
"""Freeze the source artifacts eligible for CORAL phenotype-prediction bricks.

The family manifest has one row per completed source run.  The artifact
manifest has one row per exact source file and makes the family checksum
reproducible.  Paths are retained only in these local build/audit artifacts;
they are never written into a CORAL brick.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from phenotype_process_metadata import source_file_date


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INVENTORY = ROOT / "phenotype_predictions/edr_annotation_version_inventory.tsv"
DEFAULT_GENOME_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Genome.tsv"
DEFAULT_STRAIN_TSV = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Strain.tsv"
DEFAULT_OUTPUT = ROOT / "coral_import/phenotype_predictions_20260924"
DEFAULT_FAMA_SOURCE_MANIFEST = DEFAULT_OUTPUT / "manifests/fama_source_manifest.tsv"


def glob_one(version: Path, pattern: str) -> list[Path]:
    return sorted(path for path in version.glob(pattern) if path.is_file())


def microtraits(version: Path) -> list[Path]:
    paths = [version / "microtrait" / f"trait_counts_atgranularity{level}.tsv" for level in (1, 2, 3)]
    return paths if all(path.is_file() for path in paths) else []


def bacant(version: Path) -> list[Path]:
    # Both are part of the AMR source contract, including a header-only file.
    paths = [version / "bacant" / "AMR.tsv", version / "bacant" / "AMR.possible.tsv"]
    return paths if all(path.is_file() for path in paths) else []


def antismash(version: Path) -> list[Path]:
    # JSON is the authoritative structured result for both planned bricks and
    # contains the complete region records. Region GenBank files are redundant
    # supporting exports and are not duplicated into this checksum set.
    return glob_one(version, "antismash-8.0/*/*.json")


def fama(version: Path) -> list[Path]:
    return glob_one(version, "fama/*genome_function_taxonomy_profile*.xlsx") + glob_one(version, "fama/proteins_list.txt")


FAMILIES: dict[str, tuple[str, Callable[[Path], list[Path]]]] = {
    "dram": ("dram_distill_product", lambda p: glob_one(p, "dram/distill/product.tsv")),
    "microtraits": ("microtrait_all_three_granularities", microtraits),
    "gapmind": ("gapmind_current_summary", lambda p: glob_one(p, "*_gapmind_summary.tsv")),
    "rgi": ("rgi_native_txt", lambda p: glob_one(p, "rgi/*-rgi.txt")),
    "bacant": ("bacant_predictions", bacant),
    "antismash8": ("antismash8_json", antismash),
    "fama": ("fama_profile", fama),
}


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def count_tsv_records(path: Path) -> int:
    with path.open(encoding="utf-8", errors="replace") as handle:
        return max(sum(1 for line in handle if line.strip()) - 1, 0)


def generation_status(family: str, artifacts: list[Path]) -> str:
    if family == "fama":
        return "completed_with_hits"
    if family == "gapmind":
        return "completed_with_hits" if count_tsv_records(artifacts[0]) else "completed_zero_hits"
    if family == "rgi":
        return "completed_with_hits" if count_tsv_records(artifacts[0]) else "completed_zero_hits"
    if family == "bacant":
        return "completed_with_hits" if sum(count_tsv_records(path) for path in artifacts) else "completed_zero_hits"
    if family == "antismash8":
        payload = json.loads(next(path for path in artifacts if path.suffix == ".json").read_text())
        region_count = sum(
            1
            for record in payload.get("records", [])
            for feature in record.get("features", [])
            if feature.get("type") == "region"
        )
        return "completed_with_hits" if region_count else "completed_zero_hits"
    return "completed"


def source_version(family: str, artifacts: list[Path]) -> tuple[str, str]:
    if family == "antismash8":
        payload = json.loads(next(path for path in artifacts if path.suffix == ".json").read_text())
        return str(payload.get("version") or "not_embedded"), "embedded"
    if family == "microtraits":
        versions: set[str] = set()
        for path in artifacts:
            with path.open(encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle, delimiter="\t"):
                    value = row.get("microtrait_trait-version", "").strip()
                    if value:
                        versions.add(value)
        return (";".join(sorted(versions)) or "not_embedded"), "embedded_source_vocabulary_label"
    if family == "fama":
        return "FamaProfiling 1.1.1; nitrogen reference 1.5", "inferred_from_upstream_commit_before_artifact_date"
    if family == "rgi":
        return "tool version not embedded; ARO 3.2.5 pinned for import", "partly_pinned_not_embedded"
    return "not_embedded", "not_embedded"


def build(args: argparse.Namespace) -> dict[str, object]:
    inventory = read_tsv(args.inventory)
    genomes = {row["name"]: row for row in read_tsv(args.genome_tsv)}
    strains = {row["name"] for row in read_tsv(args.strain_tsv)}
    family_rows: list[dict[str, object]] = []
    artifact_rows: list[dict[str, object]] = []

    for family, (flag, locator) in FAMILIES.items():
        seen_genomes: set[str] = set()
        selected_rows = sorted((row for row in inventory if row.get(flag) == "1"), key=lambda row: row["genome_name"])
        for row_number, source_row in enumerate(selected_rows, start=1):
            if row_number == 1 or row_number % 100 == 0 or row_number == len(selected_rows):
                print(f"{family}: {row_number}/{len(selected_rows)}", file=sys.stderr, flush=True)
            genome_name = source_row["genome_name"]
            if genome_name in seen_genomes:
                raise AssertionError(f"Duplicate {family} source run for {genome_name}")
            seen_genomes.add(genome_name)
            strain_name = source_row["strain_name"]
            version = Path(source_row["annotation_version_path"])
            if "genome_processing_withdrawn" in version.parts:
                raise AssertionError(f"Withdrawn path selected: {version}")
            artifacts = locator(version)
            if not artifacts:
                raise AssertionError(f"Inventory says {family} exists but source contract is incomplete: {version}")
            if len(set(artifacts)) != len(artifacts):
                raise AssertionError(f"Duplicate artifact selected for {family}: {version}")

            genome = genomes.get(genome_name)
            exact_genome = genome is not None
            enigma_isolate = strain_name in strains and (not exact_genome or genome.get("strain_id") == strain_name)
            if not enigma_isolate:
                included = False
                reason = "strain_absent_from_current_coral_strain_export"
            elif not exact_genome:
                included = False
                reason = "exact_genome_name_absent_from_current_coral_genome_export"
            else:
                included = True
                reason = ""

            hashes: list[tuple[str, int, str]] = []
            for artifact in artifacts:
                relative = artifact.relative_to(version).as_posix()
                # Excluded source runs are catalogued but are not frozen as
                # import inputs. Avoid hashing large artifacts that cannot be
                # linked to an exact current CORAL Genome.
                hash_deferred = family == "antismash8" and included and not args.hash_antismash
                digest = sha256(artifact) if included and not hash_deferred else ""
                size = artifact.stat().st_size
                hashes.append((relative, size, digest))
                artifact_rows.append({
                    "source_family": family,
                    "strain_name": strain_name,
                    "genome_name": genome_name,
                    "annotation_version_path": str(version),
                    "relative_artifact_path": relative,
                    "source_modified_date": source_file_date(artifact),
                    "file_size_bytes": size,
                    "sha256": digest,
                    "hash_status": "deferred_to_antismash_brick_build" if hash_deferred else ("complete" if included else "not_applicable_excluded"),
                    "included": "1" if included else "0",
                    "exclusion_reason": reason,
                })
            combined = hashlib.sha256()
            for relative, size, digest in hashes:
                if included and not hash_deferred:
                    combined.update(f"{relative}\t{size}\t{digest}\n".encode())
            if family == "antismash8" and not args.hash_antismash:
                version_value, version_basis = "embedded_pending_parse", "deferred_to_antismash_brick_build"
                run_status = "completed_source_present_details_deferred"
            else:
                version_value, version_basis = source_version(family, artifacts)
                run_status = generation_status(family, artifacts)
            family_rows.append({
                "source_family": family,
                "strain_name": strain_name,
                "source_genome_name": genome_name,
                "coral_genome_name": genome_name if exact_genome else "",
                "annotation_version_path": str(version),
                "source_date_start": min(source_file_date(artifact) for artifact in artifacts),
                "source_date_end": max(source_file_date(artifact) for artifact in artifacts),
                "source_version": version_value,
                "source_version_basis": version_basis,
                "artifact_count": len(artifacts),
                "total_size_bytes": sum(item[1] for item in hashes),
                "artifact_set_sha256": combined.hexdigest() if included and not hash_deferred else "",
                "hash_status": "deferred_to_antismash_brick_build" if hash_deferred else ("complete" if included else "not_applicable_excluded"),
                "generation_status": run_status,
                "included": "1" if included else "0",
                "exclusion_reason": reason,
                "coral_export_snapshot": args.genome_tsv.parent.parent.parent.name,
            })

    # The per-genome EDR inventory only flags the 20 FAMA inputs for which the
    # KBase application produced workbook artifacts.  The preserved KBase
    # report records two additional completed inputs with zero mapped
    # sequences.  They have no per-genome workbook by design, but must remain
    # in the source-run audit and the brick's genome dimension.
    fama_source_rows = read_tsv(args.fama_source_manifest)
    audited_fama = {
        row["source_genome_name"]
        for row in family_rows
        if row["source_family"] == "fama"
    }
    for source_row in fama_source_rows:
        if source_row["inclusion_status"] != "include_completed_zero_hit":
            continue
        genome_name = source_row["genome_name"]
        if genome_name in audited_fama:
            raise AssertionError(f"Duplicate zero-hit FAMA source run: {genome_name}")
        inventory_matches = [row for row in inventory if row["genome_name"] == genome_name]
        if len(inventory_matches) != 1:
            raise AssertionError(
                f"Expected one inventory row for zero-hit FAMA genome {genome_name}, "
                f"found {len(inventory_matches)}"
            )
        inventory_row = inventory_matches[0]
        strain_name = source_row["strain_name"]
        genome = genomes.get(genome_name)
        if genome is None or strain_name not in strains or genome.get("strain_id") != strain_name:
            raise AssertionError(f"Unresolved zero-hit FAMA Genome/Strain: {genome_name}, {strain_name}")
        family_rows.append({
            "source_family": "fama",
            "strain_name": strain_name,
            "source_genome_name": genome_name,
            "coral_genome_name": genome_name,
            "annotation_version_path": inventory_row["annotation_version_path"],
            "source_date_start": source_row["kbase_report_modified_date"],
            "source_date_end": source_row["kbase_report_modified_date"],
            "source_version": "FamaProfiling 1.1.1; nitrogen reference 1.5",
            "source_version_basis": "inferred_from_upstream_commit_before_artifact_date",
            "artifact_count": 0,
            "total_size_bytes": 0,
            "artifact_set_sha256": "",
            "hash_status": "not_applicable_completed_zero_hit",
            "generation_status": "completed_zero_hits",
            "included": "1",
            "exclusion_reason": "",
            "coral_export_snapshot": args.genome_tsv.parent.parent.parent.name,
        })
        audited_fama.add(genome_name)

    family_rows.sort(key=lambda row: (str(row["source_family"]), str(row["source_genome_name"])))

    manifest_dir = args.output_dir / "manifests"
    family_path = manifest_dir / "phenotype_source_family_manifest.tsv"
    artifact_path = manifest_dir / "phenotype_source_artifact_manifest.tsv"
    write_tsv(family_path, list(family_rows[0]), family_rows)
    write_tsv(artifact_path, list(artifact_rows[0]), artifact_rows)
    by_family: dict[str, dict[str, int]] = {}
    for family in FAMILIES:
        rows = [row for row in family_rows if row["source_family"] == family]
        by_family[family] = {
            "available": len(rows),
            "included": sum(row["included"] == "1" for row in rows),
            "excluded": sum(row["included"] == "0" for row in rows),
            "completed_zero_hits": sum(row["generation_status"] == "completed_zero_hits" for row in rows),
            "details_deferred": sum(row["generation_status"] == "completed_source_present_details_deferred" for row in rows),
        }
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "inventory": str(args.inventory.relative_to(ROOT)),
        "coral_genome_export": str(args.genome_tsv.relative_to(ROOT)),
        "coral_strain_export": str(args.strain_tsv.relative_to(ROOT)),
        "source_families": by_family,
        "exclusion_reasons": dict(sorted(Counter(row["exclusion_reason"] for row in family_rows if row["exclusion_reason"]).items())),
        "family_manifest_sha256": sha256(family_path),
        "artifact_manifest_sha256": sha256(artifact_path),
        "status": "frozen_against_local_coral_export_snapshot",
        "review_required": [
            "Refresh the CORAL Genome and Strain exports immediately before import and rebuild this manifest.",
            "Do not inherit predictions between genome versions; exact Genome.name matching is mandatory.",
        ],
        "antismash_hashes_deferred": not args.hash_antismash,
    }
    report_path = args.output_dir / "validation" / "phenotype_source_manifest_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--genome-tsv", type=Path, default=DEFAULT_GENOME_TSV)
    parser.add_argument("--strain-tsv", type=Path, default=DEFAULT_STRAIN_TSV)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--fama-source-manifest", type=Path, default=DEFAULT_FAMA_SOURCE_MANIFEST)
    parser.add_argument("--hash-antismash", action="store_true", help="Hash all included native antiSMASH JSON inputs (large NFS read).")
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(build(parse_args()), indent=2, sort_keys=True))
