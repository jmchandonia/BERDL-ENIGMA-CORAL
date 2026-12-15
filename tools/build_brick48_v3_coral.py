#!/usr/bin/env python3
"""Build a deduplicated, source-reconciled Brick48 v3 CORAL package."""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import math
import re
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from dateutil import parser as date_parser
from openpyxl import load_workbook

from build_brick48_v2_coral import run_java, sha256, write_tsv


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_RUN = ROOT / "sync-coral-to-berdl/exports/sync-20260813-165014"
DEFAULT_TEMPLATE = (
    ROOT / "coral_import/brick48_v2_20260819/json/"
    "hazen_oak_ridge_well_construction_data_v2.json"
)
DEFAULT_REGION_AUDIT = (
    ROOT / "coral_import/location_region_updates_20260820/"
    "location_region_updates_20260820.tsv"
)
DEFAULT_ALL_WELLS = ROOT / "All_Wells_ConstructionData_GoogleEarthTags.xlsx"
DEFAULT_FVN = ROOT / "Oak Ridge well construction data FvN.xlsx"
DEFAULT_OUTPUT = ROOT / "coral_import/brick48_v3_20260820"

SOURCE_BRICK = "Brick0000048"
OLD_NAME = "hazen_oak_ridge_well_construction_data_v2.ndarray"
NEW_NAME = "hazen_oak_ridge_well_construction_data_v3.ndarray"
NEW_DESCRIPTION = (
    "Oak Ridge Well Construction Data (v3; deduplicated and reconciled with "
    "canonical CORAL locations and regions)"
)
PROCESS = "Update Data <PROCESS:0000053>"
PERSON = "John-Marc Chandonia <ENIGMA:0000057>"
CAMPAIGN = "Field Sampling <ENIGMA:0000095>"
PROCESS_DATE = "2026-08-20"
PROJECTED_COORDINATE_SYSTEM = {
    "term_name": "Projected Coordinate System",
    "oterm_ref": "ME:0000338",
    "oterm_name": "projected coordinate system",
}
PUBLICATION = {
    "term_name": "Publication",
    "oterm_ref": "ME:0000432",
    "oterm_name": "publication",
}
LOCAL_GRID_NAME = "Oak Ridge Y-12 Plant (Y-12) Grid"
LOCAL_GRID_REFERENCE = "ORNL/TM-11779; DOI:10.2172/814090"


@dataclass(frozen=True)
class FieldSpec:
    number: int
    label: str
    kind: str
    all_wells_index: int | None = None
    fvn_index: int | None = None


@dataclass(frozen=True)
class NumericRule:
    minimum: float
    maximum: float
    minimum_inclusive: bool = True
    maximum_inclusive: bool = True


FIELDS = [
    FieldSpec(1, "availability", "availability", 46, 1),
    FieldSpec(2, "region", "region"),
    FieldSpec(3, "easting", "float", None, 3),
    FieldSpec(4, "northing", "float", None, 4),
    FieldSpec(5, "latitude", "latitude"),
    FieldSpec(6, "longitude", "longitude"),
    FieldSpec(7, "well type", "string", 13, 7),
    FieldSpec(8, "casing stickup", "float", 14, 8),
    FieldSpec(9, "casing-top elevation", "float", 15, 9),
    FieldSpec(10, "ground elevation", "float", 16, 10),
    FieldSpec(11, "installation method", "string", 17, 11),
    FieldSpec(12, "boring depth", "float", 18, 12),
    FieldSpec(13, "boring refusal", "boolean", 19, 13),
    FieldSpec(14, "boring diameter", "float", 20, 14),
    FieldSpec(15, "well casing type", "string", 27, 15),
    FieldSpec(16, "well casing outer diameter", "float", 28, 16),
    FieldSpec(17, "well casing inner diameter", "float", 29, 17),
    FieldSpec(18, "well casing depth", "float", 30, 18),
    FieldSpec(19, "drive casing type", "string", 31, 19),
    FieldSpec(20, "drive casing inner diameter", "float", 32, 20),
    FieldSpec(21, "drive casing outer diameter", "float", 33, 21),
    FieldSpec(22, "drive casing start depth", "float", 34, 22),
    FieldSpec(23, "drive casing end depth", "float", 35, 23),
    FieldSpec(24, "packing type", "string", 36, 24),
    FieldSpec(25, "packing start depth", "float", 37, 25),
    FieldSpec(26, "packing end depth", "float", 38, 26),
    FieldSpec(27, "screen type", "string", 21, 27),
    FieldSpec(28, "screened interval", "float", 22, 28),
    FieldSpec(29, "screen start depth", "float", 23, 29),
    FieldSpec(30, "screen end depth", "float", 24, 30),
    FieldSpec(31, "screen-top elevation", "float", 25, 31),
    FieldSpec(32, "screen-bottom elevation", "float", 26, 32),
    FieldSpec(33, "upper seal type", "string", 52, 33),
    FieldSpec(34, "upper seal start depth", "float", 53, 34),
    FieldSpec(35, "upper seal end depth", "float", 54, 35),
    FieldSpec(36, "lower seal type", "string", 55, 36),
    FieldSpec(37, "lower seal start depth", "float", 56, 37),
    FieldSpec(38, "lower seal end depth", "float", 57, 38),
    FieldSpec(39, "comments", "comments"),
    FieldSpec(40, "completion date", "date"),
]

DERIVATIONS = [
    (
        8,
        (9, 10),
        lambda casing, ground: casing - ground,
        "casing-top elevation - ground elevation",
    ),
    (
        9,
        (10, 8),
        lambda ground, stickup: ground + stickup,
        "ground elevation + casing stickup",
    ),
    (
        10,
        (9, 8),
        lambda casing, stickup: casing - stickup,
        "casing-top elevation - casing stickup",
    ),
    (
        28,
        (30, 29),
        lambda end, start: end - start,
        "screen end depth - screen start depth",
    ),
    (
        29,
        (30, 28),
        lambda end, interval: end - interval,
        "screen end depth - screened interval",
    ),
    (
        30,
        (29, 28),
        lambda start, interval: start + interval,
        "screen start depth + screened interval",
    ),
    (
        31,
        (10, 29),
        lambda ground, start: ground - start,
        "ground elevation - screen start depth",
    ),
    (
        32,
        (10, 30),
        lambda ground, end: ground - end,
        "ground elevation - screen end depth",
    ),
]

REGION_PREFIX = "Tennessee (TN), Oak Ridge Reservation (ORR)"
RELATIONSHIP_TOLERANCE = 0.11

# These are deliberately broad physical/site bounds. Values outside them are
# not plausible well-construction measurements for this Oak Ridge collection
# and are converted to null rather than published as numeric measurements.
NUMERIC_RULES = {
    3: NumericRule(0, 100_000, minimum_inclusive=False),  # Y-12 Plant Grid, feet
    4: NumericRule(0, 100_000, minimum_inclusive=False),  # Y-12 Plant Grid, feet
    5: NumericRule(35.8, 36.1),  # Oak Ridge latitude
    6: NumericRule(-84.5, -84.0),  # Oak Ridge longitude
    8: NumericRule(-5, 10),  # casing stickup, feet
    9: NumericRule(500, 1_500),  # elevation, feet AMSL
    10: NumericRule(500, 1_500),
    12: NumericRule(0, 1_000, minimum_inclusive=False),
    14: NumericRule(0, 60, minimum_inclusive=False),
    16: NumericRule(0, 60, minimum_inclusive=False),
    17: NumericRule(0, 60, minimum_inclusive=False),
    18: NumericRule(0, 1_000, minimum_inclusive=False),
    20: NumericRule(0, 60, minimum_inclusive=False),
    21: NumericRule(0, 60, minimum_inclusive=False),
    22: NumericRule(0, 1_000),
    23: NumericRule(0, 1_000, minimum_inclusive=False),
    25: NumericRule(0, 1_000),
    26: NumericRule(0, 1_000, minimum_inclusive=False),
    28: NumericRule(0, 1_000, minimum_inclusive=False),
    29: NumericRule(0, 1_000),
    30: NumericRule(0, 1_000, minimum_inclusive=False),
    31: NumericRule(0, 1_500),
    32: NumericRule(0, 1_500),
    34: NumericRule(0, 1_000),
    35: NumericRule(0, 1_000, minimum_inclusive=False),
    37: NumericRule(0, 1_000),
    38: NumericRule(0, 1_000, minimum_inclusive=False),
}

STRING_CANONICAL = {
    11: {
        "air rotary": "Air Rotary",
        "auger": "Auger",
        "auger/core": "Auger/Core",
        "auger/open hole": "Auger/Open Hole",
        "backfilled": "Backfilled",
        "core": "Core",
        "direct push/geoprobe": "Direct Push/Geoprobe",
        "drive point": "Drive Point",
        "drive point & core": "Drive Point & Core",
        "geopr": "Geoprobe",
        "geoprobe": "Geoprobe",
        'geoprobe 1.5"drill rods': 'Geoprobe 1.5" Drill Rods',
        'geoprobe 1.5" drill rods': 'Geoprobe 1.5" Drill Rods',
        "geoprobe dual tube": "Geoprobe Dual Tube",
        "geoprobe dual_tube": "Geoprobe Dual Tube",
        "geoprobe dual_tube0": "Geoprobe Dual Tube",
        "hollow stem auger": "Hollow Stem Auger",
        "hollowstem auger": "Hollow Stem Auger",
        "manual": "Manual",
        "push-probe": "Push-Probe",
        "rotasonic": "Rotasonic",
        "rotasonic/auger": "Rotasonic/Auger",
        "solinist mls": "Solinst MLS",
        "trench": "Trench",
    },
    15: {
        '4" schedule 40 pvc': "PVC40",
    },
    19: {
        '1.5" o.d. drive point, 1.25" probe rod': '1.5" O.D. Drive Point, 1.25" Probe Rod',
        '2.5" o.d. preprobe point; 1.5" drive rod': '2.5" O.D. Preprobe Point; 1.5" Drive Rod',
        '2.5" o.d. prprobe point 1.5" drive rod': '2.5" O.D. Preprobe Point; 1.5" Drive Rod',
        "none": "None",
    },
    24: {
        "none": "None",
        "sand": "Sand",
        "sand #2": "Sand-2",
        "sand-1": "Sand-1",
        "sand-2": "Sand-2",
    },
    27: {
        'holes drilled in 1/4" tubing': 'Holes Drilled in 1/4" Tubing',
        'holes drilled in 1/4" tubing at .5" intervals': 'Holes Drilled in 1/4" Tubing at 0.5" Intervals',
        "pvc/sl/ .01": "PVC/SL/.01",
        "pvc/slt/.01": "PVC/SL/.01",
        "pvc/slt/.02": "PVC/SL/.02",
        'slits cut in tubing at .25" intervals': 'Slits Cut in Tubing at 0.25" Intervals',
        'slotted, .01"': 'Slotted, 0.01"',
        'slotted, .02"': 'Slotted, 0.02"',
        "sls/sl/ .01": "SLS/SL/.01",
        "sls/sw/ .01": "SLS/SW/.01",
    },
    33: {
        "bent- around top of hole": "BENT - Around Top of Hole",
        "none": "None",
    },
    36: {
        "none": "None",
    },
}

STRING_NULL_TOKENS = {
    19: {"unkn", "unknown"},
    33: {"n/a", "na", "unknown", "unkn"},
    36: {"hollowstem auger", "hollow stem auger", "n/a", "na", "unknown", "unkn"},
    39: {"."},
}

COMMENT_REPLACEMENTS = (
    (r"\bData base\b", "Database"),
    (r"\bbaserevised\b", "base revised"),
    (r"\bData base\b", "Database"),
    (r"\bBorehore\b", "Borehole"),
    (r"\bAer steel\b", "After steel"),
    (r"\bpeiodic\b", "periodic"),
    (r"\bpeiodicreview\b", "periodic review"),
    (r"\bperiodice\b", "periodic"),
    (r"\bperiodicreview\b", "periodic review"),
    (r"\breflectchanges\b", "reflect changes"),
    (r"\bduringperiodic\b", "during periodic"),
    (r"\bduringperiodicreview\b", "during periodic review"),
    (r"\bvalueestimated\b", "value estimated"),
    (r"\belevationchanged\b", "elevation changed"),
    (r"\blowclearance\b", "low clearance"),
    (r"\bsameelevation\b", "same elevation"),
    (r"\bscreenstyle\b", "screen style"),
    (r"\bproperconfiguration\b", "proper configuration"),
    (r"\bWWconfiguration\b", "WW configuration"),
    (r"\btoreflect\b", "to reflect"),
    (r"\bforthis\b", "for this"),
    (r"\bwellstalled\b", "well installed"),
    (r"\bcapstalled\b", "cap installed"),
    (r"\bOpenterval\b", "Open interval"),
    (r"\bopenterval\b", "open interval"),
    (r"\belevatiom\b", "elevation"),
    (r"\bdividual\b", "individual"),
    (r"\bindivd\b", "individual"),
    (r"\bfordividual\b", "for individual"),
    (r"\bnodivd\b", "no individual"),
    (r"\bAre\b(?= Database)", "Area"),
    (r"\bHolecaved\b", "Hole caved"),
    (r"\bdiscoveredduring\b", "discovered during"),
    (r"\bTOWWelevation\b", "TOWW elevation"),
    (r"\bTOWWvalue\b", "TOWW value"),
    (r"\bcapconfiguration\b", "cap configuration"),
    (r"\bchanged(?=\d{2}/)", "changed "),
    (r"\bon(?=\d{2}/)", "on "),
    (r"\breflectproper\b", "reflect proper"),
    (r"\batthis\b", "at this"),
    (r"\bthesame\b", "the same"),
    (r"\batthe\b", "at the"),
    (r"\bDedicatedportable\b", "Dedicated portable"),
    (r"\binstalledin\b", "installed in"),
    (r"\bhowstalled\b", "how installed"),
    (r"\brevisedon\b", "revised on"),
    (r"\bandlow\b", "and low"),
    (r"\bpumpand\b", "pump and"),
    (r"\baLCC\b", "a LCC"),
    (r"\bBridge formed steel\b", "Bridge formed in steel"),
    (
        r"\bSolinst well installed (?:a )?borehole drilled\b",
        "Solinst well installed in a borehole drilled",
    ),
    (
        r"\bFunctional Area: Gum Branch Area Database revised\b",
        "Functional Area: Gum Branch Area. Database revised",
    ),
)

LEGACY_EXCLUSION_REASONS = {
    ("FW-300", 13): (
        "Current source value is '?' (unknown); do not retain v2's unsupported false value"
    ),
    ("SG004-1", 22): "v2 value came from a visibly shifted malformed drive-casing row",
    ("SG004-1", 23): "v2 value came from a visibly shifted malformed drive-casing row",
    ("SG004-2", 22): "v2 value came from a visibly shifted malformed drive-casing row",
    ("SG004-2", 23): "v2 value came from a visibly shifted malformed drive-casing row",
    ("FW-120-50", 37): (
        "v2 zero was absent from the detailed duplicate and both current workbooks"
    ),
    ("FW-120-50", 38): (
        "v2 zero was absent from the detailed duplicate and both current workbooks"
    ),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", type=Path, default=DEFAULT_SOURCE_RUN)
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--region-audit", type=Path, default=DEFAULT_REGION_AUDIT)
    parser.add_argument("--all-wells", type=Path, default=DEFAULT_ALL_WELLS)
    parser.add_argument("--fvn", type=Path, default=DEFAULT_FVN)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def normalize_name(value: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def clean_text(value: object) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value).replace("\xa0", " ")).strip()
    return text or None


def normalize_region(value: object) -> str | None:
    text = clean_text(value)
    if text is None or text == REGION_PREFIX:
        return None
    prefix = REGION_PREFIX + ", "
    if not text.startswith(prefix):
        raise ValueError(f"Region does not use the expected hierarchy: {text!r}")
    detail = text[len(prefix) :].strip()
    return detail or None


def normalize_comment(value: object) -> str | None:
    text = clean_text(value)
    if text is None or text.casefold() in STRING_NULL_TOKENS[39]:
        return None
    for pattern, replacement in COMMENT_REPLACEMENTS:
        text = re.sub(pattern, replacement, text)
    text = re.sub(r"(?<=[a-z])\.(?=[A-Z])", ". ", text)
    text = re.sub(r"\b(on|revised on)(?=\d)", r"\1 ", text)
    text = re.sub(r"(?<=\d)(?=in\b)", " ", text)
    text = re.sub(r"\b(AT600|LT400) Data\b", r"\1 data", text)
    text = re.sub(r"\b(coord|coords)\b", "coordinates", text, flags=re.IGNORECASE)
    text = re.sub(r"\belev\b", "elevation", text, flags=re.IGNORECASE)
    text = re.sub(r"\bGS\b", "GS", text, flags=re.IGNORECASE)
    text = re.sub(r"\bSG\b", "SG", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(FW|FB)(?=\d)",
        lambda match: match.group(1).upper(),
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"(?<=\d)m\b", " m", text)
    text = re.sub(
        r"^(flush|ground|located|need|needs|no|temporary|was)\b",
        lambda match: match.group(1).capitalize(),
        text,
    )
    text = re.sub(r"^PORT BLOCKED\b", "Port blocked", text)
    text = re.sub(r"\boc(?=\s+\d)", "TOC", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=\d)to\b", " to", text)
    text = re.sub(r"\s*\|\s*", " | ", text)
    text = re.sub(r"\s*;\s*", "; ", text)
    text = re.sub(r",(?=\S)", ", ", text)
    text = re.sub(r"\bTOC\b", "TOC", text, flags=re.IGNORECASE)
    text = re.sub(r"\bTOWW\b", "TOWW", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    parts: list[str] = []
    seen: set[str] = set()
    for part in text.split(" | "):
        key = re.sub(r"[^a-z0-9]+", " ", part.casefold()).strip()
        if key in seen:
            continue
        seen.add(key)
        parts.append(part)
    return " | ".join(parts) or None


def normalize_string(field_number: int, value: object) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    key = text.casefold()
    if key in STRING_NULL_TOKENS.get(field_number, set()):
        return None
    if field_number == 39:
        return normalize_comment(text)
    return STRING_CANONICAL.get(field_number, {}).get(key, text)


def clean_float(value: object) -> float | None:
    text = clean_text(value)
    if text is None or text.upper() in {
        "N/A",
        "NA",
        "UNK",
        "UNKNOWN",
        "NONE",
        "?",
        "-",
    }:
        return None
    try:
        result = float(text.replace(",", ""))
    except ValueError:
        return None
    return result if math.isfinite(result) else None


def clean_boolean(value: object, availability: bool = False) -> int | None:
    text = (clean_text(value) or "").casefold()
    true_values = {"a", "active", "y", "yes", "true", "1"}
    false_values = {"i", "inactive", "n", "no", "false", "0"}
    if text in true_values:
        return 1
    if text in false_values:
        return 0
    if availability and text == "available":
        return 1
    return None


def clean_date(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = clean_text(value)
    if not text or text.casefold() in {"completed -", "completed"}:
        return None
    text = re.sub(r"^Completed\s*-\s*", "", text, flags=re.IGNORECASE)
    try:
        return date_parser.parse(text, fuzzy=True).date().isoformat()
    except (ValueError, OverflowError):
        return None


def numeric_in_range(value: float, rule: NumericRule) -> bool:
    lower = value >= rule.minimum if rule.minimum_inclusive else value > rule.minimum
    upper = value <= rule.maximum if rule.maximum_inclusive else value < rule.maximum
    return lower and upper


def project_coordinates(
    coordinates: list[tuple[float, float]], target_crs: str
) -> list[tuple[float, float]]:
    """Project WGS84 latitude/longitude pairs with the system PROJ database."""
    input_text = "".join(
        f"{latitude:.12f} {longitude:.12f}\n" for latitude, longitude in coordinates
    )
    completed = subprocess.run(
        ["cs2cs", "EPSG:4326", target_crs, "-f", "%.10f"],
        input=input_text,
        text=True,
        capture_output=True,
        check=True,
    )
    projected: list[tuple[float, float]] = []
    for line in completed.stdout.splitlines():
        parts = line.split()
        if len(parts) < 2:
            raise ValueError(f"Unexpected cs2cs output: {line!r}")
        projected.append((float(parts[0]), float(parts[1])))
    if len(projected) != len(coordinates):
        raise ValueError("cs2cs did not return one projected pair per location")
    return projected


def similarity_transform_report(
    source_rows: list[tuple[str, float, float, float, float]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Check the source Oak Ridge grid against NAD83 Tennessee State Plane."""
    projected = project_coordinates(
        [(latitude, longitude) for _, _, _, latitude, longitude in source_rows],
        "EPSG:2274",
    )
    source_mean_e = sum(row[1] for row in source_rows) / len(source_rows)
    source_mean_n = sum(row[2] for row in source_rows) / len(source_rows)
    target_mean_e = sum(pair[0] for pair in projected) / len(projected)
    target_mean_n = sum(pair[1] for pair in projected) / len(projected)
    denominator = 0.0
    numerator_a = 0.0
    numerator_b = 0.0
    for (_, easting, northing, _, _), (target_e, target_n) in zip(
        source_rows, projected, strict=True
    ):
        de = easting - source_mean_e
        dn = northing - source_mean_n
        dx = target_e - target_mean_e
        dy = target_n - target_mean_n
        denominator += de * de + dn * dn
        numerator_a += de * dx + dn * dy
        numerator_b += de * dy - dn * dx
    if denominator == 0:
        raise ValueError(
            "Cannot fit state-plane transform to constant source coordinates"
        )
    coefficient_a = numerator_a / denominator
    coefficient_b = numerator_b / denominator
    translation_e = (
        target_mean_e - coefficient_a * source_mean_e + coefficient_b * source_mean_n
    )
    translation_n = (
        target_mean_n - coefficient_b * source_mean_e - coefficient_a * source_mean_n
    )
    rows: list[dict[str, Any]] = []
    residuals: list[float] = []
    for (name, easting, northing, latitude, longitude), (target_e, target_n) in zip(
        source_rows, projected, strict=True
    ):
        predicted_e = coefficient_a * easting - coefficient_b * northing + translation_e
        predicted_n = coefficient_b * easting + coefficient_a * northing + translation_n
        residual = math.hypot(predicted_e - target_e, predicted_n - target_n)
        residuals.append(residual)
        rows.append(
            {
                "location": name,
                "source_local_easting": easting,
                "source_local_northing": northing,
                "canonical_latitude": latitude,
                "canonical_longitude": longitude,
                "epsg2274_easting_ft": target_e,
                "epsg2274_northing_ft": target_n,
                "fitted_easting_ft": predicted_e,
                "fitted_northing_ft": predicted_n,
                "residual_ft": residual,
            }
        )
    sorted_residuals = sorted(residuals)
    median = sorted_residuals[len(sorted_residuals) // 2]
    maximum = max(residuals)
    if median > 0.05 or maximum > 1.0:
        raise ValueError(
            "Source Oak Ridge coordinates do not correspond to canonical "
            f"locations: median residual={median:.3f} ft, max={maximum:.3f} ft"
        )
    summary = {
        "source_coordinate_pairs": len(source_rows),
        "target_crs": "NAD83 / Tennessee (ftUS), EPSG:2274",
        "source_grid": f"{LOCAL_GRID_NAME} (feet)",
        "scale": math.hypot(coefficient_a, coefficient_b),
        "rotation_degrees": math.degrees(math.atan2(coefficient_b, coefficient_a)),
        "translation_easting_ft": translation_e,
        "translation_northing_ft": translation_n,
        "median_residual_ft": median,
        "maximum_residual_ft": maximum,
    }
    return summary, rows


def equivalent(left: Any, right: Any) -> bool:
    if isinstance(left, float) and isinstance(right, float):
        return math.isclose(left, right, rel_tol=1e-9, abs_tol=1e-6)
    if isinstance(left, str) and isinstance(right, str):
        return left.casefold() == right.casefold()
    return left == right


def prefer_fvn_text(all_value: Any, fvn_value: Any) -> bool:
    """Prefer FvN when it clearly repairs a truncated All_Wells string."""
    if not isinstance(all_value, str) or not isinstance(fvn_value, str):
        return False
    if len(fvn_value) <= len(all_value) + 1:
        return False
    similarity = difflib.SequenceMatcher(
        None, all_value.casefold(), fvn_value.casefold()
    ).ratio()
    return similarity >= 0.75


def read_locations(path: Path, region_audit: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        locations = list(csv.DictReader(handle, delimiter="\t"))
    with region_audit.open(newline="", encoding="utf-8") as handle:
        updates = {row["id"]: row for row in csv.DictReader(handle, delimiter="\t")}
    for row in locations:
        update = updates.get(row["id"])
        if update:
            if update["name"] != row["name"] or update["old_region"] != row["region"]:
                raise ValueError(
                    f"Region audit does not match Location.tsv for {row['id']}"
                )
            row["final_region"] = update["new_region"]
        else:
            row["final_region"] = row["region"]
    if len(locations) != 596:
        raise ValueError(f"Expected 596 Location rows; found {len(locations)}")
    return locations


def load_all_wells(path: Path) -> dict[str, list[tuple[int, tuple[Any, ...]]]]:
    sheet = load_workbook(path, read_only=True, data_only=True)["Wells"]
    rows = sheet.iter_rows(values_only=True)
    header = next(rows)
    if header[2] != "Name" or header[76] != "Comments 3":
        raise ValueError("Unexpected All_Wells workbook schema")
    result: dict[str, list[tuple[int, tuple[Any, ...]]]] = defaultdict(list)
    for row_number, row in enumerate(rows, start=2):
        key = normalize_name(row[2])
        if key:
            result[key].append((row_number, row))
    return result


def load_fvn(path: Path) -> dict[str, tuple[int, tuple[Any, ...]]]:
    sheet = load_workbook(path, read_only=True, data_only=True)[
        "well construction data"
    ]
    rows = sheet.iter_rows(values_only=True)
    next(rows)
    header = next(rows)
    if header[0] != "Column1" or header[40] != "Column18":
        raise ValueError("Unexpected FvN workbook schema")
    result: dict[str, tuple[int, tuple[Any, ...]]] = {}
    for row_number, row in enumerate(rows, start=3):
        key = normalize_name(row[0])
        if not key:
            continue
        if key in result:
            raise ValueError(f"Duplicate normalized FvN location at row {row_number}")
        result[key] = (row_number, row)
    return result


def candidate_score(
    candidate: tuple[int, tuple[Any, ...]], location: dict[str, str]
) -> tuple[int, int, float]:
    _, row = candidate
    exact_name = int(clean_text(row[2]) == location["name"])
    populated = sum(clean_text(value) is not None for value in row[13:77])
    source_latitude = clean_float(row[0])
    source_longitude = clean_float(row[1])
    if source_latitude is None or source_longitude is None:
        distance = float("inf")
    else:
        distance = math.hypot(
            source_latitude - float(location["latitude"]),
            source_longitude - float(location["longitude"]),
        )
    return exact_name, populated, -distance


def select_all_wells_row(
    candidates: list[tuple[int, tuple[Any, ...]]], location: dict[str, str]
) -> tuple[int, tuple[Any, ...]]:
    return max(candidates, key=lambda candidate: candidate_score(candidate, location))


def parse_source_value(spec: FieldSpec, raw: object) -> Any:
    if spec.kind == "float":
        return clean_float(raw)
    if spec.kind == "string":
        return clean_text(raw)
    if spec.kind == "boolean":
        return clean_boolean(raw)
    if spec.kind == "availability":
        return clean_boolean(raw, availability=True)
    raise ValueError(f"Unsupported ordinary field kind: {spec.kind}")


def comments_value(
    all_row: tuple[Any, ...], fvn_row: tuple[Any, ...] | None
) -> tuple[str | None, str]:
    candidates: list[tuple[str, object]] = [
        ("All_Wells Comments 1", all_row[74]),
        ("All_Wells Comments 2", all_row[75]),
    ]
    if clean_date(all_row[76]) is None:
        candidates.append(("All_Wells Comments 3", all_row[76]))
    if fvn_row is not None:
        candidates.append(("FvN Column17", fvn_row[39]))
        if clean_date(fvn_row[40]) is None:
            candidates.append(("FvN Column18", fvn_row[40]))
    values: list[str] = []
    sources: list[str] = []
    seen: set[str] = set()
    for source, raw in candidates:
        value = clean_text(raw)
        if value is None or value.casefold() in {"completed -", "completed"}:
            continue
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        values.append(value)
        sources.append(source)
    return (" | ".join(values) if values else None, "; ".join(sources))


def old_comment_fallbacks(path: Path) -> dict[str, str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    names = payload["dim_context"][0]["typed_values"][0]["values"]["object_refs"]
    comments = payload["typed_values"][38]["values"]["string_values"]
    values: dict[str, list[str]] = defaultdict(list)
    for name, raw in zip(names, comments, strict=True):
        value = clean_text(raw)
        if value is not None and value.casefold() not in {
            existing.casefold() for existing in values[name]
        }:
            values[name].append(value)
    return {name: " | ".join(items) for name, items in values.items()}


def source_field_name(spec: FieldSpec, source: str) -> str:
    if source == "All_Wells" and spec.all_wells_index is not None:
        return f"column {spec.all_wells_index + 1}"
    if source == "FvN" and spec.fvn_index is not None:
        return f"column {spec.fvn_index + 1}"
    return ""


def rule_text(rule: NumericRule) -> str:
    left = "[" if rule.minimum_inclusive else "("
    right = "]" if rule.maximum_inclusive else ")"
    return f"{left}{rule.minimum}, {rule.maximum}{right}"


def normalize_and_validate_row(
    location_name: str,
    values: dict[int, Any],
    provenance: dict[int, tuple[str, str, str]],
    string_normalizations: list[dict[str, Any]],
    numeric_adjustments: list[dict[str, Any]],
) -> None:
    for spec in FIELDS:
        if spec.number == 2:
            normalized = normalize_region(values[spec.number])
        elif spec.kind in {"string", "comments"}:
            normalized = normalize_string(spec.number, values[spec.number])
        else:
            continue
        original = values[spec.number]
        if normalized == original:
            continue
        values[spec.number] = normalized
        action = "set null" if normalized is None else "canonicalized"
        string_normalizations.append(
            {
                "location": location_name,
                "variable_number": spec.number,
                "variable": spec.label,
                "original_value": original,
                "normalized_value": normalized,
                "action": action,
            }
        )
        source, source_field, note = provenance[spec.number]
        provenance[spec.number] = (
            source,
            source_field,
            f"{note}; {action}".strip("; "),
        )

    # A zero-length lower-seal interval is a placeholder, not a physical seal.
    if values[37] == 0 and values[38] == 0:
        for number in (37, 38):
            numeric_adjustments.append(
                {
                    "location": location_name,
                    "variable_number": number,
                    "variable": FIELDS[number - 1].label,
                    "original_value": 0,
                    "replacement_value": None,
                    "reason": "zero-length lower-seal interval is not a physical measurement",
                }
            )
            values[number] = None
            provenance[number] = (
                "invalid source value",
                provenance[number][1],
                "zero-length interval converted to null",
            )

    for number, rule in NUMERIC_RULES.items():
        value = values[number]
        if value is None or numeric_in_range(float(value), rule):
            continue
        numeric_adjustments.append(
            {
                "location": location_name,
                "variable_number": number,
                "variable": FIELDS[number - 1].label,
                "original_value": value,
                "replacement_value": None,
                "reason": f"outside accepted range {rule_text(rule)}",
            }
        )
        values[number] = None
        provenance[number] = (
            "invalid source value",
            provenance[number][1],
            f"outside accepted range {rule_text(rule)}; converted to null",
        )

    # A screen's top/start must be shallower than its bottom/end. When both
    # endpoint depths and elevations are populated but reversed together, swap
    # the paired source values instead of inventing a new depth.
    if (
        values[29] is not None
        and values[30] is not None
        and float(values[29]) > float(values[30])
    ):
        swaps = [(29, 30)]
        if values[31] is not None and values[32] is not None:
            swaps.append((31, 32))
        for left, right in swaps:
            old_left, old_right = values[left], values[right]
            values[left], values[right] = old_right, old_left
            for number, original, replacement in (
                (left, old_left, old_right),
                (right, old_right, old_left),
            ):
                numeric_adjustments.append(
                    {
                        "location": location_name,
                        "variable_number": number,
                        "variable": FIELDS[number - 1].label,
                        "original_value": original,
                        "replacement_value": replacement,
                        "reason": "reversed screen top/bottom pair reordered",
                    }
                )
                provenance[number] = (
                    "reordered source value",
                    provenance[number][1],
                    "reversed screen top/bottom pair reordered",
                )

    # Reconcile definitional relationships. Source values within 0.11 ft are
    # retained; larger discrepancies are replaced by the value implied by the
    # more fundamental endpoints/elevations.
    for target, inputs, function, formula in DERIVATIONS:
        if any(values[index] is None for index in inputs):
            continue
        result = function(*(float(values[index]) for index in inputs))
        if not math.isfinite(result) or result < 0 and target != 8:
            continue
        rule = NUMERIC_RULES.get(target)
        if rule is not None and not numeric_in_range(result, rule):
            continue
        original = values[target]
        if original is not None and math.isclose(
            float(original), result, abs_tol=RELATIONSHIP_TOLERANCE
        ):
            continue
        values[target] = result
        provenance[target] = (
            "derived",
            ", ".join(str(index) for index in inputs),
            formula,
        )
        numeric_adjustments.append(
            {
                "location": location_name,
                "variable_number": target,
                "variable": FIELDS[target - 1].label,
                "original_value": original,
                "replacement_value": result,
                "reason": f"reconciled relationship: {formula}",
            }
        )


def build_row_values(
    location: dict[str, str],
    all_row_info: tuple[int, tuple[Any, ...]],
    fvn_row_info: tuple[int, tuple[Any, ...]] | None,
    conflicts: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    old_comment: str | None,
    string_normalizations: list[dict[str, Any]],
    numeric_adjustments: list[dict[str, Any]],
) -> tuple[dict[int, Any], dict[int, tuple[str, str, str]]]:
    all_row_number, all_row = all_row_info
    fvn_row_number = fvn_row_info[0] if fvn_row_info else None
    fvn_row = fvn_row_info[1] if fvn_row_info else None
    values: dict[int, Any] = {}
    provenance: dict[int, tuple[str, str, str]] = {}

    for spec in FIELDS:
        if spec.kind == "region":
            values[spec.number] = location["final_region"]
            provenance[spec.number] = (
                "canonical Location region",
                "SDT_Location.region",
                "finalized region mapping",
            )
            continue
        if spec.kind == "latitude":
            values[spec.number] = float(location["latitude"])
            provenance[spec.number] = (
                "canonical Location",
                "latitude",
                "exact Location value",
            )
            continue
        if spec.kind == "longitude":
            values[spec.number] = float(location["longitude"])
            provenance[spec.number] = (
                "canonical Location",
                "longitude",
                "exact Location value",
            )
            continue
        if spec.kind == "comments":
            value, source_fields = comments_value(all_row, fvn_row)
            if value is None and old_comment is not None:
                value = old_comment
                source_fields = "v2 Comment variable"
                source = "Brick48 v2 fallback"
                note = "retained legacy comment absent from both current workbooks"
            else:
                source = "merged source comments" if value is not None else "missing"
                note = "deduplicated non-completion comments"
            values[spec.number] = value
            provenance[spec.number] = (
                source,
                source_fields,
                note,
            )
            continue
        if spec.kind == "date":
            all_value = clean_date(all_row[76])
            fvn_value = clean_date(fvn_row[40]) if fvn_row is not None else None
            if all_value is not None:
                values[spec.number] = all_value
                provenance[spec.number] = (
                    "All_Wells",
                    "Comments 3",
                    f"workbook row {all_row_number}",
                )
            elif fvn_value is not None:
                values[spec.number] = fvn_value
                provenance[spec.number] = (
                    "FvN",
                    "Column18",
                    f"workbook row {fvn_row_number}",
                )
            else:
                values[spec.number] = None
                provenance[spec.number] = ("missing", "", "")
            if (
                all_value is not None
                and fvn_value is not None
                and all_value != fvn_value
            ):
                conflicts.append(
                    {
                        "location": location["name"],
                        "variable_number": spec.number,
                        "variable": spec.label,
                        "chosen_source": "All_Wells",
                        "chosen_value": all_value,
                        "alternate_source": "FvN",
                        "alternate_value": fvn_value,
                    }
                )
            continue

        all_raw = (
            all_row[spec.all_wells_index] if spec.all_wells_index is not None else None
        )
        fvn_raw = (
            fvn_row[spec.fvn_index]
            if fvn_row is not None and spec.fvn_index is not None
            else None
        )
        all_value = parse_source_value(spec, all_raw)
        fvn_value = parse_source_value(spec, fvn_raw)
        if clean_text(all_raw) is not None and all_value is None:
            rejected.append(
                {
                    "location": location["name"],
                    "variable_number": spec.number,
                    "variable": spec.label,
                    "source": "All_Wells",
                    "source_value": clean_text(all_raw),
                    "reason": "not valid for target scalar type",
                }
            )
        if clean_text(fvn_raw) is not None and fvn_value is None:
            rejected.append(
                {
                    "location": location["name"],
                    "variable_number": spec.number,
                    "variable": spec.label,
                    "source": "FvN",
                    "source_value": clean_text(fvn_raw),
                    "reason": "not valid for target scalar type",
                }
            )
        fvn_text_override = prefer_fvn_text(all_value, fvn_value)
        if all_value is not None and not fvn_text_override:
            values[spec.number] = all_value
            provenance[spec.number] = (
                "All_Wells",
                source_field_name(spec, "All_Wells"),
                f"workbook row {all_row_number}",
            )
        elif fvn_value is not None:
            values[spec.number] = fvn_value
            provenance[spec.number] = (
                "FvN",
                source_field_name(spec, "FvN"),
                (
                    f"workbook row {fvn_row_number}; repairs truncated All_Wells text"
                    if fvn_text_override
                    else f"workbook row {fvn_row_number}"
                ),
            )
        else:
            values[spec.number] = None
            provenance[spec.number] = ("missing", "", "")
        if (
            all_value is not None
            and fvn_value is not None
            and not equivalent(all_value, fvn_value)
        ):
            chosen_source = "FvN" if fvn_text_override else "All_Wells"
            chosen_value = fvn_value if fvn_text_override else all_value
            alternate_source = "All_Wells" if fvn_text_override else "FvN"
            alternate_value = all_value if fvn_text_override else fvn_value
            conflicts.append(
                {
                    "location": location["name"],
                    "variable_number": spec.number,
                    "variable": spec.label,
                    "chosen_source": chosen_source,
                    "chosen_value": chosen_value,
                    "alternate_source": alternate_source,
                    "alternate_value": alternate_value,
                }
            )

    normalize_and_validate_row(
        location["name"],
        values,
        provenance,
        string_normalizations,
        numeric_adjustments,
    )
    return values, provenance


def old_brick_unique_names(path: Path) -> tuple[int, set[str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    values = payload["dim_context"][0]["typed_values"][0]["values"]
    names = values["object_refs"]
    return len(names), set(names)


def legacy_nonnull_exclusions(
    old_payload: dict[str, Any],
    new_payload: dict[str, Any],
    reviewed_reasons: dict[tuple[str, int], str],
) -> list[dict[str, Any]]:
    old_names = old_payload["dim_context"][0]["typed_values"][0]["values"][
        "object_refs"
    ]
    new_names = new_payload["dim_context"][0]["typed_values"][0]["values"][
        "object_refs"
    ]
    new_index = {name: index for index, name in enumerate(new_names)}
    rows: list[dict[str, Any]] = []
    observed_keys: set[tuple[str, int]] = set()
    for spec, old_typed, new_typed in zip(
        FIELDS, old_payload["typed_values"], new_payload["typed_values"], strict=True
    ):
        old_key = next(key for key in old_typed["values"] if key.endswith("_values"))
        new_key = next(key for key in new_typed["values"] if key.endswith("_values"))
        old_by_name: dict[str, list[Any]] = defaultdict(list)
        for name, value in zip(old_names, old_typed["values"][old_key], strict=True):
            if value is not None and value not in old_by_name[name]:
                old_by_name[name].append(value)
        for name, old_values in old_by_name.items():
            if new_typed["values"][new_key][new_index[name]] is not None:
                continue
            key = (name, spec.number)
            observed_keys.add(key)
            rows.append(
                {
                    "location": name,
                    "variable_number": spec.number,
                    "variable": spec.label,
                    "v2_values": json.dumps(old_values),
                    "v3_value": "null",
                    "reason": reviewed_reasons.get(key, "UNREVIEWED"),
                }
            )
    unreviewed = [row for row in rows if row["reason"] == "UNREVIEWED"]
    if unreviewed:
        raise ValueError(
            "Legacy non-null exclusion set contains unreviewed values: "
            f"{[(row['location'], row['variable_number']) for row in unreviewed]}"
        )
    missing_expected = set(LEGACY_EXCLUSION_REASONS) - observed_keys
    if missing_expected:
        raise ValueError(
            f"Expected legacy exclusions disappeared: {sorted(missing_expected)}"
        )
    return rows


def numeric_sanity_rows(
    names: list[str], values_by_location: dict[str, dict[int, Any]]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for number, rule in NUMERIC_RULES.items():
        observed = [values_by_location[name][number] for name in names]
        populated = [float(value) for value in observed if value is not None]
        violations = [value for value in populated if not numeric_in_range(value, rule)]
        if violations:
            raise ValueError(
                f"Variable {number} has values outside {rule_text(rule)}: {violations[:5]}"
            )
        rows.append(
            {
                "variable_number": number,
                "variable": FIELDS[number - 1].label,
                "accepted_range": rule_text(rule),
                "populated": len(populated),
                "null": len(observed) - len(populated),
                "observed_minimum": min(populated) if populated else None,
                "observed_maximum": max(populated) if populated else None,
                "range_violations": 0,
            }
        )
    return rows


def relationship_sanity_rows(
    names: list[str], values_by_location: dict[str, dict[int, Any]]
) -> list[dict[str, Any]]:
    checks = [
        ("casing top - ground = stickup", (9, 10, 8), lambda a, b, c: abs((a - b) - c)),
        (
            "well casing OD >= ID",
            (16, 17),
            lambda outer, inner: max(0.0, inner - outer),
        ),
        (
            "drive casing OD >= ID",
            (21, 20),
            lambda outer, inner: max(0.0, inner - outer),
        ),
        (
            "drive casing end >= start",
            (23, 22),
            lambda end, start: max(0.0, start - end),
        ),
        ("packing end >= start", (26, 25), lambda end, start: max(0.0, start - end)),
        (
            "screen end - start = interval",
            (30, 29, 28),
            lambda end, start, interval: abs((end - start) - interval),
        ),
        ("upper seal end >= start", (35, 34), lambda end, start: max(0.0, start - end)),
        ("lower seal end >= start", (38, 37), lambda end, start: max(0.0, start - end)),
        (
            "ground - screen start = screen-top elevation",
            (10, 29, 31),
            lambda ground, start, elevation: abs((ground - start) - elevation),
        ),
        (
            "ground - screen end = screen-bottom elevation",
            (10, 30, 32),
            lambda ground, end, elevation: abs((ground - end) - elevation),
        ),
    ]
    rows: list[dict[str, Any]] = []
    for label, numbers, function in checks:
        deviations: list[float] = []
        for name in names:
            inputs = [values_by_location[name][number] for number in numbers]
            if any(value is None for value in inputs):
                continue
            deviations.append(function(*(float(value) for value in inputs)))
        violations = [value for value in deviations if value > RELATIONSHIP_TOLERANCE]
        if violations:
            raise ValueError(
                f"Relationship {label!r} has {len(violations)} violations; max={max(violations)}"
            )
        rows.append(
            {
                "relationship": label,
                "comparable_rows": len(deviations),
                "tolerance": RELATIONSHIP_TOLERANCE,
                "maximum_deviation": max(deviations) if deviations else None,
                "violations": 0,
            }
        )
    return rows


def residual_review_rows(
    names: list[str],
    values_by_location: dict[str, dict[int, Any]],
    provenance_by_location: dict[str, dict[int, tuple[str, str, str]]],
) -> list[dict[str, Any]]:
    """Record source-faithful cross-field values that still merit review."""
    rows: list[dict[str, Any]] = []

    def add(
        name: str,
        category: str,
        numbers: tuple[int, ...],
        reason: str,
        comment_caveat: str,
    ) -> None:
        rows.append(
            {
                "location": name,
                "category": category,
                "fields_and_values": "; ".join(
                    f"{FIELDS[number - 1].label}="
                    f"{json.dumps(values_by_location[name][number])}"
                    for number in numbers
                ),
                "selected_sources": "; ".join(
                    sorted(
                        {provenance_by_location[name][number][0] for number in numbers}
                    )
                ),
                "reason": reason,
                "comment_caveat": comment_caveat,
                "status": "retained with caveat comment",
            }
        )

    for name in names:
        values = values_by_location[name]
        if values[30] is not None and values[12] is not None:
            excess = float(values[30]) - float(values[12])
            if excess > RELATIONSHIP_TOLERANCE:
                add(
                    name,
                    "screen exceeds boring depth",
                    (12, 30),
                    f"screen end is {excess:.2f} ft deeper than boring depth",
                    (
                        "Data caveat: The reported screen end is "
                        f"{excess:.2f} ft deeper than the reported boring depth."
                    ),
                )

        if all(values[number] is not None for number in (29, 30, 34, 35)):
            seal_contains_screen = (
                float(values[34]) <= float(values[29]) + RELATIONSHIP_TOLERANCE
                and float(values[35]) >= float(values[30]) - RELATIONSHIP_TOLERANCE
            )
            if seal_contains_screen:
                exactly_duplicates = math.isclose(
                    float(values[34]), float(values[29]), abs_tol=1e-6
                ) and math.isclose(float(values[35]), float(values[30]), abs_tol=1e-6)
                add(
                    name,
                    "upper seal contains screen interval",
                    (29, 30, 34, 35),
                    (
                        "upper-seal start/end exactly equal screen start/end"
                        if exactly_duplicates
                        else "upper-seal interval contains the entire screen interval"
                    ),
                    (
                        "Data caveat: The reported upper-seal interval exactly "
                        "matches the screen interval."
                        if exactly_duplicates
                        else "Data caveat: The reported upper-seal interval "
                        "contains the entire screen interval."
                    ),
                )

        if values[26] is not None and values[30] is not None:
            gap = float(values[30]) - float(values[26])
            comment = str(values[39] or "").casefold()
            if gap > 2.0 and "packing" not in comment:
                add(
                    name,
                    "large packing-to-screen gap",
                    (26, 30),
                    f"packing end is {gap:.2f} ft shallower than screen end",
                    (
                        "Data caveat: The reported packing end is "
                        f"{gap:.2f} ft shallower than the reported screen end."
                    ),
                )

    return sorted(rows, key=lambda row: (row["location"], row["category"]))


def apply_residual_caveats(
    review_rows: list[dict[str, Any]],
    values_by_location: dict[str, dict[int, Any]],
    provenance_by_location: dict[str, dict[int, tuple[str, str, str]]],
) -> None:
    """Append approved curatorial caveats without changing source measurements."""
    for row in review_rows:
        name = row["location"]
        caveat = row["comment_caveat"]
        current = values_by_location[name][39]
        parts = current.split(" | ") if current else []
        if caveat not in parts:
            parts.append(caveat)
        values_by_location[name][39] = " | ".join(parts)
        source, source_field, note = provenance_by_location[name][39]
        provenance_by_location[name][39] = (
            source,
            source_field,
            f"{note}; approved curatorial depth caveat appended".strip("; "),
        )


def write_process(path: Path) -> None:
    write_tsv(
        path,
        [
            "process",
            "person",
            "campaign",
            "protocol",
            "date_start",
            "date_end",
            "input_objects",
            "output_objects",
        ],
        [
            {
                "process": PROCESS,
                "person": PERSON,
                "campaign": CAMPAIGN,
                "protocol": "null",
                "date_start": PROCESS_DATE,
                "date_end": PROCESS_DATE,
                "input_objects": f"Generic: {OLD_NAME}",
                "output_objects": f"Generic: {NEW_NAME}",
            }
        ],
    )


def validate_payload(
    payload: dict[str, Any],
    locations: list[dict[str, str]],
    values_by_location: dict[str, dict[int, Any]],
) -> None:
    names = [location["name"] for location in locations]
    if payload["name"] != NEW_NAME or payload["description"] != NEW_DESCRIPTION:
        raise ValueError("Replacement name or description is incorrect")
    if payload["n_dimensions"] != 1 or payload["dim_context"][0]["size"] != len(names):
        raise ValueError("Replacement dimension shape is incorrect")
    dim_values = payload["dim_context"][0]["typed_values"][0]["values"]
    if dim_values["object_refs"] != names or dim_values["string_values"] != names:
        raise ValueError("Location object refs are not mirrored exactly")
    if len(set(names)) != len(names):
        raise ValueError("Replacement contains duplicate Location dimension values")
    if len(payload["typed_values"]) != 40:
        raise ValueError("Replacement does not contain the expected 40 variables")
    for index in (2, 3):
        coordinate = payload["typed_values"][index]
        direction = "Easting" if index == 2 else "Northing"
        if coordinate["value_type"]["term_name"] != direction:
            raise ValueError(f"Oak Ridge local-grid coordinate must use {direction}")
        if coordinate["value_units"]["term_name"] != "foot":
            raise ValueError("Oak Ridge local-grid coordinates must use feet")
        context = coordinate.get("value_context", [])
        if len(context) != 2:
            raise ValueError("Oak Ridge coordinate metadata is incomplete")
        if (
            context[0]["value_type"]["term_name"]
            != PROJECTED_COORDINATE_SYSTEM["term_name"]
        ):
            raise ValueError("Oak Ridge projected-coordinate context is missing")
        if context[0]["value"]["string_value"] != LOCAL_GRID_NAME:
            raise ValueError("Oak Ridge projected-coordinate system is incorrect")
        if context[1]["value_type"]["term_name"] != PUBLICATION["term_name"]:
            raise ValueError("Oak Ridge coordinate-system publication is missing")
        if context[1]["value"]["string_value"] != LOCAL_GRID_REFERENCE:
            raise ValueError("Oak Ridge coordinate-system reference is incorrect")
    for spec, typed_value in zip(FIELDS, payload["typed_values"], strict=True):
        array_key = {
            "boolean": "boolean_values",
            "availability": "boolean_values",
            "float": "float_values",
            "latitude": "float_values",
            "longitude": "float_values",
        }.get(spec.kind, "string_values")
        observed = typed_value["values"][array_key]
        expected = [values_by_location[name][spec.number] for name in names]
        if observed != expected:
            raise ValueError(
                f"Variable {spec.number} values differ from the build matrix"
            )
        if len(observed) != len(names):
            raise ValueError(f"Variable {spec.number} length is incorrect")
    longitudes = [values_by_location[name][6] for name in names]
    if not all(value < 0 for value in longitudes):
        raise ValueError("Replacement contains a non-negative longitude")
    for location in locations:
        name = location["name"]
        if values_by_location[name][5] != float(location["latitude"]):
            raise ValueError(f"Latitude differs from Location.tsv for {name}")
        if values_by_location[name][6] != float(location["longitude"]):
            raise ValueError(f"Longitude differs from Location.tsv for {name}")
        if (values_by_location[name][3] is None) != (
            values_by_location[name][4] is None
        ):
            raise ValueError(f"Only one local-grid coordinate is populated for {name}")
    regions = [values_by_location[name][2] for name in names]
    forbidden = (
        REGION_PREFIX,
        "Cluster ",
        "Area Background",
        "Area none",
        ";",
        "not assigned",
    )
    if any(
        any(token.casefold() in region.casefold() for token in forbidden)
        for region in regions
        if region is not None
    ):
        raise ValueError("Replacement contains a deprecated region token")
    if sum(region is None for region in regions) != 7:
        raise ValueError("Replacement must contain exactly seven unresolved area nulls")
    for spec, typed_value in zip(FIELDS, payload["typed_values"], strict=True):
        if spec.kind not in {"string", "comments", "region", "date"}:
            continue
        for value in typed_value["values"]["string_values"]:
            if value is None:
                continue
            if value != value.strip() or re.search(r"\s{2,}", value):
                raise ValueError(
                    f"Variable {spec.number} contains unnormalized whitespace"
                )
    completion_dates = [
        value
        for value in payload["typed_values"][39]["values"]["string_values"]
        if value
    ]
    if any(not ("1900-01-01" <= value <= PROCESS_DATE) for value in completion_dates):
        raise ValueError("Replacement contains an implausible completion date")


def main() -> int:
    args = parse_args()
    location_path = args.source_run / "coral_export/static_tsv/Location.tsv"
    required = [
        location_path,
        args.template,
        args.region_audit,
        args.all_wells,
        args.fvn,
    ]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Required source artifacts are absent: {missing}")
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {args.output}")

    all_locations = read_locations(location_path, args.region_audit)
    all_wells_rows = load_all_wells(args.all_wells)
    fvn_rows = load_fvn(args.fvn)
    selected_locations = [
        location
        for location in all_locations
        if normalize_name(location["name"]) in all_wells_rows
    ]
    if len(selected_locations) != 465:
        raise ValueError(
            f"Expected 465 registered locations with well data; found {len(selected_locations)}"
        )
    old_positions, old_unique_names = old_brick_unique_names(args.template)
    old_comments = old_comment_fallbacks(args.template)
    new_names = {location["name"] for location in selected_locations}
    if not old_unique_names <= new_names:
        raise ValueError(
            f"Replacement dropped old locations: {sorted(old_unique_names - new_names)}"
        )

    conflicts: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    string_normalizations: list[dict[str, Any]] = []
    numeric_adjustments: list[dict[str, Any]] = []
    values_by_location: dict[str, dict[int, Any]] = {}
    provenance_by_location: dict[str, dict[int, tuple[str, str, str]]] = {}
    selected_source_rows: list[dict[str, Any]] = []
    source_coordinate_rows: list[tuple[str, float, float, float, float]] = []
    for location in selected_locations:
        key = normalize_name(location["name"])
        candidates = all_wells_rows[key]
        all_row_info = select_all_wells_row(candidates, location)
        fvn_row_info = fvn_rows.get(key)
        values, provenance = build_row_values(
            location,
            all_row_info,
            fvn_row_info,
            conflicts,
            rejected,
            old_comments.get(location["name"]),
            string_normalizations,
            numeric_adjustments,
        )
        values_by_location[location["name"]] = values
        provenance_by_location[location["name"]] = provenance
        selected_source_rows.append(
            {
                "location": location["name"],
                "all_wells_row": all_row_info[0],
                "all_wells_name": clean_text(all_row_info[1][2]),
                "candidate_count": len(candidates),
                "fvn_row": fvn_row_info[0] if fvn_row_info else "",
                "fvn_name": clean_text(fvn_row_info[1][0]) if fvn_row_info else "",
            }
        )
        if fvn_row_info is not None:
            source_easting = clean_float(fvn_row_info[1][3])
            source_northing = clean_float(fvn_row_info[1][4])
            if source_easting is not None and source_northing is not None:
                source_coordinate_rows.append(
                    (
                        location["name"],
                        source_easting,
                        source_northing,
                        float(location["latitude"]),
                        float(location["longitude"]),
                    )
                )

    coordinate_summary, source_coordinate_validation = similarity_transform_report(
        source_coordinate_rows
    )
    names = [location["name"] for location in selected_locations]
    numeric_sanity = numeric_sanity_rows(names, values_by_location)
    relationship_sanity = relationship_sanity_rows(names, values_by_location)
    residual_review = residual_review_rows(
        names, values_by_location, provenance_by_location
    )
    if len(residual_review) != 7:
        raise ValueError(
            f"Expected seven approved depth caveats; found {len(residual_review)}"
        )
    apply_residual_caveats(residual_review, values_by_location, provenance_by_location)

    old_payload = json.loads(args.template.read_text(encoding="utf-8"))
    payload = json.loads(args.template.read_text(encoding="utf-8"))
    payload["name"] = NEW_NAME
    payload["description"] = NEW_DESCRIPTION
    foot_unit = dict(payload["typed_values"][7]["value_units"])
    for index in (2, 3):
        payload["typed_values"][index]["value_units"] = dict(foot_unit)
        payload["typed_values"][index]["value_context"] = [
            {
                "value_type": dict(PROJECTED_COORDINATE_SYSTEM),
                "value": {
                    "scalar_type": "string",
                    "string_value": LOCAL_GRID_NAME,
                },
            },
            {
                "value_type": dict(PUBLICATION),
                "value": {
                    "scalar_type": "string",
                    "string_value": LOCAL_GRID_REFERENCE,
                },
            },
        ]
    payload["dim_context"][0]["size"] = len(names)
    dim_values = payload["dim_context"][0]["typed_values"][0]["values"]
    dim_values["object_refs"] = names
    dim_values["string_values"] = names.copy()
    for spec, typed_value in zip(FIELDS, payload["typed_values"], strict=True):
        array_key = {
            "boolean": "boolean_values",
            "availability": "boolean_values",
            "float": "float_values",
            "latitude": "float_values",
            "longitude": "float_values",
        }.get(spec.kind, "string_values")
        typed_value["values"][array_key] = [
            values_by_location[name][spec.number] for name in names
        ]
    validate_payload(payload, selected_locations, values_by_location)
    reviewed_reasons = dict(LEGACY_EXCLUSION_REASONS)
    for row in string_normalizations:
        if row["normalized_value"] is None:
            reviewed_reasons[(row["location"], row["variable_number"])] = (
                f"{row['variable']} placeholder or unsupported value normalized to null"
            )
    for row in numeric_adjustments:
        if row["replacement_value"] is None:
            reviewed_reasons[(row["location"], row["variable_number"])] = row["reason"]
    legacy_exclusions = legacy_nonnull_exclusions(
        old_payload, payload, reviewed_reasons
    )

    json_dir = args.output / "json"
    check_dir = args.output / "check"
    process_dir = args.output / "process"
    reports_dir = args.output / "reports"
    for directory in (json_dir, check_dir, process_dir, reports_dir):
        directory.mkdir(parents=True)

    json_path = json_dir / "hazen_oak_ridge_well_construction_data_v3.json"
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    checked = run_java("gov.lbl.enigma.app.CheckGeneric", json_path)
    check_output = (checked.stdout or "") + (checked.stderr or "")
    check_path = check_dir / (json_path.name + ".check")
    check_path.write_text(check_output, encoding="utf-8")
    if checked.returncode != 0 or "Generic is OK!" not in check_output:
        raise RuntimeError(f"CheckGeneric failed for {json_path}:\n{check_output}")

    process_path = (
        process_dir / "process_update_data_hazen_well_construction_v3_20260820.tsv"
    )
    write_process(process_path)
    (args.output / "files_to_import.txt").write_text(
        f"json/{json_path.name}\nprocess/{process_path.name}\n", encoding="utf-8"
    )
    (args.output / "import_to_coral.py").write_text(
        "# Upload both files listed in files_to_import.txt, then run in order.\n"
        f"toolx.upload_brick('{json_path.name}')\n"
        f"toolx.upload_process('Update Data', '{process_path.name}')\n",
        encoding="utf-8",
    )

    provenance_rows: list[dict[str, Any]] = []
    for location in selected_locations:
        name = location["name"]
        for spec in FIELDS:
            source, source_field, note = provenance_by_location[name][spec.number]
            provenance_rows.append(
                {
                    "location": name,
                    "variable_number": spec.number,
                    "variable": spec.label,
                    "value": json.dumps(values_by_location[name][spec.number]),
                    "source": source,
                    "source_field": source_field,
                    "note": note,
                }
            )
    write_tsv(
        reports_dir / "field_value_provenance_20260820.tsv",
        list(provenance_rows[0]),
        provenance_rows,
    )
    write_tsv(
        reports_dir / "source_conflicts_20260820.tsv",
        (
            list(conflicts[0])
            if conflicts
            else [
                "location",
                "variable_number",
                "variable",
                "chosen_source",
                "chosen_value",
                "alternate_source",
                "alternate_value",
            ]
        ),
        conflicts,
    )
    write_tsv(
        reports_dir / "rejected_source_values_20260820.tsv",
        (
            list(rejected[0])
            if rejected
            else [
                "location",
                "variable_number",
                "variable",
                "source",
                "source_value",
                "reason",
            ]
        ),
        rejected,
    )
    write_tsv(
        reports_dir / "selected_source_rows_20260820.tsv",
        list(selected_source_rows[0]),
        selected_source_rows,
    )
    write_tsv(
        reports_dir / "string_normalizations_20260820.tsv",
        list(string_normalizations[0]),
        string_normalizations,
    )
    write_tsv(
        reports_dir / "numeric_adjustments_20260820.tsv",
        list(numeric_adjustments[0]),
        numeric_adjustments,
    )
    write_tsv(
        reports_dir / "numeric_sanity_20260820.tsv",
        list(numeric_sanity[0]),
        numeric_sanity,
    )
    write_tsv(
        reports_dir / "relationship_sanity_20260820.tsv",
        list(relationship_sanity[0]),
        relationship_sanity,
    )
    write_tsv(
        reports_dir / "residual_review_candidates_20260821.tsv",
        list(residual_review[0]),
        residual_review,
    )
    write_tsv(
        reports_dir / "source_coordinate_correspondence_20260820.tsv",
        list(source_coordinate_validation[0]),
        source_coordinate_validation,
    )
    output_coordinate_rows = [
        {
            "location": location["name"],
            "location_tsv_latitude": location["latitude"],
            "location_tsv_longitude": location["longitude"],
            "brick_latitude": values_by_location[location["name"]][5],
            "brick_longitude": values_by_location[location["name"]][6],
            "brick_local_grid_easting_ft": values_by_location[location["name"]][3],
            "brick_local_grid_northing_ft": values_by_location[location["name"]][4],
        }
        for location in selected_locations
    ]
    write_tsv(
        reports_dir / "canonical_coordinate_validation_20260820.tsv",
        list(output_coordinate_rows[0]),
        output_coordinate_rows,
    )
    write_tsv(
        reports_dir / "legacy_nonnull_values_not_retained_20260820.tsv",
        list(legacy_exclusions[0]),
        legacy_exclusions,
    )
    write_tsv(
        reports_dir / "replacement_mapping_20260820.tsv",
        ["source_brick", "source_name", "replacement_name", "reason"],
        [
            {
                "source_brick": SOURCE_BRICK,
                "source_name": OLD_NAME,
                "replacement_name": NEW_NAME,
                "reason": (
                    "Deduplicate locations; add registered wells present in the current "
                    "source workbook; reconcile all 40 variables; use canonical Location "
                    "coordinates and finalized regions"
                ),
            }
        ],
    )

    source_counts = Counter(
        provenance_by_location[name][spec.number][0]
        for name in names
        for spec in FIELDS
    )
    population = {
        str(spec.number): {
            "variable": spec.label,
            "populated": sum(
                values_by_location[name][spec.number] is not None for name in names
            ),
            "null": sum(
                values_by_location[name][spec.number] is None for name in names
            ),
        }
        for spec in FIELDS
    }
    summary = {
        "inputs": {
            "location_tsv": {
                "path": str(location_path),
                "sha256": sha256(location_path),
            },
            "region_audit": {
                "path": str(args.region_audit),
                "sha256": sha256(args.region_audit),
            },
            "v2_template": {
                "path": str(args.template),
                "sha256": sha256(args.template),
            },
            "all_wells_workbook": {
                "path": str(args.all_wells),
                "sha256": sha256(args.all_wells),
            },
            "fvn_workbook": {
                "path": str(args.fvn),
                "sha256": sha256(args.fvn),
            },
        },
        "source_run": str(args.source_run),
        "source_brick": SOURCE_BRICK,
        "source_name": OLD_NAME,
        "replacement_name": NEW_NAME,
        "replacement_description": NEW_DESCRIPTION,
        "source_dimension_positions": old_positions,
        "source_unique_locations": len(old_unique_names),
        "duplicate_positions_removed": old_positions - len(old_unique_names),
        "replacement_unique_locations": len(names),
        "registered_locations_added": len(new_names - old_unique_names),
        "all_source_locations_retained": old_unique_names <= new_names,
        "source_selection_counts": dict(sorted(source_counts.items())),
        "derived_values": source_counts.get("derived", 0),
        "string_values_normalized": len(string_normalizations),
        "numeric_values_adjusted": len(numeric_adjustments),
        "numeric_range_violations": 0,
        "relationship_violations": 0,
        "residual_review_candidates": len(residual_review),
        "depth_caveats_appended": len(residual_review),
        "coordinate_validation": {
            "latitude_longitude_exactly_match_location_tsv": True,
            "output_coordinate_system": f"{LOCAL_GRID_NAME} (feet)",
            "source_local_grid_values_preserved": True,
            "source_local_grid_correspondence": coordinate_summary,
        },
        "field_population": population,
        "source_conflicts": len(conflicts),
        "rejected_source_values": len(rejected),
        "legacy_nonnull_values_not_retained": len(legacy_exclusions),
        "areas": dict(
            sorted(
                Counter(
                    (
                        values_by_location[name][2]
                        if values_by_location[name][2] is not None
                        else "<null>"
                    )
                    for name in names
                ).items()
            )
        ),
        "json_file": str(json_path.relative_to(args.output)),
        "json_bytes": json_path.stat().st_size,
        "json_sha256": sha256(json_path),
        "checkgeneric_passed": True,
        "process_file": str(process_path.relative_to(args.output)),
        "reports": [
            "reports/field_value_provenance_20260820.tsv",
            "reports/source_conflicts_20260820.tsv",
            "reports/rejected_source_values_20260820.tsv",
            "reports/selected_source_rows_20260820.tsv",
            "reports/string_normalizations_20260820.tsv",
            "reports/numeric_adjustments_20260820.tsv",
            "reports/numeric_sanity_20260820.tsv",
            "reports/relationship_sanity_20260820.tsv",
            "reports/residual_review_candidates_20260821.tsv",
            "reports/canonical_coordinate_validation_20260820.tsv",
            "reports/source_coordinate_correspondence_20260820.tsv",
            "reports/legacy_nonnull_values_not_retained_20260820.tsv",
            "reports/replacement_mapping_20260820.tsv",
        ],
    }
    summary_path = reports_dir / "brick48_v3_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    readme = f"""# Brick48 v3 CORAL replacement

This package replaces `{OLD_NAME}` with `{NEW_NAME}`.

The replacement contains one row per registered CORAL Location represented in
the current well-construction workbook: **{len(names)} unique locations**. It
removes {old_positions - len(old_unique_names)} duplicate dimension positions,
retains all {len(old_unique_names)} locations in v2, and adds
{len(new_names - old_unique_names)} registered wells with source construction
records.

## Value precedence

1. Latitude and longitude are the exact canonical values from `Location.tsv`.
2. Easting and northing preserve the source Oak Ridge Y-12 Plant Grid
   values. They use the generalized COMO Easting and Northing microtypes, feet
   as their unit, and `Oak Ridge Y-12 Plant (Y-12) Grid` as structured
   `Projected Coordinate System` context. The grid definition is referenced as
   `Publication = ORNL/TM-11779; DOI:10.2172/814090`. The values were
   independently checked against Tennessee State Plane and agree after their
   documented rotation/translation.
3. The area variable is the finalized `SDT_Location.region` value with the
   common `Tennessee (TN), Oak Ridge Reservation (ORR)` prefix removed. The
   seven locations having no more-specific assignment are JSON `null`.
4. Other fields use the selected row from
   `All_Wells_ConstructionData_GoogleEarthTags.xlsx`.
5. Missing values are filled from `Oak Ridge well construction data FvN.xlsx`.
6. A legacy v2 comment is retained only when both current workbooks lack a
   comment for that location.
7. Missing or inconsistent casing/screen values are reconciled only from
   explicit arithmetic
   relationships and are marked `derived` in the provenance report.
8. Unavailable, nonphysical, or out-of-range source values are JSON `null`.

The All_Wells workbook wins substantive conflicts because it is the newer,
more comprehensive source. FvN wins only when it clearly repairs a truncated
All_Wells text value. Every selected value and conflict is recorded under
`reports/`.

Categorical strings use consistent capitalization and spelling while preserving
acronyms. Obvious comment typos and spacing errors are repaired. Every change is
listed in `reports/string_normalizations_20260820.tsv`.

Approved construction-category aliases are normalized as follows: `SAND #2` to
`Sand-2`, `4" Schedule 40 PVC` to `PVC40`, and the noncanonical screen code
`PVC/SLT/` to the site-defined slotted-screen code `PVC/SL/` while retaining its
reported opening size.

Numeric fields are checked against broad, field-specific physical/site ranges,
and definitional relationships (for example screen end minus screen start equals
screened interval) are checked at 0.11-foot tolerance. The accepted ranges,
adjustments, relationship checks, canonical-coordinate comparison, and source
local-grid/state-plane comparison are under `reports/`.

Seven source-faithful cross-field combinations have inconsistent reported
depths. The numeric values are retained unchanged, explicit caveats are
appended to their Comment values, and the cases are listed in
`reports/residual_review_candidates_20260821.tsv`.

Non-null v2 cells intentionally changed to null are listed with reviewed reasons
in `reports/legacy_nonnull_values_not_retained_20260820.tsv`.

## Import order

Upload the files listed in `files_to_import.txt`, then run the two commands in
`import_to_coral.py` in order. The Update Data process links v2 as its input and
v3 as its output, making v3 the current replacement.

`check/hazen_oak_ridge_well_construction_data_v3.json.check` must end with
`Generic is OK!` before import.
"""
    (args.output / "README.md").write_text(readme, encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
