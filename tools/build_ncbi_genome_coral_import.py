#!/usr/bin/env python3
"""Build CORAL Genome and provenance imports for ENIGMA genomes annotated by NCBI.

The authoritative predecessor is the ``assembly_name`` submitted to NCBI in
the NCBI genome submission workbooks.  It must not be inferred from the
numeric suffix of the resulting EDR Genome name.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EDR_ROOT = Path("/scratch/jmc/enigma-data-repository/genome_processing")
DEFAULT_STATIC_ROOT = (
    ROOT
    / "sync-coral-to-berdl/exports/sync-20260825-113646/coral_export/static_tsv"
)
DEFAULT_OUTPUT = ROOT / "coral_import/ncbi_genomes_20260921"
DEFAULT_PACKAGE_DATE = "20260921"
NCBI_COPY_METHODS = {
    "genomes_from_refseq/copy_ncbi_genomes_260826.pl",
    "genomes_from_refseq/copy_ncbi_genomes_260827.pl",
}
PROTOCOL_NAME = "annotation pipeline run at NCBI after submission to NCBI"
PROCESS_TERM = "Genome Annotation <PROCESS:0000034>"
PROCESS_PERSON = "John-Marc Chandonia <ENIGMA:0000057>"
PROCESS_CAMPAIGN = "Environmental Atlas <ENIGMA:0000167>"


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, delimiter="\t", fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def require_unique(rows: Iterable[dict[str, str]], key: str, label: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        value = row[key]
        if value in result and row != result[value]:
            raise ValueError(f"conflicting {label} rows for {value!r}")
        result[value] = row
    return result


def load_submission_workbooks(paths: list[Path]) -> dict[str, dict[str, str]]:
    by_biosample: dict[str, dict[str, str]] = {}
    for path in paths:
        workbook = load_workbook(path, read_only=True, data_only=True)
        sheet = workbook["Genome_data"]
        rows = sheet.iter_rows(values_only=True)
        header = next(rows)
        indexes = {str(value): i for i, value in enumerate(header) if value is not None}
        for required in ("biosample_accession", "assembly_name"):
            if required not in indexes:
                raise ValueError(f"{path}: missing Genome_data column {required!r}")
        for values in rows:
            biosample_value = values[indexes["biosample_accession"]]
            if biosample_value is None:
                continue
            biosample = str(biosample_value).strip()
            assembly_value = values[indexes["assembly_name"]]
            if assembly_value is None:
                raise ValueError(f"{path}: {biosample} has no assembly_name")
            record = {
                "biosample": biosample,
                "previous_genome": str(assembly_value).strip(),
                "submitted_filename": (
                    str(values[indexes["filename"]]).strip()
                    if "filename" in indexes and values[indexes["filename"]] is not None
                    else ""
                ),
                "submission_workbook": str(path.relative_to(ROOT)),
            }
            old = by_biosample.get(biosample)
            if old and old["previous_genome"] != record["previous_genome"]:
                raise ValueError(
                    f"conflicting submitted assembly_name values for {biosample}: "
                    f"{old['previous_genome']} versus {record['previous_genome']}"
                )
            by_biosample[biosample] = record
    return by_biosample


def genome_name_from_manifest_path(file_name: str) -> str:
    parts = Path(file_name).parts
    try:
        return parts[parts.index("assembliesAndAnnotations") + 1]
    except (ValueError, IndexError) as exc:
        raise ValueError(f"not an assembliesAndAnnotations path: {file_name}") from exc


def parse_annotation_metadata(gbff: Path) -> dict[str, str]:
    # The structured annotation comment occurs before FEATURES on every record;
    # the first occurrence describes the annotation run for the whole assembly.
    lines: list[str] = []
    with gbff.open(errors="replace", encoding="utf-8") as handle:
        for line in handle:
            lines.append(line)
            if line.startswith("FEATURES") or len(lines) >= 200:
                break
    text = "".join(lines)

    def value(label: str, *, required: bool = True) -> str:
        match = re.search(rf"{re.escape(label)}\s+::\s+(.+)", text)
        if not match:
            if required:
                raise ValueError(f"{gbff}: missing {label!r} in Genome-Annotation-Data")
            return ""
        return match.group(1).strip()

    raw_date = value("Annotation Date").split()[0]
    try:
        annotation_date = datetime.strptime(raw_date, "%m/%d/%Y").date().isoformat()
    except ValueError as exc:
        raise ValueError(f"{gbff}: unrecognized Annotation Date {raw_date!r}") from exc
    return {
        "annotation_provider": value("Annotation Provider"),
        # GenBank records annotated by NCBI do not always include the RefSeq-only
        # Annotation Name field.
        "annotation_name": value("Annotation Name", required=False),
        "annotation_date": annotation_date,
        "annotation_pipeline": value("Annotation Pipeline"),
        "annotation_software_revision": value("Annotation Software revision"),
    }


def assembly_accession_from_gbff(gbff: Path) -> str:
    """Return the NCBI Assembly accession recorded in an annotated GBFF."""
    with gbff.open(errors="replace", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            match = re.search(r"Assembly:\s+(GC[AF]_\d+\.\d+)", line)
            if match:
                return match.group(1)
            if number >= 120:
                break
    raise ValueError(f"{gbff}: no NCBI Assembly accession in the first 120 lines")


def manifest_assembly_accession(edr_root: Path, row: dict[str, str]) -> str | None:
    """Resolve a manifest row to its NCBI Assembly accession.

    Normal copy rows name the accession in ``Inputs``. A corrected EDR record
    may instead have been relocated with ``scripts/withdraw.pl``; in that case
    the copied GBFF remains authoritative for the NCBI accession.
    """
    match = re.search(r"(?:^|/)data/(GC[AF]_\d+\.\d+)(?:/|$)", row["Inputs"])
    if match:
        return match.group(1)
    try:
        return assembly_accession_from_gbff(edr_root / row["File Name"])
    except ValueError:
        # Historical EDR relocations unrelated to this NCBI release can point
        # at Prodigal GFFs or older GBFFs with no Assembly DBLINK.
        return None


def validate_relocated_isolate(
    manifest: dict[str, str], metadata: dict[str, str], assembly_accession: str
) -> None:
    """Validate an intentional EDR rename when old NCBI metadata is stale."""
    isolate = manifest["Isolate ID"]
    metadata_isolate = metadata["EDR Isolate ID"]
    if metadata_isolate == isolate:
        return
    method_match = re.fullmatch(r"scripts/withdraw\.pl\s+(\S+)\s+(\S+)", manifest["Method"])
    if not method_match:
        raise ValueError(
            f"assembly {assembly_accession} metadata names isolate {metadata_isolate}, "
            f"but active manifest names {isolate} without a validated relocation"
        )
    withdrawn_genome, destination_isolate = method_match.groups()
    input_parts = Path(manifest["Inputs"]).parts
    if (
        destination_isolate != isolate
        or not input_parts
        or input_parts[0] != metadata_isolate
        or genome_name_from_manifest_path(manifest["Inputs"]) != withdrawn_genome
    ):
        raise ValueError(
            f"assembly {assembly_accession} has inconsistent relocation provenance: "
            f"metadata isolate={metadata_isolate}, manifest isolate={isolate}, "
            f"method={manifest['Method']!r}, input={manifest['Inputs']!r}"
        )


def single_count(directory: Path, isolate: str, suffix: str) -> int:
    path = directory / f"{isolate}_{suffix}"
    if not path.is_file():
        raise FileNotFoundError(path)
    value = path.read_text(encoding="utf-8").strip()
    try:
        number = int(value)
    except ValueError as exc:
        raise ValueError(f"{path}: expected one integer, found {value!r}") from exc
    if number < 0:
        raise ValueError(f"{path}: negative count {number}")
    return number


def build(args: argparse.Namespace) -> dict[str, object]:
    edr_root = args.edr_root.resolve()
    static_root = args.static_root.resolve()
    output = args.output.resolve()
    workbook_paths = sorted(ROOT.glob("genome_upload/ncbi_submission/**/genome_table_Template_GenomeBatch_part*.xlsx"))
    if not workbook_paths:
        raise FileNotFoundError("no NCBI submission workbooks found")

    manifest_path = edr_root / "manifest.tsv"
    metadata_paths = sorted((edr_root / "genomes_from_refseq").glob("genomes-2026-*.tsv"))
    if not metadata_paths:
        raise FileNotFoundError(edr_root / "genomes_from_refseq/genomes-2026-*.tsv")
    for path in [manifest_path, *metadata_paths, static_root / "Genome.tsv", static_root / "Strain.tsv", static_root / "Protocol.tsv"]:
        if not path.is_file():
            raise FileNotFoundError(path)

    current_genomes = require_unique(read_tsv(static_root / "Genome.tsv"), "name", "Genome")
    current_strains = require_unique(read_tsv(static_root / "Strain.tsv"), "name", "Strain")
    current_protocols = require_unique(read_tsv(static_root / "Protocol.tsv"), "name", "Protocol")
    submissions = load_submission_workbooks(workbook_paths)

    metadata_by_accession: dict[str, dict[str, str]] = {}
    for path in metadata_paths:  # later file deliberately overrides the earlier snapshot
        for row in read_tsv(path):
            accession = row["Assembly Accession"].strip()
            if accession:
                metadata_by_accession[accession] = row

    selected_manifest: list[dict[str, str]] = []
    for row in read_tsv(manifest_path):
        if row["Data Type"] != "Genome":
            continue
        if row["Method"] not in NCBI_COPY_METHODS and not row["Method"].startswith("scripts/withdraw.pl "):
            continue
        accession = manifest_assembly_accession(edr_root, row)
        if accession is not None and accession in metadata_by_accession:
            selected_manifest.append({**row, "assembly_accession": accession})
    manifest_by_genome = require_unique(
        ({**row, "genome_name": genome_name_from_manifest_path(row["File Name"])} for row in selected_manifest),
        "genome_name",
        "NCBI EDR Genome manifest",
    )

    # These are exactly all active EDR Genome records absent from the frozen
    # CORAL export, not merely a hand-selected phenotype subset.
    all_missing_edr: set[str] = set()
    for row in read_tsv(manifest_path):
        if row["Data Type"] != "Genome" or "assembliesAndAnnotations" not in row["File Name"]:
            continue
        name = genome_name_from_manifest_path(row["File Name"])
        if name not in current_genomes:
            all_missing_edr.add(name)
    if set(manifest_by_genome) != all_missing_edr:
        extra = sorted(all_missing_edr - set(manifest_by_genome))
        absent = sorted(set(manifest_by_genome) - all_missing_edr)
        raise ValueError(
            "NCBI selection is not identical to all EDR genomes absent from CORAL; "
            f"non-NCBI missing={extra[:10]}, already-present selected={absent[:10]}"
        )

    audit_rows: list[dict[str, object]] = []
    exception_rows: list[dict[str, object]] = []
    genome_rows: list[dict[str, object]] = []
    process_rows: list[dict[str, object]] = []
    for new_genome, manifest in sorted(manifest_by_genome.items()):
        isolate = manifest["Isolate ID"]
        try:
            manifest_date = datetime.strptime(manifest["Date"], "%Y-%m-%d").date().isoformat()
        except ValueError as exc:
            raise ValueError(
                f"new Genome {new_genome} has invalid manifest Date {manifest['Date']!r}"
            ) from exc
        if new_genome in current_genomes:
            raise ValueError(f"new Genome already exists in frozen CORAL export: {new_genome}")
        if isolate not in current_strains:
            raise ValueError(f"new Genome {new_genome} refers to missing Strain {isolate}")
        assembly_accession = manifest["assembly_accession"]
        metadata = metadata_by_accession.get(assembly_accession)
        if metadata is None:
            raise ValueError(f"new Genome {new_genome} has no NCBI metadata row for {assembly_accession}")
        validate_relocated_isolate(manifest, metadata, assembly_accession)
        submitted = submissions.get(metadata["BioSample"])
        if submitted is None:
            raise ValueError(f"new Genome {new_genome} has no submission workbook row")
        previous_genome = submitted["previous_genome"]
        if previous_genome not in current_genomes:
            raise ValueError(f"predecessor {previous_genome} for {new_genome} is absent from CORAL")
        previous_strain = current_genomes[previous_genome].get("strain_id") or current_genomes[previous_genome].get("strain")
        if previous_strain != isolate:
            exception_rows.append(
                {
                    "new_genome": new_genome,
                    "edr_isolate": isolate,
                    "biosample": metadata["BioSample"],
                    "previous_genome": previous_genome,
                    "previous_genome_strain": previous_strain,
                    "submitted_filename": submitted["submitted_filename"],
                    "assembly_accession": metadata["Assembly Accession"],
                    "organism": metadata["Organism"],
                    "reason": (
                        "The exact submitted predecessor belongs to a different CORAL Strain "
                        "than the EDR isolate/name. Do not create the Genome until the EDR/name "
                        "and intended Strain are reconciled."
                    ),
                }
            )
            continue

        gbff = edr_root / manifest["File Name"]
        if not gbff.is_file():
            raise FileNotFoundError(gbff)
        if assembly_accession != metadata["Assembly Accession"]:
            raise ValueError(
                f"assembly accession mismatch for {new_genome}: manifest={assembly_accession} "
                f"metadata={metadata['Assembly Accession']}"
            )
        directory = gbff.parent
        n_contigs = single_count(directory, isolate, "contig_count.txt")
        n_features = single_count(directory, isolate, "gene_count.txt")
        annotation = parse_annotation_metadata(gbff)
        link = (
            f"enigma-data-repository/genome_processing/{isolate}/"
            f"assembliesAndAnnotations/{new_genome}/"
        )
        genome_rows.append(
            {
                "name": new_genome,
                "strain": isolate,
                "n_contigs": n_contigs,
                "n_features": n_features,
                "link": link,
            }
        )
        process_rows.append(
            {
                "process": PROCESS_TERM,
                "person": PROCESS_PERSON,
                "campaign": PROCESS_CAMPAIGN,
                "protocol": PROTOCOL_NAME,
                "date_start": manifest_date,
                "date_end": manifest_date,
                "input_objects": f"Genome: {previous_genome}",
                "output_objects": f"Genome: {new_genome}",
            }
        )
        audit_rows.append(
            {
                "new_genome": new_genome,
                "strain": isolate,
                "metadata_edr_isolate": metadata["EDR Isolate ID"],
                "previous_genome": previous_genome,
                "submission_id": metadata["Submission ID"],
                "bioproject": metadata["BioProject"],
                "biosample": metadata["BioSample"],
                "wgs_accession": metadata["WGS Accession"],
                "assembly_accession": metadata["Assembly Accession"],
                "organism": metadata["Organism"],
                "n_contigs": n_contigs,
                "n_features": n_features,
                "edr_link": link,
                "edr_gbff": manifest["File Name"],
                "edr_manifest_release_date": manifest["Date"],
                "edr_manifest_method": manifest["Method"],
                "edr_manifest_input": manifest["Inputs"],
                **annotation,
                "submission_workbook": submitted["submission_workbook"],
            }
        )

    if len(genome_rows) + len(exception_rows) != len(submissions) or len(genome_rows) + len(exception_rows) != len(metadata_by_accession):
        raise ValueError(
            f"scope mismatch: genomes={len(genome_rows)}, exceptions={len(exception_rows)}, submissions={len(submissions)}, "
            f"metadata accessions={len(metadata_by_accession)}"
        )

    package_date = args.package_date
    genome_path = output / f"static/Genome_ncbi_annotations_{package_date}.tsv"
    protocol_path = output / f"static/Protocol_ncbi_annotation_{package_date}.tsv"
    process_path = output / f"process/process_ncbi_genome_annotation_{package_date}.tsv"
    audit_path = output / f"reports/ncbi_genome_annotation_crosswalk_{package_date}.tsv"
    exception_path = output / f"reports/blocked_cross_strain_submissions_{package_date}.tsv"
    report_path = output / "reports/build_report.json"
    write_tsv(genome_path, ["name", "strain", "n_contigs", "n_features", "link"], genome_rows)
    write_tsv(
        protocol_path,
        ["name", "description", "link"],
        []
        if PROTOCOL_NAME in current_protocols
        else [
            {
                "name": PROTOCOL_NAME,
                "description": (
                    "NCBI Prokaryotic Genome Annotation Pipeline (PGAP) run by NCBI "
                    "after ENIGMA submitted assembled genomes. This batch contains PGAP "
                    "software revisions 6.10 and 6.11; the exact revision and annotation "
                    "date for each Genome are recorded in the package audit crosswalk."
                ),
                "link": "https://www.ncbi.nlm.nih.gov/genome/annotation_prok/",
            }
        ],
    )
    write_tsv(
        process_path,
        ["process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"],
        process_rows,
    )
    write_tsv(audit_path, list(audit_rows[0]), audit_rows)
    write_tsv(
        exception_path,
        [
            "new_genome",
            "edr_isolate",
            "biosample",
            "previous_genome",
            "previous_genome_strain",
            "submitted_filename",
            "assembly_accession",
            "organism",
            "reason",
        ],
        exception_rows,
    )

    source_paths = [
        manifest_path,
        *metadata_paths,
        *workbook_paths,
        static_root / "Genome.tsv",
        static_root / "Strain.tsv",
        static_root / "Protocol.tsv",
    ]
    report: dict[str, object] = {
        "status": "partial_blocked_cross_strain_submission" if exception_rows else "ready_against_frozen_coral_export",
        "frozen_coral_static_root": str(static_root),
        "edr_root": str(edr_root),
        "counts": {
            "all_edr_genomes_absent_from_frozen_coral": len(all_missing_edr),
            "new_genome_rows": len(genome_rows),
            "blocked_genome_rows": len(exception_rows),
            "new_strain_rows": 0,
            "new_protocol_rows": 0 if PROTOCOL_NAME in current_protocols else 1,
            "genome_annotation_process_rows": len(process_rows),
        },
        "pgap_revisions": dict(sorted(Counter(str(row["annotation_software_revision"]) for row in audit_rows).items())),
        "annotation_providers": dict(sorted(Counter(str(row["annotation_provider"]) for row in audit_rows).items())),
        "submission_ids": dict(sorted(Counter(str(row["submission_id"]) for row in audit_rows).items())),
        "edr_copy_methods": dict(sorted(Counter(str(row["edr_manifest_method"]) for row in audit_rows).items())),
        "assertions": {
            "all_new_genomes_have_existing_strains": True,
            "all_staged_genomes_have_existing_predecessor_genomes": True,
            "predecessors_are_exact_submitted_assembly_names": True,
            "all_staged_genomes_have_one_process_row": True,
            "all_edr_genomes_missing_from_frozen_coral_are_accounted_for": True,
            "all_edr_genomes_missing_from_frozen_coral_are_ready": not exception_rows,
            "new_genome_names_are_absent_from_frozen_coral": True,
        },
        "source_sha256": {str(path): sha256(path) for path in source_paths},
        "output_sha256": {
            str(path.relative_to(output)): sha256(path)
            for path in (genome_path, protocol_path, process_path, audit_path, exception_path)
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edr-root", type=Path, default=DEFAULT_EDR_ROOT)
    parser.add_argument("--static-root", type=Path, default=DEFAULT_STATIC_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--package-date", default=DEFAULT_PACKAGE_DATE)
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(build(parse_args()), indent=2, sort_keys=True))
