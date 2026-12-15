#!/usr/bin/env python3
"""Build FAMA Taxon/rank crosswalks and missing CORAL Taxon additions."""

from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook


RANK_MAP = {
    "norank": ("ME:0000503", "unranked"),
    "superkingdom": ("ME:0000351", "taxonomic domain"),
    "phylum": ("ME:0000252", "phylum"),
    "class": ("ME:0000253", "class"),
    "order": ("ME:0000254", "order"),
    "family": ("ME:0000255", "family"),
    "genus": ("ME:0000256", "genus"),
    "species": ("ME:0000257", "species"),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def collect_fama_assignments(inventory_path: Path) -> tuple[list[Path], Counter[tuple[str, str]]]:
    workbooks: list[Path] = []
    assignments: Counter[tuple[str, str]] = Counter()
    for row in read_tsv(inventory_path):
        if row.get("fama_profile") != "1":
            continue
        version_path = Path(row["annotation_version_path"])
        matches = sorted(Path(path) for path in glob.glob(str(version_path / "fama" / "*genome_function_taxonomy_profile*.xlsx")))
        if len(matches) != 1:
            raise AssertionError(f"Expected one FAMA workbook under {version_path}, found {len(matches)}")
        workbook = matches[0]
        workbooks.append(workbook)
        sheet = load_workbook(workbook, read_only=True, data_only=True).active
        seen: set[tuple[str, str]] = set()
        for values in sheet.iter_rows(min_row=3, values_only=True):
            rank = "" if values[1] is None else str(values[1]).strip()
            taxon_name = "" if values[2] is None else str(values[2]).strip()
            if not rank or not taxon_name:
                raise AssertionError(f"Blank FAMA rank/taxon in {workbook}: {values[:3]}")
            key = (rank, taxon_name)
            if key in seen:
                raise AssertionError(f"Duplicate FAMA rank/taxon row in {workbook}: {key}")
            seen.add(key)
            assignments[key] += 1
    if set(rank for rank, _ in assignments) != set(RANK_MAP):
        raise AssertionError(f"Unexpected FAMA rank domain: {sorted(set(rank for rank, _ in assignments))}")
    return sorted(workbooks), assignments


def collect_ncbi_matches(obo_path: Path, wanted_names: set[str]) -> dict[str, list[tuple[str, str]]]:
    wanted = {name.casefold() for name in wanted_names}
    matches: dict[str, list[tuple[str, str]]] = defaultdict(list)
    current_id = ""
    current_name = ""

    def flush() -> None:
        if current_id and current_name and current_name.casefold() in wanted:
            matches[current_name.casefold()].append((current_name, current_id))

    with obo_path.open(encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            if line == "[Term]" or line.startswith("["):
                flush()
                current_id = ""
                current_name = ""
            elif line.startswith("id: NCBITaxon:"):
                current_id = line.split(": ", 1)[1]
            elif line.startswith("name: "):
                current_name = line[6:]
    flush()
    return matches


def build(
    inventory_path: Path,
    taxon_tsv: Path,
    ncbitaxon_obo: Path,
    output_dir: Path,
) -> dict[str, object]:
    workbooks, assignments = collect_fama_assignments(inventory_path)
    source_names = {name for _, name in assignments}

    taxon_rows = read_tsv(taxon_tsv)
    if list(taxon_rows[0]) != ["id", "name", "ncbi_taxid"]:
        raise AssertionError(f"Unexpected Taxon.tsv headers: {list(taxon_rows[0])}")
    by_name = {row["name"]: row for row in taxon_rows}
    by_taxid: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in taxon_rows:
        if row["ncbi_taxid"]:
            by_taxid[row["ncbi_taxid"]].append(row)

    ncbi_matches = collect_ncbi_matches(ncbitaxon_obo, source_names - set(by_name))
    crosswalk: list[dict[str, object]] = []
    additions_by_name: dict[str, dict[str, object]] = {}

    for (source_rank, source_name), workbook_count in sorted(assignments.items()):
        rank_id, rank_name = RANK_MAP[source_rank]
        target_name = ""
        target_taxid = ""
        existing_id = ""
        status = ""
        basis = ""

        if source_name.startswith("Unclassified "):
            # FAMA synthesizes these rows when a parent's count exceeds the sum
            # of its children: proteins assigned to the parent and no deeper.
            # They are remainder buckets, not NCBI "unclassified" taxa.
            status = "null_object_ref"
            basis = "FAMA remainder bucket (assigned to the parent taxon and no deeper); not an NCBI taxon"
        elif source_name in by_name:
            existing = by_name[source_name]
            target_name = source_name
            target_taxid = existing["ncbi_taxid"]
            existing_id = existing["id"]
            status = "existing"
            basis = "exact Taxon.name"
        elif source_name == "Unknown":
            status = "null_object_ref"
            basis = "no NCBI taxon; exact source label retained separately"
        else:
            candidates = ncbi_matches.get(source_name.casefold(), [])
            if len(candidates) != 1:
                raise AssertionError(f"Expected one NCBI canonical-name match for {source_name!r}, found {candidates}")
            canonical_name, target_taxid = candidates[0]
            existing_by_id = by_taxid.get(target_taxid, [])
            if len(existing_by_id) > 1:
                raise AssertionError(f"Multiple current Taxon rows for {target_taxid}: {existing_by_id}")
            if existing_by_id:
                existing = existing_by_id[0]
                target_name = existing["name"]
                existing_id = existing["id"]
                status = "existing"
                basis = "existing Taxon.ncbi_taxid"
            elif canonical_name in by_name:
                existing = by_name[canonical_name]
                if existing["ncbi_taxid"] and existing["ncbi_taxid"] != target_taxid:
                    raise AssertionError(f"Taxon name/taxid conflict for {canonical_name}: {existing}")
                target_name = canonical_name
                existing_id = existing["id"]
                status = "existing"
                basis = "canonical NCBI Taxon.name"
            else:
                target_name = canonical_name
                status = "stage_addition"
                basis = "case-insensitive exact NCBI scientific name"
                additions_by_name[target_name] = {"name": target_name, "ncbi_taxid": target_taxid}

        crosswalk.append({
            "source_rank": source_rank,
            "source_taxon_name": source_name,
            "workbook_count": workbook_count,
            "rank_oterm_id": rank_id,
            "rank_oterm_name": rank_name,
            "target_taxon_name": target_name,
            "target_ncbi_taxid": target_taxid,
            "target_status": status,
            "existing_taxon_id": existing_id,
            "mapping_basis": basis,
        })

    additions = [additions_by_name[name] for name in sorted(additions_by_name)]
    if len(source_names) != 68 or len(crosswalk) != 68:
        raise AssertionError((len(source_names), len(crosswalk)))
    remainder_rows = sorted(name for name in source_names if name.startswith("Unclassified "))
    if len(remainder_rows) != 21:
        raise AssertionError(f"Expected 21 FAMA remainder rows, found {len(remainder_rows)}")
    if len(additions) != 5:
        raise AssertionError(f"Expected 5 Taxon additions for current export, found {len(additions)}")
    null_refs = [row["source_taxon_name"] for row in crosswalk if row["target_status"] == "null_object_ref"]
    if sorted(null_refs) != sorted(remainder_rows + ["Unknown"]):
        raise AssertionError(f"Unexpected null Taxon object references: {null_refs}")
    if any(row["name"] in by_name for row in additions):
        raise AssertionError("Addition collides with current Taxon.name")
    if len({row["ncbi_taxid"] for row in additions}) != len(additions):
        raise AssertionError("Duplicate NCBI taxid in staged additions")

    crosswalk_path = output_dir / "mappings" / "fama_taxon_crosswalk.tsv"
    additions_path = output_dir / "static" / "Taxon_fama_additions.tsv"
    rank_path = output_dir / "mappings" / "fama_rank_crosswalk.tsv"
    report_path = output_dir / "validation" / "fama_taxon_dependency_report.json"
    write_tsv(crosswalk_path, list(crosswalk[0]), crosswalk)
    write_tsv(additions_path, ["name", "ncbi_taxid"], additions)
    write_tsv(rank_path, ["source_rank", "rank_oterm_id", "rank_oterm_name"], [
        {"source_rank": rank, "rank_oterm_id": term_id, "rank_oterm_name": term_name}
        for rank, (term_id, term_name) in RANK_MAP.items()
    ])

    report: dict[str, object] = {
        "status": "ok",
        "inventory": str(inventory_path),
        "taxon_export": str(taxon_tsv),
        "taxon_export_sha256": sha256(taxon_tsv),
        "ncbitaxon_obo": str(ncbitaxon_obo),
        "fama_workbooks": len(workbooks),
        "fama_taxonomy_rows": sum(assignments.values()),
        "fama_unique_rank_taxon_assignments": len(assignments),
        "fama_unique_taxon_names": len(source_names),
        "existing_exact_or_taxid_targets": Counter(row["target_status"] for row in crosswalk)["existing"],
        "staged_taxon_additions": len(additions),
        "null_taxon_object_refs": [
            row["source_taxon_name"] for row in crosswalk if row["target_status"] == "null_object_ref"
        ],
        "fama_remainder_rows": remainder_rows,
        "rank_domain": sorted(RANK_MAP),
        "outputs": {
            str(crosswalk_path): sha256(crosswalk_path),
            str(additions_path): sha256(additions_path),
            str(rank_path): sha256(rank_path),
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=Path("phenotype_predictions/edr_annotation_version_inventory.tsv"))
    parser.add_argument(
        "--taxon-tsv",
        type=Path,
        default=Path("sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv/Taxon.tsv"),
    )
    parser.add_argument(
        "--ncbitaxon-obo",
        type=Path,
        default=Path("/home/coral/prod/data_import/ontologies/ncbitaxon.obo"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("coral_import/phenotype_predictions_20260924"),
    )
    args = parser.parse_args()
    print(json.dumps(build(args.inventory, args.taxon_tsv, args.ncbitaxon_obo, args.output_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
