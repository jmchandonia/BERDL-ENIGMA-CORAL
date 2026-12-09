#!/usr/bin/env python3

import csv
import re
from pathlib import Path


GROWTH_MEDIA_DIR = Path("/mnt/net/ipa.jmcnet/data/h/jmc/data/enigma/growth/growth_media")
COMPOUNDS_PATH = GROWTH_MEDIA_DIR / "Compounds.tsv"
SIMPLE_PATH = GROWTH_MEDIA_DIR / "media_mixes_compounds_simple.txt"
OUTPUT_PATH = GROWTH_MEDIA_DIR / "media_mixes_compounds_simple_cas.tsv"


def normalize(value: str) -> str:
    return " ".join(value.strip().lower().split())


def split_synonyms(value: str) -> list[str]:
    if not value.strip():
        return []
    return [part.strip() for part in re.split(r"[;,]", value) if part.strip()]


def load_compound_index(path: Path) -> dict[str, dict[str, str]]:
    index: dict[str, dict[str, str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            compound = (row.get("Compound") or "").strip()
            if not compound:
                continue

            cas = (row.get("CAS") or "").strip() or "none"
            aliases = [compound] + split_synonyms(row.get("Synonyms") or "")
            for alias in aliases:
                key = normalize(alias)
                index.setdefault(
                    key,
                    {
                        "cas": cas,
                        "matched_compound": compound,
                        "matched_via": alias,
                    },
                )
    return index


def load_simple_terms(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip()]


def main() -> None:
    compound_index = load_compound_index(COMPOUNDS_PATH)
    simple_terms = load_simple_terms(SIMPLE_PATH)

    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["cas", "compound", "matched_compound", "matched_via", "status"])
        for compound in simple_terms:
            match = compound_index.get(normalize(compound))
            if not match:
                writer.writerow(["none", compound, "", "", "not_found_in_compounds"])
                continue
            status = "matched" if match["cas"] != "none" else "matched_no_cas"
            writer.writerow(
                [match["cas"], compound, match["matched_compound"], match["matched_via"], status]
            )

    print(OUTPUT_PATH)


if __name__ == "__main__":
    main()
