#!/usr/bin/env python3
"""Add newly released NCBI Assembly accessions to the ENIGMA isolate TSV."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EDR_ROOT = Path("/scratch/jmc/enigma-data-repository/genome_processing")
DEFAULT_ISOLATES = ROOT / "260921_ENIGMA_Isolates.tsv"
DEFAULT_REPORT_DIR = ROOT / "coral_import/ncbi_genomes_20260921/reports"
ACCESSION_COLUMN = "Genbank/RefSeq IDs"


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def assembly_accession(edr_root: Path, manifest: dict[str, str]) -> str | None:
    match = re.search(r"(?:^|/)data/(GC[AF]_\d+\.\d+)(?:/|$)", manifest["Inputs"])
    if match:
        return match.group(1)
    if not manifest["Method"].startswith("scripts/withdraw.pl "):
        return None
    gbff = edr_root / manifest["File Name"]
    with gbff.open(errors="replace", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            match = re.search(r"Assembly:\s+(GC[AF]_\d+\.\d+)", line)
            if match:
                return match.group(1)
            if number >= 120:
                break
    return None


def write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, delimiter="\t", fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def update(edr_root: Path, isolates_path: Path, report_dir: Path) -> dict[str, object]:
    metadata_paths = sorted((edr_root / "genomes_from_refseq").glob("genomes-2026-*.tsv"))
    metadata_accessions: set[str] = set()
    for path in metadata_paths:
        for row in read_tsv(path):
            if row["Assembly Accession"].strip():
                metadata_accessions.add(row["Assembly Accession"].strip())
    if not metadata_accessions:
        raise ValueError("no released 2026 NCBI Assembly accessions found")

    accession_to_isolate: dict[str, str] = {}
    manifest_path = edr_root / "manifest.tsv"
    for row in read_tsv(manifest_path):
        if row["Data Type"] != "Genome":
            continue
        accession = assembly_accession(edr_root, row)
        if accession not in metadata_accessions:
            continue
        old = accession_to_isolate.get(accession)
        if old is not None and old != row["Isolate ID"]:
            raise ValueError(f"active assembly {accession} maps to both {old} and {row['Isolate ID']}")
        accession_to_isolate[accession] = row["Isolate ID"]
    if set(accession_to_isolate) != metadata_accessions:
        missing = sorted(metadata_accessions - set(accession_to_isolate))
        raise ValueError(f"released accessions absent from active EDR manifest: {missing[:10]}")

    rows = read_tsv(isolates_path)
    if not rows:
        raise ValueError(f"{isolates_path}: no isolate rows")
    fieldnames = list(rows[0])
    if fieldnames[0] != "Isolate ID" or ACCESSION_COLUMN not in fieldnames:
        raise ValueError(f"{isolates_path}: unexpected headers")
    by_isolate = {row["Isolate ID"]: row for row in rows}
    if len(by_isolate) != len(rows):
        raise ValueError(f"{isolates_path}: duplicate Isolate ID values")

    before_hash = sha256(isolates_path)
    audit_rows: list[dict[str, str]] = []
    for accession, isolate in sorted(accession_to_isolate.items(), key=lambda item: (item[1], item[0])):
        if isolate not in by_isolate:
            raise ValueError(f"released assembly {accession} refers to isolate absent from sheet: {isolate}")
        row = by_isolate[isolate]
        previous = row[ACCESSION_COLUMN].strip()
        identifiers = [value.strip() for value in previous.split(",") if value.strip()]
        action = "already_present"
        if accession not in identifiers:
            identifiers.append(accession)
            row[ACCESSION_COLUMN] = ",".join(identifiers)
            action = "filled_blank" if not previous else "appended"
        audit_rows.append(
            {
                "isolate": isolate,
                "assembly_accession": accession,
                "previous_value": previous,
                "updated_value": row[ACCESSION_COLUMN],
                "action": action,
            }
        )

    write_tsv(isolates_path, fieldnames, rows)
    report_dir.mkdir(parents=True, exist_ok=True)
    audit_path = report_dir / "isolate_accession_updates_20260921.tsv"
    write_tsv(
        audit_path,
        ["isolate", "assembly_accession", "previous_value", "updated_value", "action"],
        audit_rows,
    )
    counts = {action: sum(row["action"] == action for row in audit_rows) for action in ("filled_blank", "appended", "already_present")}
    report = {
        "status": "updated",
        "isolate_tsv": str(isolates_path),
        "edr_root": str(edr_root),
        "released_accessions": len(metadata_accessions),
        "counts": counts,
        "input_sha256": before_hash,
        "output_sha256": sha256(isolates_path),
        "audit_sha256": sha256(audit_path),
        "metadata_sources": [str(path) for path in metadata_paths],
    }
    (report_dir / "isolate_accession_update_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edr-root", type=Path, default=DEFAULT_EDR_ROOT)
    parser.add_argument("--isolates", type=Path, default=DEFAULT_ISOLATES)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    print(json.dumps(update(args.edr_root.resolve(), args.isolates.resolve(), args.report_dir.resolve()), indent=2, sort_keys=True))
