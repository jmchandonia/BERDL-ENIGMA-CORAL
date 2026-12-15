#!/usr/bin/env python3
"""Build the sign-corrected Brick48 v2 and its CORAL update-data process."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_RUN = ROOT / "sync-coral-to-berdl/exports/sync-20260813-165014"
DEFAULT_OUTPUT = ROOT / "coral_import/brick48_v2_20260819"

SOURCE_BRICK = "Brick0000048"
OLD_NAME = "hazen_oak_ridge_well_construction_data.hndarray"
NEW_NAME = "hazen_oak_ridge_well_construction_data_v2.ndarray"
OLD_DESCRIPTION = "Oak Ridge Well Construction Data"
NEW_DESCRIPTION = (
    "Oak Ridge Well Construction Data (v2; canonical location coordinates)"
)
LONGITUDE_VARIABLE = "6"
LATITUDE_VARIABLE = "5"
PROCESS = "Update Data <PROCESS:0000053>"
PERSON = "John-Marc Chandonia <ENIGMA:0000057>"
CAMPAIGN = "Field Sampling <ENIGMA:0000095>"
PROCESS_DATE = "2026-08-19"
# Location.tsv contains coordinates rounded differently from this historic
# well-construction dataset. The largest observed difference is 5e-6 degrees;
# this guard accepts those sub-meter differences while rejecting a wrong site.
ABS_TOLERANCE = 1e-5

JAVA_CLASSES = Path("/h/jmc/src/java/classes")
JAVA_JARS = [
    Path(
        "/h/jmc/.m2/repository/com/fasterxml/jackson/core/"
        "jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar"
    ),
    Path(
        "/h/jmc/.m2/repository/com/fasterxml/jackson/core/"
        "jackson-core/2.5.1/jackson-core-2.5.1.jar"
    ),
    Path(
        "/h/jmc/.m2/repository/com/fasterxml/jackson/core/"
        "jackson-databind/2.5.1/jackson-databind-2.5.1.jar"
    ),
    Path(
        "/h/jmc/.m2/repository/com/opencsv/opencsv/"
        "4.3.2/opencsv-4.3.2.jar"
    ),
    Path(
        "/h/jmc/.m2/repository/org/apache/commons/commons-lang3/"
        "3.4/commons-lang3-3.4.jar"
    ),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", type=Path, default=DEFAULT_SOURCE_RUN)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def java_classpath() -> str:
    required = [JAVA_CLASSES, *JAVA_JARS]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing Java classpath entries: {missing}")
    return os.pathsep.join(str(path) for path in required)


def run_java(class_name: str, *paths: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "java",
            "-Xmx2g",
            "-cp",
            java_classpath(),
            class_name,
            *(str(path) for path in paths),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_location_coordinates(path: Path) -> dict[str, tuple[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required = {"name", "latitude", "longitude"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Location TSV is missing columns: {sorted(missing)}")
        rows = {row["name"]: (row["latitude"], row["longitude"]) for row in reader}
    return rows


def parse_brick_csv(path: Path) -> dict[str, Any]:
    name = None
    description = None
    dimension_names: dict[int, str] = {}
    values: dict[str, dict[int, str]] = {
        LATITUDE_VARIABLE: {},
        LONGITUDE_VARIABLE: {},
    }
    active_dimension = False
    in_data = False
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if not row:
                continue
            if row[0] == "name":
                name = row[1]
            elif row[0] == "description":
                description = row[1]
            elif row[0] == "dmeta":
                active_dimension = row[1] == "2"
            elif row[0] == "data":
                in_data = True
                active_dimension = False
            elif active_dimension:
                index = int(row[0])
                if index in dimension_names:
                    raise ValueError(f"Duplicate location dimension index: {index}")
                dimension_names[index] = row[1].rsplit(" <", 1)[0]
            elif in_data and row[0] in values:
                index = int(row[1])
                if index in values[row[0]]:
                    raise ValueError(
                        f"Duplicate variable/index row: {row[0]}/{index}"
                    )
                values[row[0]][index] = row[2]
    if name != OLD_NAME or description != OLD_DESCRIPTION:
        raise ValueError(
            f"Unexpected source metadata: name={name!r}, description={description!r}"
        )
    expected_indexes = set(range(1, 493))
    if set(dimension_names) != expected_indexes:
        raise ValueError(
            "Expected location dimension indexes 1..492; "
            f"found {len(dimension_names)}"
        )
    return {
        "dimension_names": dimension_names,
        "unique_dimension_names": len(set(dimension_names.values())),
        "latitudes": values[LATITUDE_VARIABLE],
        "longitudes": values[LONGITUDE_VARIABLE],
    }


def validate_against_locations(
    parsed: dict[str, Any],
    locations: dict[str, tuple[str, str]],
) -> list[dict[str, Any]]:
    dimension_names: dict[int, str] = parsed["dimension_names"]
    latitudes: dict[int, str] = parsed["latitudes"]
    longitudes: dict[int, str] = parsed["longitudes"]
    missing_locations = sorted(set(dimension_names.values()) - set(locations))
    if missing_locations:
        raise ValueError(
            f"Brick48 references unknown Location names: {missing_locations[:10]}"
        )
    if len(longitudes) != 488:
        raise ValueError(f"Expected 488 non-null longitudes; found {len(longitudes)}")
    if set(latitudes) != set(longitudes):
        raise ValueError(
            "Latitude and longitude populated indexes differ; refusing a partial rewrite"
        )

    audit: list[dict[str, Any]] = []
    for index, name in sorted(dimension_names.items()):
        raw_latitude = latitudes.get(index)
        raw_longitude = longitudes.get(index)
        canonical_latitude_text, canonical_longitude_text = locations[name]
        canonical_latitude = float(canonical_latitude_text)
        canonical_longitude = float(canonical_longitude_text)
        if canonical_longitude >= 0:
            raise ValueError(
                f"Expected a west/negative canonical longitude at {name}: "
                f"{canonical_longitude}"
            )
        if not (-90 <= canonical_latitude <= 90):
            raise ValueError(
                f"Invalid canonical latitude at {name}: {canonical_latitude}"
            )

        longitude_difference = None
        latitude_difference = None
        if raw_longitude is not None:
            source_longitude = float(raw_longitude)
            if source_longitude <= 0:
                raise ValueError(
                    f"Expected a positive source longitude at {name}: "
                    f"{source_longitude}"
                )
            longitude_difference = abs(
                source_longitude - abs(canonical_longitude)
            )
            if longitude_difference > ABS_TOLERANCE:
                raise ValueError(
                    f"Longitude magnitude mismatch at {name}: "
                    f"brick={source_longitude}, Location={canonical_longitude}"
                )
        if raw_latitude is not None:
            source_latitude = float(raw_latitude)
            latitude_difference = abs(source_latitude - canonical_latitude)
            if latitude_difference > ABS_TOLERANCE:
                raise ValueError(
                    f"Latitude mismatch at {name}: brick={source_latitude}, "
                    f"Location={canonical_latitude}"
                )

        audit.append(
            {
                "dimension_index": index,
                "sdt_location_name": name,
                "source_latitude_degree": raw_latitude or "",
                "canonical_latitude_degree": canonical_latitude_text,
                "source_longitude_degree": raw_longitude or "",
                "canonical_longitude_degree": canonical_longitude_text,
                "source_coordinates_were_null": int(
                    raw_latitude is None and raw_longitude is None
                ),
                "latitude_changed": int(
                    raw_latitude is None
                    or float(raw_latitude) != canonical_latitude
                ),
                "longitude_changed": int(
                    raw_longitude is None
                    or float(raw_longitude) != canonical_longitude
                ),
                "latitude_difference_degree": (
                    ""
                    if latitude_difference is None
                    else format(latitude_difference, ".15g")
                ),
                "longitude_magnitude_difference_degree": (
                    ""
                    if longitude_difference is None
                    else format(longitude_difference, ".15g")
                ),
            }
        )
    return audit


def rewrite_source_csv(
    source: Path,
    destination: Path,
    parsed: dict[str, Any],
    locations: dict[str, tuple[str, str]],
) -> dict[str, int]:
    dimension_names: dict[int, str] = parsed["dimension_names"]
    canonical_values = {
        LATITUDE_VARIABLE: {
            index: locations[name][0] for index, name in dimension_names.items()
        },
        LONGITUDE_VARIABLE: {
            index: locations[name][1] for index, name in dimension_names.items()
        },
    }
    replacements = {
        f"name,{OLD_NAME}".encode(): f"name,{NEW_NAME}".encode(),
        f"description,{OLD_DESCRIPTION}".encode(): (
            f"description,{NEW_DESCRIPTION}".encode()
        ),
    }
    counts = {key: 0 for key in replacements}
    source_coordinate_rows = {LATITUDE_VARIABLE: 0, LONGITUDE_VARIABLE: 0}
    inserted: set[str] = set()
    in_data = False
    with source.open("rb") as src, destination.open("wb") as dst:
        for line in src:
            content = line.rstrip(b"\r\n")
            newline = line[len(content):]
            replacement = replacements.get(content)
            if replacement is not None:
                counts[content] += 1
                content = replacement
            if content == b"data":
                in_data = True
                dst.write(content + newline)
                continue
            if in_data:
                fields = content.split(b",", 2)
                variable = fields[0].decode() if len(fields) == 3 else ""
                if variable in canonical_values:
                    source_coordinate_rows[variable] += 1
                    if variable not in inserted:
                        for index in range(1, 493):
                            value = canonical_values[variable][index]
                            dst.write(f"{variable},{index},{value}".encode() + newline)
                        inserted.add(variable)
                    continue
            dst.write(content + newline)
    bad_counts = {
        key.decode(): count for key, count in counts.items() if count != 1
    }
    if bad_counts:
        raise ValueError(f"Expected each metadata replacement once: {bad_counts}")
    if inserted != {LATITUDE_VARIABLE, LONGITUDE_VARIABLE}:
        raise ValueError(
            f"Failed to replace both coordinate variables: {sorted(inserted)}"
        )
    expected_source = {
        LATITUDE_VARIABLE: len(parsed["latitudes"]),
        LONGITUDE_VARIABLE: len(parsed["longitudes"]),
    }
    if source_coordinate_rows != expected_source:
        raise ValueError(
            "Source coordinate-row count changed during rewrite: "
            f"expected={expected_source}, observed={source_coordinate_rows}"
        )
    return {
        "source_latitude_rows": source_coordinate_rows[LATITUDE_VARIABLE],
        "source_longitude_rows": source_coordinate_rows[LONGITUDE_VARIABLE],
        "replacement_latitude_rows": 492,
        "replacement_longitude_rows": 492,
    }


def _json_coordinate_values(payload: dict[str, Any], term: str) -> list[Any]:
    variables = [
        value
        for value in payload.get("typed_values", [])
        if value.get("value_type", {}).get("oterm_ref") == term
    ]
    if len(variables) != 1:
        raise ValueError(f"Expected one {term} typed value; found {len(variables)}")
    values = variables[0].get("values", {}).get("float_values")
    if not isinstance(values, list) or len(values) != 492:
        raise ValueError(f"Replacement {term} array does not have length 492")
    return values


def validate_json(
    path: Path,
    parsed: dict[str, Any],
    locations: dict[str, tuple[str, str]],
) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("name") != NEW_NAME:
        raise ValueError(f"Unexpected replacement JSON name: {payload.get('name')}")
    if payload.get("description") != NEW_DESCRIPTION:
        raise ValueError("Unexpected replacement JSON description")
    latitudes = _json_coordinate_values(payload, "ME:0000211")
    longitudes = _json_coordinate_values(payload, "ME:0000212")
    expected_latitudes = [
        float(locations[parsed["dimension_names"][index]][0])
        for index in range(1, 493)
    ]
    expected_longitudes = [
        float(locations[parsed["dimension_names"][index]][1])
        for index in range(1, 493)
    ]
    if latitudes != expected_latitudes:
        raise ValueError("Replacement latitude values differ from Location.tsv")
    if longitudes != expected_longitudes:
        raise ValueError("Replacement longitude values differ from Location.tsv")
    if not all(value < 0 for value in longitudes):
        raise ValueError("Replacement JSON contains a non-negative longitude")
    return {
        "latitude": {
            "populated": len(latitudes),
            "null": sum(value is None for value in latitudes),
            "minimum": min(latitudes),
            "maximum": max(latitudes),
        },
        "longitude": {
            "populated": len(longitudes),
            "null": sum(value is None for value in longitudes),
            "minimum": min(longitudes),
            "maximum": max(longitudes),
        },
    }


def write_tsv(
    path: Path, fieldnames: list[str], rows: list[dict[str, Any]]
) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            delimiter="\t",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def write_process(path: Path) -> None:
    fields = [
        "process",
        "person",
        "campaign",
        "protocol",
        "date_start",
        "date_end",
        "input_objects",
        "output_objects",
    ]
    write_tsv(
        path,
        fields,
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


def write_import_helpers(output: Path, json_path: Path, process_path: Path) -> None:
    (output / "files_to_import.txt").write_text(
        f"json/{json_path.name}\nprocess/{process_path.name}\n",
        encoding="utf-8",
    )
    (output / "import_to_coral.py").write_text(
        "# Upload both files listed in files_to_import.txt, then run in order.\n"
        f"toolx.upload_brick('{json_path.name}')\n"
        f"toolx.upload_process('Update Data', '{process_path.name}')\n",
        encoding="utf-8",
    )


def main() -> int:
    args = parse_args()
    source_csv = args.source_run / "coral_export/brick_csv/Brick0000048.csv"
    location_tsv = args.source_run / "coral_export/static_tsv/Location.tsv"
    for required in (source_csv, location_tsv):
        if not required.is_file():
            raise FileNotFoundError(f"Required source artifact is absent: {required}")
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {args.output}")

    parsed = parse_brick_csv(source_csv)
    locations = read_location_coordinates(location_tsv)
    audit = validate_against_locations(parsed, locations)

    json_dir = args.output / "json"
    check_dir = args.output / "check"
    process_dir = args.output / "process"
    report_dir = args.output / "reports"
    for directory in (json_dir, check_dir, process_dir, report_dir):
        directory.mkdir(parents=True)

    json_path = json_dir / "hazen_oak_ridge_well_construction_data_v2.json"
    check_path = check_dir / (json_path.name + ".check")
    process_path = (
        process_dir
        / "process_update_data_hazen_well_construction_v2_20260819.tsv"
    )
    audit_path = report_dir / "coordinate_correction_audit_20260819.tsv"

    with tempfile.TemporaryDirectory(prefix="brick48_v2_", dir="/tmp") as tmpdir:
        corrected_csv = Path(tmpdir) / "Brick0000048_v2.csv"
        rewrite_counts = rewrite_source_csv(
            source_csv, corrected_csv, parsed, locations
        )
        converted = run_java(
            "gov.lbl.enigma.app.ConvertGeneric", corrected_csv, json_path
        )
        if converted.returncode != 0:
            raise RuntimeError(
                "ConvertGeneric failed:\n"
                + (converted.stdout or "")
                + (converted.stderr or "")
            )

    json_stats = validate_json(json_path, parsed, locations)
    checked = run_java("gov.lbl.enigma.app.CheckGeneric", json_path)
    check_output = (checked.stdout or "") + (checked.stderr or "")
    check_path.write_text(check_output, encoding="utf-8")
    if checked.returncode != 0 or "Generic is OK!" not in check_output:
        raise RuntimeError(f"CheckGeneric failed for {json_path}:\n{check_output}")

    write_process(process_path)
    write_tsv(audit_path, list(audit[0]), audit)
    mapping_path = report_dir / "replacement_mapping_20260819.tsv"
    write_tsv(
        mapping_path,
        ["source_brick", "source_name", "replacement_name", "reason"],
        [
            {
                "source_brick": SOURCE_BRICK,
                "source_name": OLD_NAME,
                "replacement_name": NEW_NAME,
                "reason": (
                    "Replace latitude and longitude values with the canonical "
                    "coordinates from Location.tsv for all 492 dimension positions"
                ),
            }
        ],
    )
    write_import_helpers(args.output, json_path, process_path)

    maximum_abs_difference = max(
        float(row["longitude_magnitude_difference_degree"])
        for row in audit
        if row["longitude_magnitude_difference_degree"] != ""
    )
    maximum_latitude_difference = max(
        float(row["latitude_difference_degree"])
        for row in audit
        if row["latitude_difference_degree"] != ""
    )
    summary = {
        "source_run": str(args.source_run),
        "source_brick": SOURCE_BRICK,
        "source_name": OLD_NAME,
        "replacement_name": NEW_NAME,
        "replacement_description": NEW_DESCRIPTION,
        "source_dimension_locations": len(parsed["dimension_names"]),
        "source_unique_location_names": parsed["unique_dimension_names"],
        "source_coordinate_rows": {
            "latitude": rewrite_counts["source_latitude_rows"],
            "longitude": rewrite_counts["source_longitude_rows"],
        },
        "replacement_coordinate_rows": {
            "latitude": rewrite_counts["replacement_latitude_rows"],
            "longitude": rewrite_counts["replacement_longitude_rows"],
        },
        "source_null_coordinate_positions_filled": sum(
            int(row["source_coordinates_were_null"]) for row in audit
        ),
        "latitude_positions_changed": sum(
            int(row["latitude_changed"]) for row in audit
        ),
        "longitude_positions_changed": sum(
            int(row["longitude_changed"]) for row in audit
        ),
        "canonical_location_positions_matched": len(audit),
        "maximum_absolute_longitude_difference_degree": maximum_abs_difference,
        "maximum_latitude_difference_degree": maximum_latitude_difference,
        "replacement_coordinate_stats": json_stats,
        "json_file": str(json_path.relative_to(args.output)),
        "json_bytes": json_path.stat().st_size,
        "json_sha256": sha256(json_path),
        "checkgeneric_passed": True,
        "process_file": str(process_path.relative_to(args.output)),
        "audit_file": str(audit_path.relative_to(args.output)),
        "mapping_file": str(mapping_path.relative_to(args.output)),
    }
    summary_path = report_dir / "brick48_v2_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
