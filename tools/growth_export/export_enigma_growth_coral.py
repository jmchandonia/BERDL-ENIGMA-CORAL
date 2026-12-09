#!/usr/bin/env python3

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from growth_media_map_cas import normalize
from strain_matching import load_aliases, resolve_strain_id


ROOT = Path("/mnt/net/ipa.jmcnet/data/h/jmc/data/enigma/growth")
RELOADS_DIR = ROOT / "downloaded_plate_data"
HT_DIR = ROOT / "ht_downloaded_plate_data"
GROWTH_MEDIA_DIR = ROOT / "growth_media"

RELOADS_SHEET = ROOT / "Characterization_Sets_Info_sharedDrive - Reloads_sheet.tsv"
HT_MANIFEST = HT_DIR / "manifest.tsv"
SIMPLE_CHEBI_PATH = GROWTH_MEDIA_DIR / "media_mixes_compounds_simple_chebi_edited.tsv"
COMPLEX_PATH = GROWTH_MEDIA_DIR / "media_mixes_compounds_complex.txt"
OVERVIEW_METADATA_PATH = ROOT / "plate_overview_metadata.tsv"

OUT_DIR = ROOT / "coral_import_ready_reloads_sheet_ht"
JSON_DIR = OUT_DIR / "json"
PROCESS_PATH = OUT_DIR / "process_htp_growth_260409.tsv"
CONDITION_PATH = OUT_DIR / "condition_growth_260409.tsv"
MANIFEST_PATH = OUT_DIR / "plate_export_manifest.tsv"


OTERM_MICROBIAL_GROWTH = {"term_name": "Microbial Growth", "oterm_ref": "DA:0000019", "oterm_name": "Microbial Growth"}
OTERM_OPTICAL_DENSITY = {"term_name": "optical density", "oterm_ref": "ME:0000127", "oterm_name": "optical density"}
UNIT_DIMENSIONLESS = {"term_name": "dimensionless unit", "oterm_ref": "UO:0000186", "oterm_name": "dimensionless unit"}

OTERM_INSTRUMENT = {"term_name": "instrument", "oterm_ref": "ME:0000012", "oterm_name": "instrument"}
OTERM_DATE = {"term_name": "date", "oterm_ref": "ME:0000009", "oterm_name": "date"}
OTERM_ANAEROBIC = {"term_name": "anaerobic", "oterm_ref": "ME:0000015", "oterm_name": "anaerobic"}
OTERM_COMMENT = {"term_name": "comment", "oterm_ref": "ME:0000011", "oterm_name": "comment"}
OTERM_LINK = {"term_name": "link", "oterm_ref": "ME:0000203", "oterm_name": "link"}

OTERM_TIME_SERIES = {"term_name": "time series", "oterm_ref": "ME:0000004", "oterm_name": "time series"}
OTERM_TIME = {"term_name": "time since inoculation", "oterm_ref": "ME:0000081", "oterm_name": "time since inoculation"}
UNIT_HOUR = {"term_name": "hour", "oterm_ref": "UO:0000032", "oterm_name": "hour"}
OTERM_TEMPERATURE = {"term_name": "temperature", "oterm_ref": "ME:0000123", "oterm_name": "temperature"}
UNIT_CELSIUS = {"term_name": "degree Celsius", "oterm_ref": "UO:0000027", "oterm_name": "degree Celsius"}

OTERM_WELL = {"term_name": "microplate well", "oterm_ref": "ME:0000412", "oterm_name": "microplate well"}
OTERM_WELL_NAME = {"term_name": "microplate well name", "oterm_ref": "ME:0000410", "oterm_name": "microplate well name"}
OTERM_STRAIN = {"term_name": "strain ID", "oterm_ref": "ME:0000044", "oterm_name": "strain ID"}
OTERM_MEDIA_NAME = {"term_name": "media name", "oterm_ref": "ME:0000049", "oterm_name": "media name"}
OTERM_MEDIA_ADDITION = {"term_name": "media addition", "oterm_ref": "ME:0000052", "oterm_name": "media addition"}
OTERM_CONDITION_ID = {"term_name": "condition ID", "oterm_ref": "ME:0000200", "oterm_name": "condition ID"}
OTERM_MOLECULE = {"term_name": "molecule from list", "oterm_ref": "ME:0000381", "oterm_name": "molecule from list"}
OTERM_REPLICATE = {"term_name": "replicate series", "oterm_ref": "ME:0000005", "oterm_name": "replicate series"}
OTERM_CONCENTRATION = {"term_name": "concentration", "oterm_ref": "ME:0000129", "oterm_name": "concentration"}
OTERM_PH = {"term_name": "pH", "oterm_ref": "ME:0000121", "oterm_name": "pH"}
UNIT_PH = {"term_name": "pH", "oterm_ref": "UO:0000196", "oterm_name": "pH"}
UNIT_COUNT = {"term_name": "count unit", "oterm_ref": "UO:0000189", "oterm_name": "count unit"}

OTERM_CONTEXT = {"term_name": "context", "oterm_ref": "ME:0000001", "oterm_name": "context"}
OTERM_CATEGORY = {"term_name": "category", "oterm_ref": "ME:0000013", "oterm_name": "category"}

UNIT_MAP = {
    "mm": {"term_name": "millimolar", "oterm_ref": "UO:0000063", "oterm_name": "millimolar"},
    "mmolar": {"term_name": "millimolar", "oterm_ref": "UO:0000063", "oterm_name": "millimolar"},
    "mg/ml": {"term_name": "milligram per milliliter", "oterm_ref": "UO:0000176", "oterm_name": "milligram per milliliter"},
    "ug/ml": {"term_name": "microgram per milliliter", "oterm_ref": "UO:0000274", "oterm_name": "microgram per milliliter"},
    "x": {"term_name": "fold concentration", "oterm_ref": "ME:0000413", "oterm_name": "fold concentration"},
}


def load_simple_mapping(path: Path) -> dict[str, tuple[str, str]]:
    mapping: dict[str, tuple[str, str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            compound = (row.get("compound") or "").strip()
            chebi_id = (row.get("chebi_id") or "").strip()
            chebi_name = (row.get("chebi_name") or "").strip()
            if chebi_id.lower() == "none":
                chebi_id = ""
            if chebi_name.lower() == "none":
                chebi_name = ""
            if compound:
                mapping[normalize(compound)] = (chebi_id, chebi_name)
    return mapping


def is_mapped_molecule(term: str, simple_mapping: dict[str, tuple[str, str]]) -> bool:
    chebi_id = simple_mapping.get(normalize(term), ("", ""))[0]
    return bool(chebi_id)


def load_complex_terms(path: Path) -> set[str]:
    return {normalize(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def parse_date(value: str) -> tuple[str, str]:
    value = (value or "").strip()
    if not value:
        raise ValueError("missing date")
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.strftime("%Y-%m-%d"), dt.strftime("%Y%m%d")
        except ValueError:
            pass
    raise ValueError(f"unrecognized date format: {value}")


def safe_file_stem(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")


def concentration_unit_key(unit: str) -> str | None:
    normalized = normalize(unit)
    if normalized == "um":
        return "mm"
    return normalized if normalized in UNIT_MAP else None


def concentration_float_value(unit: str, concentration: str) -> float:
    normalized = normalize(unit)
    value = float(concentration)
    if normalized == "um":
        return value / 1000.0
    return value


def load_reloads_metadata() -> dict[str, dict[str, str]]:
    rows = {}
    with RELOADS_SHEET.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            plate_id = (row.get("LinktoPlatereaderData") or row.get("PlateReaderNumber") or "").strip()
            if plate_id:
                rows[plate_id] = row
    return rows


def load_ht_metadata() -> dict[str, dict[str, str]]:
    rows = {}
    with HT_MANIFEST.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            plate_id = (row.get("plateId") or "").strip()
            if plate_id:
                rows[plate_id] = row
    return rows


def load_overview_metadata() -> dict[str, dict[str, str]]:
    if not OVERVIEW_METADATA_PATH.exists():
        return {}
    rows = {}
    with OVERVIEW_METADATA_PATH.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            plate_id = (row.get("plate_id") or "").strip()
            if plate_id:
                rows[plate_id] = row
    return rows


def parse_plate(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        rows = list(reader)
    time_columns = [col for col in rows[0].keys() if re.fullmatch(r"s\d+", col)]
    return rows, time_columns


def plate_strain(rows: list[dict[str, str]], aliases: dict[str, str]) -> tuple[str | None, list[str], list[str]]:
    raw_strains = sorted({(row.get("Background") or "").strip() for row in rows if (row.get("Background") or "").strip()})
    canonical = sorted({resolve_strain_id(raw, aliases) for raw in raw_strains if resolve_strain_id(raw, aliases)})
    return canonical[0] if len(canonical) == 1 else None, raw_strains, canonical


def bool_anaerobic(value: str | None) -> int | None:
    if value is None:
        return None
    text = value.strip().lower()
    if not text:
        return None
    if "anaer" in text and "aerobic" not in text:
        return 1
    if "aerobic" in text:
        return 0
    return None


def build_array_context(
    instrument: str,
    iso_date: str,
    anaerobic: int | None,
    comments: list[str],
    link: str | None,
) -> list[dict]:
    out = [
        {"value_type": OTERM_INSTRUMENT, "value": {"scalar_type": "string", "string_value": instrument}},
        {"value_type": OTERM_DATE, "value": {"scalar_type": "string", "string_value": iso_date}},
    ]
    if anaerobic is not None:
        out.append({"value_type": OTERM_ANAEROBIC, "value": {"scalar_type": "boolean", "boolean_value": anaerobic}})
    for comment in comments:
        out.append({"value_type": OTERM_COMMENT, "value": {"scalar_type": "string", "string_value": comment}})
    if link:
        out.append({"value_type": OTERM_LINK, "value": {"scalar_type": "string", "string_value": link}})
    return out


def context_item(kind: dict, oterm_ref: str, string_value: str) -> dict:
    return {
        "value_type": kind,
        "value": {"scalar_type": "oterm_ref", "oterm_ref": oterm_ref, "string_value": string_value},
    }


def category_item(label: str) -> dict:
    return {
        "value_type": OTERM_CATEGORY,
        "value": {"scalar_type": "string", "string_value": label},
    }


def addition_category(slot: int) -> str:
    return f"media addition {slot}"


def replicate_series(rows: list[dict[str, str]]) -> list[int]:
    counts: dict[tuple, int] = defaultdict(int)
    series = []
    for row in rows:
        pH_signature = tuple(
            ((row.get(f"Condition_{i}") or "").strip(), (row.get(f"Concentration_{i}") or "").strip(), (row.get(f"Units_{i}") or "").strip())
            for i in (1, 2, 3)
        )
        key = (
            (row.get("Media") or "").strip(),
            pH_signature,
        )
        counts[key] += 1
        series.append(counts[key])
    return series


def build_well_dim_context(
    rows: list[dict[str, str]],
    canonical_strain: str,
    aliases: dict[str, str],
    simple_mapping: dict[str, tuple[str, str]],
    complex_terms: set[str],
) -> dict:
    typed_values: list[dict] = []

    well_names = [(row.get("Well") or "").strip() for row in rows]
    media_names = [(row.get("Media") or "").strip() for row in rows]

    typed_values.append(
        {"value_type": OTERM_WELL_NAME, "values": {"scalar_type": "string", "string_values": well_names}}
    )
    strain_refs = [
        (
            resolve_strain_id((row.get("Background") or "").strip(), aliases)
            if (row.get("Background") or "").strip() and (row.get("Background") or "").strip() != "None"
            else None
        )
        for row in rows
    ]

    typed_values.append(
        {
            "value_type": OTERM_STRAIN,
            "values": {
                "scalar_type": "object_ref",
                "object_refs": strain_refs,
                "string_values": list(strain_refs),
            },
        }
    )
    typed_values.append(
        {"value_type": OTERM_MEDIA_NAME, "values": {"scalar_type": "string", "string_values": media_names}}
    )
    typed_values.append(
        {
            "value_type": OTERM_CONDITION_ID,
            "value_context": [context_item(OTERM_CONTEXT, "ME:0000048", "media")],
            "values": {"scalar_type": "object_ref", "object_refs": media_names, "string_values": list(media_names)},
        }
    )

    for slot in (1, 2, 3):
        category = addition_category(slot)
        raw_terms = [(row.get(f"Condition_{slot}") or "").strip() for row in rows]
        nonblank_terms = [term for term in raw_terms if term]
        if not nonblank_terms:
            continue

        add_terms: list[str | None] = []
        cond_ids: list[str | None] = []
        molecule_ids: list[str | None] = []
        molecule_names: list[str | None] = []

        for term, row in zip(raw_terms, rows):
            if term == "pH":
                add_terms.append(None)
                cond_ids.append(None)
                molecule_ids.append(None)
                molecule_names.append(None)
                continue

            if not term:
                add_terms.append(None)
                cond_ids.append(None)
                molecule_ids.append(None)
                molecule_names.append(None)
                continue

            add_terms.append(term)
            norm = normalize(term)
            chebi_id = simple_mapping.get(norm, ("", ""))[0]
            if chebi_id:
                cond_ids.append(None)
                molecule_ids.append(chebi_id)
                molecule_names.append(term)
            else:
                cond_ids.append(term)
                molecule_ids.append(None)
                molecule_names.append(None)

        if any(term is not None for term in add_terms):
            typed_values.append(
                {
                    "value_type": OTERM_MEDIA_ADDITION,
                    "value_context": [category_item(category)],
                    "values": {"scalar_type": "string", "string_values": add_terms},
                }
            )
            typed_values.append(
                {
                    "value_type": OTERM_CONDITION_ID,
                    "value_context": [
                        context_item(OTERM_CONTEXT, "ME:0000052", "media addition"),
                        category_item(category),
                    ],
                    "values": {"scalar_type": "object_ref", "object_refs": cond_ids, "string_values": list(cond_ids)},
                }
            )
            typed_values.append(
                {
                    "value_type": OTERM_MOLECULE,
                    "value_context": [
                        context_item(OTERM_CONTEXT, "ME:0000052", "media addition"),
                        category_item(category),
                    ],
                    "values": {"scalar_type": "oterm_ref", "oterm_refs": molecule_ids, "string_values": molecule_names},
                }
            )

        unit_buckets: dict[str, list[float | None]] = defaultdict(list)
        any_concentration = False
        for term, row in zip(raw_terms, rows):
            unit = (row.get(f"Units_{slot}") or "").strip()
            conc = (row.get(f"Concentration_{slot}") or "").strip()
            if term and term != "pH" and concentration_unit_key(unit) and conc:
                any_concentration = True
        if any_concentration:
            for unit_key in sorted(UNIT_MAP):
                floats: list[float | None] = []
                for term, row in zip(raw_terms, rows):
                    unit = (row.get(f"Units_{slot}") or "").strip()
                    conc = (row.get(f"Concentration_{slot}") or "").strip()
                    mapped_unit_key = concentration_unit_key(unit)
                    if term and term != "pH" and mapped_unit_key == unit_key and conc:
                        floats.append(concentration_float_value(unit, conc))
                    else:
                        floats.append(None)
                if any(value is not None for value in floats):
                    typed_values.append(
                        {
                            "value_type": OTERM_CONCENTRATION,
                            "value_units": UNIT_MAP[unit_key],
                            "value_context": [
                                context_item(OTERM_CONTEXT, "ME:0000052", "media addition"),
                                category_item(category),
                            ],
                            "values": {"scalar_type": "float", "float_values": floats},
                        }
                    )

    ph_values: list[float | None] = []
    any_ph = False
    for row in rows:
        ph_value: float | None = None
        for slot in (1, 2, 3):
            term = (row.get(f"Condition_{slot}") or "").strip()
            conc = (row.get(f"Concentration_{slot}") or "").strip()
            if term == "pH":
                if conc:
                    ph_value = float(conc)
                    any_ph = True
                break
        ph_values.append(ph_value)

    if any_ph:
        typed_values.append(
            {
                "value_type": OTERM_PH,
                "value_units": UNIT_PH,
                "values": {"scalar_type": "float", "float_values": ph_values},
            }
        )

    typed_values.append(
        {
            "value_type": OTERM_REPLICATE,
            "value_units": UNIT_COUNT,
            "values": {"scalar_type": "int", "int_values": replicate_series(rows)},
        }
    )

    return {"data_type": OTERM_WELL, "size": len(rows), "typed_values": typed_values}


def build_time_dim_context(time_columns: list[str], constant_temperature: str | None) -> dict:
    times = [int(col[1:]) / 3600.0 for col in time_columns]
    typed_values = [
        {
            "value_type": OTERM_TIME,
            "value_units": UNIT_HOUR,
            "values": {"scalar_type": "float", "float_values": times},
        }
    ]
    if constant_temperature and constant_temperature.strip():
        temp = float(constant_temperature)
        typed_values.append(
            {
                "value_type": OTERM_TEMPERATURE,
                "value_units": UNIT_CELSIUS,
                "values": {"scalar_type": "float", "float_values": [temp for _ in time_columns]},
            }
        )
    return {"data_type": OTERM_TIME_SERIES, "size": len(time_columns), "typed_values": typed_values}


def flatten_od_values(rows: list[dict[str, str]], time_columns: list[str]) -> list[float]:
    values: list[float] = []
    for col in time_columns:
        for row in rows:
            cell = (row.get(col) or "").strip()
            values.append(float(cell) if cell else None)
    return values


def unique_conditions(rows: list[dict[str, str]]) -> list[str]:
    conditions = set()
    for row in rows:
        media = (row.get("Media") or "").strip()
        if media:
            conditions.add(media)
    return sorted(conditions, key=lambda x: normalize(x))


def unique_media_names(rows: list[dict[str, str]]) -> list[str]:
    media_names = {
        (row.get("Media") or "").strip()
        for row in rows
        if (row.get("Media") or "").strip()
    }
    return sorted(media_names, key=lambda x: normalize(x))


def unique_unmapped_additions(rows: list[dict[str, str]], simple_mapping: dict[str, tuple[str, str]]) -> list[str]:
    additions = set()
    for row in rows:
        for i in (1, 2, 3):
            cond = (row.get(f"Condition_{i}") or "").strip()
            if cond and cond != "pH" and not is_mapped_molecule(cond, simple_mapping):
                additions.add(cond)
    return sorted(additions, key=lambda x: normalize(x))


def build_json(
    rows: list[dict[str, str]],
    time_columns: list[str],
    name: str,
    description: str,
    instrument: str,
    iso_date: str,
    anaerobic: int | None,
    canonical_strain: str,
    aliases: dict[str, str],
    simple_mapping: dict[str, tuple[str, str]],
    complex_terms: set[str],
    temperature: str | None,
    array_comments: list[str],
    array_link: str | None,
) -> dict:
    return {
        "name": name,
        "description": description,
        "data_type": OTERM_MICROBIAL_GROWTH,
        "array_context": build_array_context(instrument, iso_date, anaerobic, array_comments, array_link),
        "n_dimensions": 2,
        "dim_context": [
            build_time_dim_context(time_columns, temperature),
            build_well_dim_context(rows, canonical_strain, aliases, simple_mapping, complex_terms),
        ],
        "typed_values": {
            "value_type": OTERM_OPTICAL_DENSITY,
            "value_units": UNIT_DIMENSIONLESS,
            "values": {"scalar_type": "float", "float_values": flatten_od_values(rows, time_columns)},
        },
    }


def export_plate(
    source: str,
    plate_path: Path,
    metadata: dict[str, str],
    canonical_strain: str,
    aliases: dict[str, str],
    rows: list[dict[str, str]],
    time_columns: list[str],
    simple_mapping: dict[str, tuple[str, str]],
    complex_terms: set[str],
    overview_metadata: dict[str, str] | None,
) -> dict:
    if source == "reloads":
        date_value = metadata.get("Date plate set up") or metadata.get("Date grown in liquid") or ""
        iso_date, compact_date = parse_date(date_value)
        plate_id = plate_path.stem.split("_", 1)[1]
        instrument = " ".join(part for part in [(metadata.get("Plate Reader") or "").strip(), (metadata.get("Machine") or "").strip()] if part) or "Reloads"
        anaerobic = bool_anaerobic(metadata.get("Aerobic"))
        temperature = (metadata.get("Temperature") or "").strip()
        source_tag = "RELOADS"
        extra_desc = metadata.get("Plate ID") or plate_id
    else:
        iso_date, compact_date = parse_date(metadata.get("Plate_startdate") or "")
        plate_id = (metadata.get("plateId") or "").strip()
        instrument = "CultureBotHT"
        anaerobic = 0
        temperature = None
        source_tag = "HT"
        extra_desc = metadata.get("Layout_name") or plate_id

    raw_strain_mutant_ids = sorted(
        {
            (row.get("strainMutantId") or "").strip()
            for row in rows
            if (row.get("strainMutantId") or "").strip() and (row.get("strainMutantId") or "").strip() != "-1"
        }
    )
    array_comments: list[str] = []
    if raw_strain_mutant_ids:
        array_comments.append(f"Deutschbauer Lab strainMutantID is {', '.join(raw_strain_mutant_ids)}")
    array_comments.append(f"Deutschbauer Lab plate ID is {plate_id}")
    overview_comment = ((overview_metadata or {}).get("overview_comment") or "").strip()
    if overview_comment:
        array_comments.append(overview_comment)
    array_link = ((overview_metadata or {}).get("overview_link") or "").strip() or None

    base = f"{compact_date}_{canonical_strain}_{source_tag}_{plate_id}"
    ndarray_name = f"{base}_v2.ndarray"
    description = f"ENIGMA high throughput growth data set {base} ({extra_desc}) V2"
    json_obj = build_json(
        rows=rows,
        time_columns=time_columns,
        name=ndarray_name,
        description=description,
        instrument=instrument,
        iso_date=iso_date,
        anaerobic=anaerobic,
        canonical_strain=canonical_strain,
        aliases=aliases,
        simple_mapping=simple_mapping,
        complex_terms=complex_terms,
        temperature=temperature,
        array_comments=array_comments,
        array_link=array_link,
    )
    json_filename = f"generic_growth_{safe_file_stem(base)}.json"
    (JSON_DIR / json_filename).write_text(json.dumps(json_obj, indent=2), encoding="utf-8")

    conditions = unique_conditions(rows)
    media_names = unique_media_names(rows)
    unmapped_additions = unique_unmapped_additions(rows, simple_mapping)
    return {
        "source": source,
        "plate_id": plate_id,
        "json_file": json_filename,
        "ndarray_name": ndarray_name,
        "description": description,
        "strain": canonical_strain,
        "date": iso_date,
        "conditions": conditions,
        "media_names": media_names,
        "unmapped_additions": unmapped_additions,
        "input_objects": ", ".join([f"Strain: {canonical_strain}"] + [f"Condition: {media_name}" for media_name in media_names]),
        "instrument": instrument,
    }


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    JSON_DIR.mkdir(exist_ok=True)

    aliases = load_aliases()
    simple_mapping = load_simple_mapping(SIMPLE_CHEBI_PATH)
    complex_terms = load_complex_terms(COMPLEX_PATH)
    reloads_meta = load_reloads_metadata()
    ht_meta = load_ht_metadata()
    overview_metadata = load_overview_metadata()

    exported: list[dict[str, str]] = []
    skipped = []
    all_condition_names: set[str] = set()

    for source, src_dir, meta_index in [
        ("reloads", RELOADS_DIR, reloads_meta),
        ("ht", HT_DIR, ht_meta),
    ]:
        for plate_path in sorted(src_dir.glob("plate_*.tsv")):
            rows, time_columns = parse_plate(plate_path)
            canonical_strain, raw_strains, canonical_candidates = plate_strain(rows, aliases)
            if not canonical_strain:
                skipped.append(
                    {
                        "source": source,
                        "plate_path": plate_path.name,
                        "reason": "no_unique_enigma_strain",
                        "raw_strains": "; ".join(raw_strains),
                        "canonical_candidates": "; ".join(canonical_candidates),
                    }
                )
                continue

            plate_id = plate_path.stem.split("_", 1)[1]
            metadata = meta_index.get(plate_id)
            if not metadata:
                skipped.append(
                    {
                        "source": source,
                        "plate_path": plate_path.name,
                        "reason": "missing_metadata",
                        "raw_strains": "; ".join(raw_strains),
                        "canonical_candidates": "; ".join(canonical_candidates),
                    }
                )
                continue

            record = export_plate(
                source=source,
                plate_path=plate_path,
                metadata=metadata,
                canonical_strain=canonical_strain,
                aliases=aliases,
                rows=rows,
                time_columns=time_columns,
                simple_mapping=simple_mapping,
                complex_terms=complex_terms,
                overview_metadata=overview_metadata.get(plate_id),
            )
            exported.append(record)
            all_condition_names.update(record["media_names"])
            all_condition_names.update(record["unmapped_additions"])

    with PROCESS_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"])
        for record in sorted(exported, key=lambda r: (r["date"], r["source"], r["plate_id"])):
            person = "Jen Kuehl <ENIGMA:0000112>" if record["source"] == "reloads" else "Deutschbauer Lab <ENIGMA:0000058>"
            writer.writerow(
                [
                    "Assay Growth <PROCESS:0000006>",
                    person,
                    "Environmental Atlas <ENIGMA:0000167>",
                    "null",
                    record["date"],
                    record["date"],
                    record["input_objects"],
                    f"Generic: {record['ndarray_name']}",
                ]
            )

    with CONDITION_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["name"])
        for condition_name in sorted(all_condition_names, key=lambda x: normalize(x)):
            writer.writerow([condition_name])

    with MANIFEST_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(
            [
                "source",
                "plate_id",
                "strain",
                "date",
                "json_file",
                "ndarray_name",
                "instrument",
                "conditions",
            ]
        )
        for record in sorted(exported, key=lambda r: (r["source"], r["plate_id"])):
            writer.writerow(
                [
                    record["source"],
                    record["plate_id"],
                    record["strain"],
                    record["date"],
                    record["json_file"],
                    record["ndarray_name"],
                    record["instrument"],
                    "; ".join(record["conditions"]),
                ]
            )

    summary = Counter(record["source"] for record in exported)
    print("exported_total", len(exported))
    for source, count in sorted(summary.items()):
        print(f"exported_{source}", count)
    print("unique_condition_names", len(all_condition_names))
    print("skipped", len(skipped))
    if skipped:
        for item in skipped[:20]:
            print("SKIPPED", item)
    print(JSON_DIR)
    print(PROCESS_PATH)
    print(CONDITION_PATH)
    print(MANIFEST_PATH)


if __name__ == "__main__":
    main()
