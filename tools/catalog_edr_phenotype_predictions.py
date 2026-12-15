#!/usr/bin/env python3
"""Inventory trait and phenotype-prediction outputs in an ENIGMA EDR checkout.

The inventory deliberately distinguishes three questions:

1. Is the underlying annotation artifact present in the EDR?
2. Can a parser in realmarcin/trait-onto-map consume that artifact?
3. Does that repository's current batch_parse_to_tsv.sh select and pass it
   correctly?

Only metadata and small directory listings are inspected; annotation payloads
are not copied or modified.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable


Detector = Callable[[Path], bool]


def exists(path: Path, relative: str) -> bool:
    return (path / relative).is_file()


def any_file(path: Path, patterns: Iterable[str]) -> bool:
    return any(any(path.glob(pattern)) for pattern in patterns)


def any_dir(path: Path, patterns: Iterable[str]) -> bool:
    return any(any(candidate.is_dir() for candidate in path.glob(pattern)) for pattern in patterns)


@dataclass(frozen=True)
class Family:
    key: str
    label: str
    category: str
    marcin_coverage: str
    detector: Detector
    expected_input: str
    interpretation: str


FAMILIES = (
    Family(
        "dram_gene_annotations",
        "DRAM gene annotations",
        "supporting_gene_annotation",
        "handled",
        lambda p: exists(p, "dram/annotation/annotations.tsv")
        or any_file(p, ("*_dram_summary.tsv",)),
        "dram/annotation/annotations.tsv or *_dram_summary.tsv",
        "Gene-level KO, Pfam, CAZy, EC, and product calls; not a distilled organism phenotype.",
    ),
    Family(
        "gtdbtk_classification",
        "GTDB-Tk classification",
        "taxonomy",
        "handled_but_omitted_from_batch",
        lambda p: any_file(
            p,
            (
                "gtdbtk*/gtdbtk.bac120.summary.tsv",
                "gtdbtk*/gtdbtk.ar53.summary.tsv",
                "gtdbtk*/classify/gtdbtk.bac120.summary.tsv",
                "gtdbtk*/classify/gtdbtk.ar53.summary.tsv",
            ),
        ),
        "a gtdbtk* directory containing a bacterial or archaeal summary",
        "Taxonomic context rather than a phenotype prediction.",
    ),
    Family(
        "gapmind_summary",
        "GapMind pathway summary",
        "phenotype_prediction",
        "handled",
        lambda p: any_file(p, ("*_gapmind_summary.tsv", "*_gapmind-2022-10-28_summary.tsv")),
        "*_gapmind_summary.tsv or legacy *_gapmind-2022-10-28_summary.tsv",
        "Amino-acid biosynthesis and carbon-source utilization completeness calls.",
    ),
    Family(
        "rgi_native_or_summary",
        "RGI/CARD resistance predictions",
        "phenotype_prediction",
        "handled_but_batch_uses_summary_only",
        lambda p: any_file(p, ("*_rgi_summary.tsv", "rgi/*-rgi.txt")),
        "*_rgi_summary.tsv or rgi/*-rgi.txt",
        "Antimicrobial resistance genes, drug classes, and resistance mechanisms.",
    ),
    Family(
        "checkm_summary",
        "CheckM quality metrics",
        "quality",
        "handled_but_omitted_from_batch",
        lambda p: any_file(p, ("*_checkm_summary.tsv",)),
        "*_checkm_summary.tsv",
        "Assembly completeness and contamination; quality metadata, not phenotype.",
    ),
    Family(
        "bakta_tsv",
        "Bakta annotations",
        "supporting_gene_annotation",
        "handled_but_batch_passes_wrong_path_type",
        lambda p: any_file(p, ("bakta/*.bakta.tsv",)),
        "bakta/*.bakta.tsv",
        "Gene products and database cross-references; the parser expects the TSV, not its directory.",
    ),
    Family(
        "virsorter2_predictions",
        "VirSorter2 viral predictions",
        "phenotype_or_genome_feature_prediction",
        "handled",
        lambda p: exists(p, "virsorter2/final-viral-score.tsv")
        or exists(p, "virsorter2/final-viral-boundary.tsv"),
        "virsorter2 directory with final-viral-score.tsv and/or final-viral-boundary.tsv",
        "Predicted viral/proviral sequence content and scores.",
    ),
    Family(
        "barrnap_rrna",
        "Barrnap rRNA/16S results",
        "structural_and_taxonomic_context",
        "handled_but_omitted_from_batch",
        lambda p: any_file(
            p,
            ("barrnap/*_aligned_all_16S.tsv", "barrnap/*_genomic_rRNA.fna", "barrnap/strain.txt"),
        ),
        "barrnap directory containing aligned 16S, genomic rRNA, or strain.txt",
        "Structural RNA and nearest-16S context rather than a phenotype prediction.",
    ),
    Family(
        "bacant_predictions",
        "BacAnt AMR/mobile-element predictions",
        "phenotype_or_genome_feature_prediction",
        "handled",
        lambda p: any_file(
            p,
            (
                "bacant/AMR.tsv",
                "bacant/AMR.possible.tsv",
                "bacant/transposon.possible.tsv",
                "bacant/replicon.tsv",
                "bacant/integrons.detail.tsv",
            ),
        ),
        "bacant directory containing AMR and/or mobile-element tables",
        "Resistance determinants plus transposon, plasmid-replicon, and integron predictions.",
    ),
    Family(
        "find_environmental_results",
        "Environmental read-mapping results",
        "ecological_context",
        "handled_but_batch_passes_wrong_path_type",
        lambda p: any_file(p, ("find_environmental/*.tab",)),
        "find_environmental directory containing *.tab comparisons",
        "Environmental occurrence evidence, not an intrinsic genome phenotype; the parser expects the directory.",
    ),
    Family(
        "microtraits_predictions",
        "MicroTrait phenotype predictions",
        "phenotype_prediction",
        "handled",
        lambda p: any_file(p, ("microtrait/trait_counts_atgranularity*.tsv",)),
        "microtrait/trait_counts_atgranularity{1,2,3}.tsv",
        "Organism-level binary and quantitative microbial trait predictions.",
    ),
    Family(
        "microtrait_kbase_hits",
        "MicroTrait-KBase bioelement hits",
        "phenotype_supporting_gene_prediction",
        "handled_only_via_sibling_microtrait_directory",
        lambda p: exists(p, "microtrait-kbase/hits.tsv"),
        "microtrait-kbase/hits.tsv, discovered only while parsing sibling microtrait",
        "Gene/model evidence for bioelement pathways; inaccessible when microtrait-kbase exists without microtrait.",
    ),
    Family(
        "antismash_legacy_summary",
        "antiSMASH legacy synthesized summary",
        "phenotype_or_biosynthetic_capability_prediction",
        "handled",
        lambda p: any_file(p, ("*_antismash_summary.tsv",)),
        "*_antismash_summary.tsv",
        "Biosynthetic gene-cluster product types and MiBIG similarities.",
    ),
    Family(
        "checkm2_quality",
        "CheckM2 quality metrics",
        "quality",
        "handled",
        lambda p: exists(p, "checkm2/quality_report.tsv")
        or any_file(p, ("*_checkm2_summary.tsv",)),
        "checkm2/quality_report.tsv or *_checkm2_summary.tsv",
        "Assembly completeness, contamination, and other quality metrics; not phenotype.",
    ),
    Family(
        "dram_distill_product",
        "DRAM distilled metabolism product",
        "phenotype_prediction",
        "not_handled",
        lambda p: exists(p, "dram/distill/product.tsv"),
        "dram/distill/product.tsv",
        "Organism-level pathway completeness and metabolic capability calls collapsed from DRAM gene evidence.",
    ),
    Family(
        "dram_distill_workbook",
        "DRAM metabolism summary workbook",
        "phenotype_prediction_and_evidence",
        "not_handled",
        lambda p: exists(p, "dram/distill/metabolism_summary.xlsx"),
        "dram/distill/metabolism_summary.xlsx",
        "Detailed module/gene evidence underlying DRAM's organism-level metabolism predictions.",
    ),
    Family(
        "dram_kbase_product",
        "KBase DRAM distilled product",
        "phenotype_prediction",
        "not_handled",
        lambda p: exists(p, "dram-kbase/product.tsv"),
        "dram-kbase/product.tsv",
        "Alternative DRAM organism-level product generated by the KBase workflow.",
    ),
    Family(
        "antismash8_native",
        "antiSMASH 8 native results",
        "phenotype_or_biosynthetic_capability_prediction",
        "not_handled",
        lambda p: any_file(p, ("antismash-8.0/*/*.json", "antismash-8.0/*/*.region*.gbk")),
        "antismash-8.0/<genome>/*.json and/or *.region*.gbk",
        "Current BGC product and region predictions; Marcin's parser only reads a separately synthesized legacy summary TSV.",
    ),
    Family(
        "fama_profile",
        "FAMA genome function/taxonomy profile",
        "phenotype_prediction",
        "not_handled",
        lambda p: any_file(p, ("fama/*genome_function_taxonomy_profile*.xlsx",)),
        "fama/*genome_function_taxonomy_profile*.xlsx",
        "Taxonomically resolved functional calls such as NirK and NosZ2 with score, identity, and raw count.",
    ),
    Family(
        "eggnog_annotations",
        "eggNOG annotations",
        "supporting_gene_annotation",
        "not_handled",
        lambda p: any_file(p, ("eggnog/*.emapper.annotations",)),
        "eggnog/*.emapper.annotations",
        "Gene-level orthology/function annotations that can support later phenotype inference; not direct phenotype calls.",
    ),
)


DETAIL_DETECTORS: dict[str, Detector] = {
    "dram_annotation_tsv": lambda p: exists(p, "dram/annotation/annotations.tsv"),
    "dram_top_level_summary": lambda p: any_file(p, ("*_dram_summary.tsv",)),
    "gapmind_current_summary": lambda p: any_file(p, ("*_gapmind_summary.tsv",)),
    "gapmind_legacy_summary": lambda p: any_file(p, ("*_gapmind-2022-10-28_summary.tsv",)),
    "rgi_native_txt": lambda p: any_file(p, ("rgi/*-rgi.txt",)),
    "rgi_top_level_summary": lambda p: any_file(p, ("*_rgi_summary.tsv",)),
    "antismash8_json": lambda p: any_file(p, ("antismash-8.0/*/*.json",)),
    "antismash8_region_gbk": lambda p: any_file(p, ("antismash-8.0/*/*.region*.gbk",)),
    "microtrait_all_three_granularities": lambda p: all(
        exists(p, f"microtrait/trait_counts_atgranularity{granularity}.tsv")
        for granularity in (1, 2, 3)
    ),
    "environmental_top_level_cov": lambda p: any_file(p, ("*_environmental_samples.cov",)),
}


def iter_strains(root: Path):
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if entry.is_dir():
            yield entry


def iter_versions(strain: Path):
    annotation_root = strain / "assembliesAndAnnotations"
    if not annotation_root.is_dir():
        return
    for entry in sorted(annotation_root.iterdir(), key=lambda p: p.name):
        if entry.is_dir():
            yield entry


def bool_text(value: bool) -> str:
    return "1" if value else "0"


def write_tsv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("/scratch/jmc/enigma-data-repository/genome_processing"),
        help="Active EDR genome_processing directory",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    root_requested = args.root.absolute()
    root = args.root.resolve()
    output_dir = args.output_dir.resolve()
    if not root.is_dir():
        parser.error(f"EDR root is not a directory: {root}")
    output_dir.mkdir(parents=True, exist_ok=True)

    version_rows: list[dict[str, object]] = []
    strain_rows: list[dict[str, object]] = []
    no_version_rows: list[dict[str, object]] = []
    counts: Counter[str] = Counter()
    detail_counts: Counter[str] = Counter()
    combo_counts: Counter[str] = Counter()
    top_level_directory_counts: Counter[str] = Counter()

    strains = list(iter_strains(root))
    for strain_index, strain in enumerate(strains, start=1):
        if strain_index == 1 or strain_index % 100 == 0 or strain_index == len(strains):
            print(
                f"Scanning active EDR strain {strain_index}/{len(strains)}: {strain.name}",
                file=sys.stderr,
                flush=True,
            )
        versions = list(iter_versions(strain) or ())
        if not versions:
            no_version_rows.append(
                {
                    "strain_name": strain.name,
                    "strain_path": str(strain),
                    "assemblies_and_annotations_exists": bool_text(
                        (strain / "assembliesAndAnnotations").is_dir()
                    ),
                }
            )
            continue

        for version in versions:
            detected = {family.key: family.detector(version) for family in FAMILIES}
            details = {key: detector(version) for key, detector in DETAIL_DETECTORS.items()}
            for key, present in detected.items():
                counts[key] += int(present)
            for key, present in details.items():
                detail_counts[key] += int(present)
            for child in version.iterdir():
                if child.is_dir():
                    top_level_directory_counts[child.name] += 1

            # These combinations expose current integration gaps directly.
            combo_counts["microtrait_kbase_without_microtrait"] += int(
                detected["microtrait_kbase_hits"] and not detected["microtraits_predictions"]
            )
            combo_counts["antismash8_without_legacy_summary"] += int(
                detected["antismash8_native"] and not detected["antismash_legacy_summary"]
            )
            combo_counts["dram_distill_without_gene_annotations"] += int(
                detected["dram_distill_product"] and not detected["dram_gene_annotations"]
            )

            # Current batch driver is hard-coded to version .1 and selects only
            # ten families. Two selected families are passed the wrong path type.
            is_dot_one = version.name == f"{strain.name}.1"
            batch_selected = {
                "dram": is_dot_one and exists(version, "dram/annotation/annotations.tsv"),
                "gapmind": is_dot_one and any_file(version, (f"{strain.name}_gapmind_summary.tsv",)),
                "rgi": is_dot_one and any_file(version, (f"{strain.name}_rgi_summary.tsv",)),
                "checkm2": is_dot_one and exists(version, "checkm2/quality_report.tsv"),
                "antismash": is_dot_one and any_file(version, (f"{strain.name}_antismash_summary.tsv",)),
                "bacant": is_dot_one and (version / "bacant").is_dir(),
                "virsorter2": is_dot_one and (version / "virsorter2").is_dir(),
                "find_environmental": is_dot_one
                and any_file(version, (f"{strain.name}_environmental_samples.cov",)),
                "bakta": is_dot_one and (version / "bakta").is_dir(),
                "microtraits": is_dot_one and (version / "microtrait").is_dir(),
            }
            valid_batch_inputs = sum(batch_selected.values()) - int(batch_selected["bakta"]) - int(
                batch_selected["find_environmental"]
            )

            row: dict[str, object] = {
                "strain_name": strain.name,
                "genome_name": version.name,
                "annotation_version_path": str(version),
                "is_version_1": bool_text(is_dot_one),
                "contigs_fasta": bool_text(any_file(version, ("*_contigs.fasta",))),
                "current_batch_selected_inputs": sum(batch_selected.values()),
                "current_batch_valid_inputs": valid_batch_inputs,
            }
            row.update({key: bool_text(value) for key, value in detected.items()})
            row.update({key: bool_text(value) for key, value in details.items()})
            version_rows.append(row)

        latest = max(
            versions,
            key=lambda p: (
                int(p.name.rsplit(".", 1)[1])
                if p.name.rsplit(".", 1)[-1].isdigit()
                else -1,
                p.name,
            ),
        )
        matching_rows = [row for row in version_rows if row["strain_name"] == strain.name]
        latest_row = next(row for row in matching_rows if row["genome_name"] == latest.name)
        strain_row: dict[str, object] = {
            "strain_name": strain.name,
            "annotation_version_count": len(versions),
            "latest_genome_name": latest.name,
            "latest_annotation_version_path": str(latest),
        }
        for family in FAMILIES:
            strain_row[f"any_{family.key}"] = bool_text(
                any(row[family.key] == "1" for row in matching_rows)
            )
            strain_row[f"latest_{family.key}"] = latest_row[family.key]
        strain_rows.append(strain_row)

    version_fields = [
        "strain_name",
        "genome_name",
        "annotation_version_path",
        "is_version_1",
        "contigs_fasta",
        "current_batch_selected_inputs",
        "current_batch_valid_inputs",
        *[family.key for family in FAMILIES],
        *DETAIL_DETECTORS,
    ]
    write_tsv(output_dir / "edr_annotation_version_inventory.tsv", version_fields, version_rows)
    strain_fields = [
        "strain_name",
        "annotation_version_count",
        "latest_genome_name",
        "latest_annotation_version_path",
        *[f"any_{family.key}" for family in FAMILIES],
        *[f"latest_{family.key}" for family in FAMILIES],
    ]
    write_tsv(output_dir / "edr_strain_inventory.tsv", strain_fields, strain_rows)
    write_tsv(
        output_dir / "edr_strains_without_annotation_versions.tsv",
        ["strain_name", "strain_path", "assemblies_and_annotations_exists"],
        no_version_rows,
    )

    total_versions = len(version_rows)
    strains_with_versions = len(strain_rows)
    family_rows = []
    for family in FAMILIES:
        count = counts[family.key]
        family_rows.append(
            {
                "key": family.key,
                "label": family.label,
                "category": family.category,
                "marcin_coverage": family.marcin_coverage,
                "annotation_versions_with_artifact": count,
                "total_annotation_versions": total_versions,
                "percent_of_annotation_versions": f"{100.0 * count / total_versions:.2f}" if total_versions else "0.00",
                "strains_with_artifact_in_any_version": sum(
                    int(row[f"any_{family.key}"] == "1") for row in strain_rows
                ),
                "strains_with_artifact_in_latest_version": sum(
                    int(row[f"latest_{family.key}"] == "1") for row in strain_rows
                ),
                "strains_with_annotation_versions": strains_with_versions,
                "expected_input": family.expected_input,
                "interpretation": family.interpretation,
            }
        )
    write_tsv(
        output_dir / "edr_prediction_family_catalog.tsv",
        [
            "key",
            "label",
            "category",
            "marcin_coverage",
            "annotation_versions_with_artifact",
            "total_annotation_versions",
            "percent_of_annotation_versions",
            "strains_with_artifact_in_any_version",
            "strains_with_artifact_in_latest_version",
            "strains_with_annotation_versions",
            "expected_input",
            "interpretation",
        ],
        family_rows,
    )
    write_tsv(
        output_dir / "edr_top_level_directory_counts.tsv",
        ["directory_name", "annotation_version_count"],
        [
            {"directory_name": name, "annotation_version_count": count}
            for name, count in sorted(top_level_directory_counts.items())
        ],
    )

    summary = {
        "inventory_generated_utc": datetime.now(timezone.utc).isoformat(),
        "edr_root": str(root_requested),
        "edr_root_resolved": str(root),
        "strain_directories": len(strains),
        "annotation_version_directories": total_versions,
        "strains_without_annotation_versions": len(no_version_rows),
        "family_counts": dict(sorted(counts.items())),
        "detailed_artifact_counts": dict(sorted(detail_counts.items())),
        "family_strain_counts_any_version": {
            family.key: sum(int(row[f"any_{family.key}"] == "1") for row in strain_rows)
            for family in FAMILIES
        },
        "family_strain_counts_latest_version": {
            family.key: sum(int(row[f"latest_{family.key}"] == "1") for row in strain_rows)
            for family in FAMILIES
        },
        "cross_family_gap_counts": dict(sorted(combo_counts.items())),
        "version_1_directories": sum(int(row["is_version_1"] == "1") for row in version_rows),
        "non_version_1_directories": sum(int(row["is_version_1"] == "0") for row in version_rows),
        "strains_whose_latest_version_is_1": sum(
            int(row["latest_genome_name"] == f"{row['strain_name']}.1") for row in strain_rows
        ),
        "scope_note": "Active genome_processing only; genome_processing_withdrawn is excluded.",
    }
    with (output_dir / "edr_inventory_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
