#!/usr/bin/env python3

import csv
from pathlib import Path
import re


CHAR_PATH = Path(
    "/mnt/net/ipa.jmcnet/data/h/jmc/data/enigma/growth/Characterization_Sets_Info_sharedDrive - Timepoints_sheet.tsv"
)
ISOLATES_PATH = Path("/h/jmc/data/enigma/isolate/260225_ENIGMA_Isolates.tsv")


def normalize_strain_id(value: str) -> str:
    strain_id = value.strip()
    if not strain_id:
        return strain_id

    strain_id = strain_id.replace(" sp. ", " ")
    strain_id = re.sub(r"^[A-Za-z][A-Za-z0-9.-]*_", "", strain_id)
    strain_id = re.sub(r"^[A-Za-z][A-Za-z0-9.-]*\s+", "", strain_id)
    return strain_id.strip()


def load_aliases(path: Path = ISOLATES_PATH) -> dict[str, str]:
    aliases: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            current_id = (row.get("Isolate ID") or "").strip()
            if not current_id:
                continue

            aliases[current_id] = current_id
            aliases[normalize_strain_id(current_id)] = current_id
            fht_match = re.search(r"(FHT[0-9A-Z]+)$", current_id)
            if fht_match:
                aliases[fht_match.group(1)] = current_id

            obsolete = (row.get("Obsolete IDs") or "").strip()
            if not obsolete:
                continue

            for old_id in obsolete.split(","):
                old_id = old_id.strip()
                if not old_id:
                    continue
                aliases[old_id] = current_id
                aliases[normalize_strain_id(old_id)] = current_id
                fht_match = re.search(r"(FHT[0-9A-Z]+)$", old_id)
                if fht_match:
                    aliases[fht_match.group(1)] = current_id
    return aliases


def resolve_strain_id(raw_id: str, aliases: dict[str, str]) -> str | None:
    normalized_id = normalize_strain_id(raw_id)
    canonical_id = aliases.get(raw_id) or aliases.get(normalized_id)
    if canonical_id:
        return canonical_id

    for alias in sorted(aliases, key=len, reverse=True):
        if raw_id.endswith(alias) or normalized_id.endswith(alias):
            return aliases[alias]
    return None


def load_rows(path: Path = CHAR_PATH) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))
