#!/usr/bin/env python3
"""Catalog terms in phenotype-prediction artifacts not parsed by trait-onto-map.

This script consumes edr_annotation_version_inventory.tsv produced by
catalog_edr_phenotype_predictions.py. It reads the small DRAM product TSVs,
the initial region feature in antiSMASH region GenBank files, and FAMA workbook
headers/values. It intentionally does not load the very large antiSMASH JSON
files into memory.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook


NULL_TEXT = {"", "na", "n/a", "nan", "none", "null"}
FALSE_TEXT = {"false", "f", "no", "n"}
TRUE_TEXT = {"true", "t", "yes", "y"}


@dataclass
class Stats:
    versions: set[str] = field(default_factory=set)
    records: int = 0
    non_null: int = 0
    positive: int = 0
    numeric_values: list[float] = field(default_factory=list)
    examples: set[str] = field(default_factory=set)

    def add(self, genome_name: str, value: object) -> None:
        self.versions.add(genome_name)
        self.records += 1
        if value is None:
            return
        text = str(value).strip()
        if text.lower() in NULL_TEXT:
            return
        self.non_null += 1
        if len(self.examples) < 12:
            self.examples.add(text)
        lowered = text.lower()
        if lowered in TRUE_TEXT:
            self.positive += 1
            return
        if lowered in FALSE_TEXT:
            return
        try:
            number = float(text)
        except ValueError:
            self.positive += 1
        else:
            self.numeric_values.append(number)
            if number > 0:
                self.positive += 1


def read_inventory(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def add_dram_products(
    inventory: list[dict[str, str]],
    relative_path: str,
    family: str,
    terms: dict[tuple[str, str], Stats],
) -> None:
    for row in inventory:
        path = Path(row["annotation_version_path"]) / relative_path
        if not path.is_file():
            continue
        with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            for product_row in reader:
                for term, value in product_row.items():
                    if term is None or term.strip().lower() in {"genome", "strain"}:
                        continue
                    terms[(family, term.strip())].add(row["genome_name"], value)


def antismash_region_products(region_path: Path) -> list[str]:
    """Read /product qualifiers only from the top-level region feature."""
    products: list[str] = []
    in_region = False
    with region_path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("     region "):
                in_region = True
                continue
            if in_region and line.startswith("     ") and len(line) > 5 and line[5] != " ":
                break
            if in_region and "/product=" in line:
                value = line.split("/product=", 1)[1].strip().strip('"')
                if value:
                    products.append(value)
    return products


def add_antismash8(
    inventory: list[dict[str, str]], terms: dict[tuple[str, str], Stats]
) -> None:
    family = "antismash8_native"
    for row in inventory:
        version = Path(row["annotation_version_path"])
        for region in version.glob("antismash-8.0/*/*.region*.gbk"):
            for product in antismash_region_products(region):
                terms[(family, product)].add(row["genome_name"], product)


def fama_function_columns(headers: list[object]) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = defaultdict(dict)
    for index, header in enumerate(headers):
        if not isinstance(header, str) or "." not in header:
            continue
        parts = header.rsplit(".", 2)
        if len(parts) != 3:
            continue
        function, _ordinal, measure = parts
        if measure in {"Score", "Identity", "Raw count"}:
            result[function][measure] = index
    return result


def add_fama(inventory: list[dict[str, str]], terms: dict[tuple[str, str], Stats]) -> None:
    family = "fama_profile"
    for row in inventory:
        version = Path(row["annotation_version_path"])
        for workbook_path in version.glob("fama/*genome_function_taxonomy_profile*.xlsx"):
            workbook = load_workbook(workbook_path, read_only=True, data_only=True)
            for sheet in workbook.worksheets:
                rows = sheet.iter_rows(values_only=True)
                try:
                    headers = list(next(rows))
                except StopIteration:
                    continue
                functions = fama_function_columns(headers)
                for values in rows:
                    for function, measures in functions.items():
                        score_index = measures.get("Score")
                        score = values[score_index] if score_index is not None and score_index < len(values) else None
                        # FAMA values are taxonomically resolved.  Record every
                        # genome/taxon/function cell, including source nulls and
                        # zeros; selecting the last non-null taxonomic row loses
                        # both lineage context and legitimate aggregate rows.
                        terms[(family, function)].add(row["genome_name"], score)
            workbook.close()


def write_catalog(path: Path, terms: dict[tuple[str, str], Stats]) -> None:
    fields = [
        "family",
        "term",
        "annotation_versions_with_term",
        "prediction_records",
        "non_null_values",
        "positive_values",
        "numeric_min",
        "numeric_max",
        "value_examples",
        "aggregation_note",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for (family, term), stats in sorted(terms.items()):
            if family == "antismash8_native":
                note = "One record per antiSMASH region /product qualifier."
            elif family == "fama_profile":
                note = (
                    "One record per workbook/taxon/function cell; all taxonomic levels are retained, "
                    "source zeros remain zero, and null cells remain null."
                )
            else:
                note = "One record per DRAM product row; positive means true, numeric > 0, or non-empty text."
            writer.writerow(
                {
                    "family": family,
                    "term": term,
                    "annotation_versions_with_term": len(stats.versions),
                    "prediction_records": stats.records,
                    "non_null_values": stats.non_null,
                    "positive_values": stats.positive,
                    "numeric_min": min(stats.numeric_values) if stats.numeric_values else "",
                    "numeric_max": max(stats.numeric_values) if stats.numeric_values else "",
                    "value_examples": " | ".join(sorted(stats.examples)),
                    "aggregation_note": note,
                }
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    inventory = read_inventory(args.inventory)
    terms: dict[tuple[str, str], Stats] = defaultdict(Stats)
    add_dram_products(inventory, "dram/distill/product.tsv", "dram_distill_product", terms)
    add_dram_products(inventory, "dram-kbase/product.tsv", "dram_kbase_product", terms)
    add_antismash8(inventory, terms)
    add_fama(inventory, terms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_catalog(args.output, terms)
    print(f"Wrote {len(terms)} prediction terms to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
