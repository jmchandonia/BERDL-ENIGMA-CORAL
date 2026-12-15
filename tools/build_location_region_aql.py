#!/usr/bin/env python3
"""Build guarded AQL statements for normalizing SDT_Location.region.

The source priority is:

1. Named waste-management facilities and other authoritative functional areas.
2. Explicit Area values in All_Wells_ConstructionData_GoogleEarthTags.xlsx.
3. Explicit Area values in Oak Ridge well construction data FvN.xlsx.
4. The Area/Background polygons in ENIGMA_projects&wells_20221215.kmz.
5. A normalized form of the existing SDT_Location region classification.

The generated UPDATE query refuses to make any change if a target document is
missing, its name has changed, or its current region differs from the export
used to build the package.
"""

from __future__ import annotations

import csv
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

from lxml import etree
from openpyxl import load_workbook
from shapely.geometry import Point, Polygon


ROOT = Path(__file__).resolve().parents[1]
LOCATION_TSV = (
    ROOT
    / "sync-coral-to-berdl/exports/sync-20260813-165014/coral_export/static_tsv/Location.tsv"
)
ALL_WELLS_XLSX = ROOT / "All_Wells_ConstructionData_GoogleEarthTags.xlsx"
FVN_XLSX = ROOT / "Oak Ridge well construction data FvN.xlsx"
KMZ = ROOT / "ENIGMA_projects&wells_20221215.kmz"
OUT_DIR = ROOT / "coral_import/location_region_updates_20260820"

ORR = "Tennessee (TN), Oak Ridge Reservation (ORR)"
FRC = f"{ORR}, Field Research Center (FRC)"
BCV = f"{ORR}, Bear Creek Valley"
Y12 = f"{ORR}, Y-12 National Security Complex"

AREA_REGION = {
    "Area 1": f"{FRC}, Area 1",
    "Area 2": f"{FRC}, Area 2",
    "Area 3": f"{FRC}, Area 3",
    "Area 4": f"{FRC}, Area 4",
    "Area 5": f"{FRC}, Area 5",
    "Background A": f"{FRC}, Background A",
    "Background B": f"{FRC}, Background B",
    "Background C": f"{FRC}, Background C",
    "Area NT1": f"{BCV}, North Tributary 1 (NT1)",
    "Area NT2": f"{BCV}, North Tributary 2 (NT2)",
}

WASTE_REGIONS = {
    "Oil Landfarm WMA": (
        f"{BCV}, North Tributaries 3-8 (NT3-NT8), "
        "Oil Landfarm Waste Management Area"
    ),
    "Bear Creek Burial Grounds WMA": (
        f"{BCV}, North Tributaries 3-8 (NT3-NT8), "
        "Bear Creek Burial Grounds Waste Management Area"
    ),
    "EMWMF": (
        f"{BCV}, North Tributaries 3-8 (NT3-NT8), "
        "Environmental Management Waste Management Facility (EMWMF) vicinity"
    ),
}

Y12_FUNCTIONS = {
    "Exit Pathway - Traverse C",
    "Exit Pathway - Traverse J",
    "Lysimeter Demo",
    "New Hope Pond",
    "Ravine Disposal Site",
    "Rust Garage Area",
    "S-2 Site",
    "S-3 Site",
    "Y-12 Fuel Station",
    "Y-12 Grid Well C1",
    "Y-12 Grid Well E1",
    "Y-12 Grid Well E3",
    "Y-12 Grid Well F2",
    "Y-12 Grid Well G2",
    "Y-12 Grid Well H2",
    "Y-12 Grid Well H3",
    "Y-12 Grid Well I1",
    "Y-12 Grid Well J-Primary",
    "Y-12 Grid Well J1",
    "Y-12 Grid Well J2",
    "Y-12 Plant Site",
    "Y-12 Salvage Yard",
}


def normalize_name(value: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def clean(value: object) -> str:
    return str(value or "").replace("\xa0", " ").strip()


def load_locations() -> list[dict[str, str]]:
    with LOCATION_TSV.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    assert len(rows) == 596
    assert len({row["id"] for row in rows}) == len(rows)
    assert len({normalize_name(row["name"]) for row in rows}) == len(rows)
    return rows


def load_all_wells() -> tuple[dict[str, str], dict[str, str]]:
    workbook = load_workbook(ALL_WELLS_XLSX, read_only=True, data_only=True)
    sheet = workbook["Wells"]
    rows = sheet.iter_rows(values_only=True)
    header = next(rows)
    index = {clean(value): pos for pos, value in enumerate(header)}
    areas: dict[str, set[str]] = defaultdict(set)
    functions: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        key = normalize_name(row[index["Name"]])
        if not key:
            continue
        area = clean(row[index["Area"]])
        function = clean(row[index["Functional Area"]])
        if area and area != "Not Assigned":
            areas[key].add(area)
        if function:
            functions[key].add(function)

    area_map: dict[str, str] = {}
    function_map: dict[str, str] = {}
    for key, values in areas.items():
        assert len(values) == 1, (key, values)
        area_map[key] = next(iter(values))
    for key, values in functions.items():
        assert len(values) == 1, (key, values)
        function_map[key] = next(iter(values))
    return area_map, function_map


def load_fvn_areas() -> dict[str, str]:
    workbook = load_workbook(FVN_XLSX, read_only=True, data_only=True)
    sheet = workbook["well construction data"]
    rows = sheet.iter_rows(values_only=True)
    next(rows)  # grouped headings
    header = next(rows)
    index = {clean(value): pos for pos, value in enumerate(header)}
    values: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        key = normalize_name(row[index["Column1"]])
        area = clean(row[index["Column3"]])
        if key and area and area != "Not Assigned":
            values[key].add(area)
    result: dict[str, str] = {}
    for key, areas in values.items():
        assert len(areas) == 1, (key, areas)
        result[key] = next(iter(areas))
    return result


def load_area_polygons() -> dict[str, Polygon]:
    wanted = {
        "Area 1",
        "Area 2",
        "Area 3",
        "Area 4",
        "Area 5",
        "Background A",
        "Background B",
        "Background C",
    }
    with zipfile.ZipFile(KMZ) as archive:
        kml_name = next(name for name in archive.namelist() if name.endswith(".kml"))
        root = etree.fromstring(archive.read(kml_name))
    namespace = {"k": "http://www.opengis.net/kml/2.2"}
    polygons: dict[str, Polygon] = {}
    for placemark in root.xpath(".//k:Placemark[k:Polygon]", namespaces=namespace):
        name = placemark.findtext("k:name", namespaces=namespace)
        if name not in wanted:
            continue
        texts = placemark.xpath(
            ".//k:Polygon//k:outerBoundaryIs//k:coordinates/text()",
            namespaces=namespace,
        )
        assert len(texts) == 1, name
        coordinates = [
            (float(token.split(",")[0]), float(token.split(",")[1]))
            for token in texts[0].split()
        ]
        polygon = Polygon(coordinates)
        assert polygon.is_valid, name
        polygons[name] = polygon
    assert set(polygons) == wanted
    return polygons


def polygon_area(row: dict[str, str], polygons: dict[str, Polygon]) -> str | None:
    point = Point(float(row["longitude"]), float(row["latitude"]))
    matches = [name for name, polygon in polygons.items() if polygon.covers(point)]
    assert len(matches) <= 1, (row["name"], matches)
    return matches[0] if matches else None


def y12_function_label(function: str) -> str:
    if function.startswith("Y-12 "):
        return function.removeprefix("Y-12 ")
    return function


def existing_region_fallback(old_region: str) -> str:
    if "Area NT3-NT8" in old_region:
        return f"{BCV}, North Tributaries 3-8 (NT3-NT8)"
    if "Area Y-12 East Secure" in old_region:
        return f"{Y12}, S-2 Site"
    if "Area Y-12 East" in old_region:
        return f"{Y12}, Y-12 East"
    if "Area Y-12 West" in old_region:
        return f"{Y12}, Y-12 West"
    if "Area 3" in old_region:
        return f"{FRC}, Area 3"
    if "Area none" in old_region:
        return ORR
    return re.sub(r", Cluster [0-9]+$", "", old_region)


def choose_region(
    row: dict[str, str],
    all_wells_areas: dict[str, str],
    fvn_areas: dict[str, str],
    functions: dict[str, str],
    polygons: dict[str, Polygon],
) -> tuple[str, str, str]:
    key = normalize_name(row["name"])
    function = functions.get(key, "")

    if function in WASTE_REGIONS:
        return WASTE_REGIONS[function], "All_Wells functional area", function

    area = all_wells_areas.get(key)
    if area in AREA_REGION:
        # GW-101 is explicitly Area 3 in the workbook but falls inside the
        # KMZ Area 4 polygon. Explicit named metadata takes precedence.
        note = "explicit workbook area"
        if row["name"] == "GW-101":
            note += "; KMZ polygon says Area 4"
        return AREA_REGION[area], "All_Wells area", note

    fvn_area = fvn_areas.get(key)
    if fvn_area in AREA_REGION:
        return AREA_REGION[fvn_area], "FvN area", "explicit workbook area"

    mapped_polygon = polygon_area(row, polygons)
    if mapped_polygon:
        return AREA_REGION[mapped_polygon], "KMZ area polygon", mapped_polygon

    if function in {"Exit Pathway - Traverse A", "Exit Pathway - Traverse B", "Exit Pathway - Traverse W"}:
        return (
            f"{BCV}, North Tributaries 3-8 (NT3-NT8), {function}",
            "All_Wells functional area",
            function,
        )

    if function == "Spoil Area I":
        return f"{ORR}, Spoil Area I", "All_Wells functional area", function

    if function in Y12_FUNCTIONS:
        label = y12_function_label(function)
        if function == "S-2 Site":
            return f"{Y12}, {label}", "All_Wells functional area", function
        if "Area Y-12 East" in row["region"]:
            return (
                f"{Y12}, Y-12 East, {label}",
                "All_Wells functional area",
                function,
            )
        if "Area Y-12 West" in row["region"]:
            return (
                f"{Y12}, Y-12 West, {label}",
                "All_Wells functional area",
                function,
            )
        if function == "Lysimeter Demo":
            return (
                f"{Y12}, Y-12 West, {label}",
                "All_Wells functional area and neighboring wells",
                function,
            )
        return f"{Y12}, {label}", "All_Wells functional area", function

    if row["name"] == "EB-271":
        return (
            f"{Y12}, S-3 Site",
            "bug report and source coordinates",
            "S-3 plume borehole; source workbook says Not Assigned",
        )

    return (
        existing_region_fallback(row["region"]),
        "existing SDT_Location classification",
        "normalized hierarchy and removed cluster",
    )


def aql_literal(updates: list[dict[str, str]]) -> str:
    return json.dumps(updates, indent=2, ensure_ascii=False)


def write_outputs(rows: list[dict[str, str]], updates: list[dict[str, str]]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    audit_path = OUT_DIR / "location_region_updates_20260820.tsv"
    with audit_path.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = [
            "id",
            "name",
            "latitude",
            "longitude",
            "old_region",
            "new_region",
            "basis",
            "note",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(updates)

    inline = aql_literal(
        [
            {
                "id": update["id"],
                "name": update["name"],
                "old_region": update["old_region"],
                "new_region": update["new_region"],
                "basis": update["basis"],
            }
            for update in updates
        ]
    )

    preflight = f"""// Read-only preflight. Expected target count: {len(updates)}.
LET updates = {inline}
LET checks = (
  FOR item IN updates
    LET doc = DOCUMENT(CONCAT("SDT_Location/", item.id))
    LET status = doc == null ? "missing" :
      doc.name != item.name ? "name_mismatch" :
      doc.region != item.old_region ? "region_mismatch" : "ready"
    RETURN {{
      id: item.id,
      expected_name: item.name,
      actual_name: doc.name,
      expected_old_region: item.old_region,
      actual_region: doc.region,
      new_region: item.new_region,
      status
    }}
)
RETURN {{
  expected_updates: LENGTH(updates),
  ready: LENGTH(FOR check IN checks FILTER check.status == "ready" RETURN 1),
  blockers: LENGTH(FOR check IN checks FILTER check.status != "ready" RETURN 1),
  problems: (FOR check IN checks FILTER check.status != "ready" RETURN check)
}}
"""
    (OUT_DIR / "01_preflight_sdt_location_regions.aql").write_text(
        preflight, encoding="utf-8"
    )

    apply_query = f"""// Guarded update. Makes zero changes if any preflight check fails.
LET updates = {inline}
LET blockers = LENGTH(
  FOR item IN updates
    LET doc = DOCUMENT(CONCAT("SDT_Location/", item.id))
    FILTER doc == null OR doc.name != item.name OR doc.region != item.old_region
    RETURN 1
)
FILTER blockers == 0
FOR item IN updates
  LET doc = DOCUMENT(CONCAT("SDT_Location/", item.id))
  UPDATE doc WITH {{ region: item.new_region }} IN SDT_Location
  OPTIONS {{ mergeObjects: true, keepNull: false, ignoreRevs: false }}
  RETURN {{
    id: NEW._key,
    name: NEW.name,
    old_region: OLD.region,
    new_region: NEW.region,
    basis: item.basis
  }}
"""
    (OUT_DIR / "02_update_sdt_location_regions.aql").write_text(
        apply_query, encoding="utf-8"
    )

    verify = f"""// Read-only verification after the update.
LET updates = {inline}
LET checks = (
  FOR item IN updates
    LET doc = DOCUMENT(CONCAT("SDT_Location/", item.id))
    RETURN {{
      id: item.id,
      name: item.name,
      expected_region: item.new_region,
      actual_region: doc.region,
      ok: doc != null AND doc.name == item.name AND doc.region == item.new_region
    }}
)
LET forbidden = (
  FOR loc IN SDT_Location
    FILTER CONTAINS(loc.region, "Cluster ")
      OR CONTAINS(loc.region, "Area Background")
      OR CONTAINS(loc.region, "Area none")
      OR CONTAINS(loc.region, ";")
    RETURN {{ id: loc._key, name: loc.name, region: loc.region }}
)
RETURN {{
  expected_updates: LENGTH(updates),
  correct_updates: LENGTH(FOR check IN checks FILTER check.ok RETURN 1),
  incorrect_updates: (FOR check IN checks FILTER !check.ok RETURN check),
  forbidden_region_count: LENGTH(forbidden),
  forbidden_regions: forbidden,
  region_counts: (
    FOR loc IN SDT_Location
      COLLECT region = loc.region WITH COUNT INTO count
      SORT region
      RETURN {{ region, count }}
  )
}}
"""
    (OUT_DIR / "03_verify_sdt_location_regions.aql").write_text(
        verify, encoding="utf-8"
    )

    readme = f"""# SDT_Location region corrections (2026-08-20)

This package contains **{len(updates)} guarded region updates** for the existing
`SDT_Location` collection. It does not create or delete documents and it does
not change coordinates or any field other than `region`.

Run the statements in order:

1. `01_preflight_sdt_location_regions.aql` — read-only. Continue only when
   `blockers` is zero and `ready` is {len(updates)}.
2. `02_update_sdt_location_regions.aql` — updates all {len(updates)} rows. Its
   all-or-nothing guard produces no writes if any name or old-region value has
   drifted since the source export.
3. `03_verify_sdt_location_regions.aql` — read-only. Success is
   `correct_updates = {len(updates)}`, an empty `incorrect_updates` array, and
   `forbidden_region_count = 0`.

`location_region_updates_20260820.tsv` is the human-readable audit table.

## Region convention

Values are broad-to-specific comma-separated names. State and reservation
abbreviations are retained for searchability. Cluster labels are removed.
Examples:

- `Tennessee (TN), Oak Ridge Reservation (ORR), Field Research Center (FRC), Area 3`
- `Tennessee (TN), Oak Ridge Reservation (ORR), Field Research Center (FRC), Background A`
- `Tennessee (TN), Oak Ridge Reservation (ORR), Bear Creek Valley, North Tributary 1 (NT1)`
- `Tennessee (TN), Oak Ridge Reservation (ORR), Bear Creek Valley, North Tributaries 3-8 (NT3-NT8), Oil Landfarm Waste Management Area`
- `Tennessee (TN), Oak Ridge Reservation (ORR), Y-12 National Security Complex, Y-12 East, New Hope Pond`

## Source precedence and caveats

Explicit named areas in `All_Wells_ConstructionData_GoogleEarthTags.xlsx` and
`Oak Ridge well construction data FvN.xlsx` take precedence over coordinate
inference. Remaining FRC points are classified with the Area/Background
polygons in `ENIGMA_projects&wells_20221215.kmz`. Official functional-area
names are retained where they add specificity.

GW-101 is the only conflict between an explicit workbook Area and a KMZ
polygon: the workbook says Area 3 while its coordinates fall just inside the
Area 4 polygon. This package uses the explicit Area 3 assignment. GW-921 and
GW-925 are described as being in the EMWMF vicinity rather than inside the
facility cells. EB-271 is represented as S-3 Site based on the bug report and
its source coordinates; the source workbook itself marks the borehole
`Not Assigned`. Seven TPB wells (`TPB12`, `TPB13`, `TPB14`, `TPB20`, `TPB21`,
`TPB22`, and `TPB23`) remain at the reservation-only value because neither
workbook nor the KMZ assigns them to an Area and their coordinates are well
outside the FRC Area polygons.

Generated from `{LOCATION_TSV.relative_to(ROOT)}` by
`tools/build_location_region_aql.py`.
"""
    (OUT_DIR / "README.md").write_text(readme, encoding="utf-8")


def main() -> None:
    rows = load_locations()
    all_wells_areas, functions = load_all_wells()
    fvn_areas = load_fvn_areas()
    polygons = load_area_polygons()

    updates: list[dict[str, str]] = []
    final_regions: dict[str, str] = {}
    for row in rows:
        new_region, basis, note = choose_region(
            row, all_wells_areas, fvn_areas, functions, polygons
        )
        assert new_region.startswith(ORR), (row["name"], new_region)
        assert "Cluster " not in new_region, (row["name"], new_region)
        assert "Area Background" not in new_region, (row["name"], new_region)
        assert "Area none" not in new_region, (row["name"], new_region)
        assert ";" not in new_region, (row["name"], new_region)
        final_regions[row["name"]] = new_region
        if new_region == row["region"]:
            continue
        updates.append(
            {
                "id": row["id"],
                "name": row["name"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
                "old_region": row["region"],
                "new_region": new_region,
                "basis": basis,
                "note": note,
            }
        )

    assert len({update["id"] for update in updates}) == len(updates)
    assert len(updates) == 589
    assert final_regions["CPT47S"] == f"{FRC}, Area 3"
    assert final_regions["EB-106"] == f"{FRC}, Area 3"
    assert final_regions["GW-101"] == f"{FRC}, Area 3"
    assert final_regions["WS1"] == f"{FRC}, Area 2"
    assert final_regions["WS2"] == f"{FRC}, Background A"
    assert final_regions["PTMW01"] == f"{BCV}, North Tributary 1 (NT1)"
    assert final_regions["FW-600"] == f"{BCV}, North Tributary 2 (NT2)"
    assert final_regions["GW-350"] == f"{Y12}, S-2 Site"
    assert final_regions["GW-921"] == WASTE_REGIONS["EMWMF"]
    assert final_regions["GW-925"] == WASTE_REGIONS["EMWMF"]
    assert {
        name for name, region in final_regions.items() if region == ORR
    } == {"TPB12", "TPB13", "TPB14", "TPB20", "TPB21", "TPB22", "TPB23"}
    write_outputs(rows, updates)

    by_region: dict[str, int] = defaultdict(int)
    for row in rows:
        update = next((item for item in updates if item["id"] == row["id"]), None)
        by_region[update["new_region"] if update else row["region"]] += 1
    print(f"Wrote {len(updates)} guarded updates to {OUT_DIR.relative_to(ROOT)}")
    for region, count in sorted(by_region.items()):
        print(f"{count:3d}\t{region}")


if __name__ == "__main__":
    main()
