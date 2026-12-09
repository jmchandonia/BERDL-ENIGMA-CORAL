#!/usr/bin/env python3
"""Build the CORAL import package for the growth curves behind Carlson et al. 2018 Table S5 (IC50s).

Source: the Arkin and Deutschbauer lab growth curve database (http://mprice.dev.microbesonline.org/curves/), the
paper's "in-house growth curve database": 72 plates of the 80-inorganic-ion array (384 wells, 80 compounds x 4
concentrations per plate, six plates = 12 two-fold concentrations per run) for Pseudomonas fluorescens FW300-N2E2 and
Rhodanobacter sp. FW104-10B01, downloaded 2026-12-08/09 as `plate_table.pl` tables with the `plate_overview.pl`
metadata (`coral_import/carlson_2018_growth_plates_source/`). Plate sets were paired with Table S5 columns by strain,
medium and atmosphere and checked by re-estimating IC50s from the curves (see README).

Bricks follow the existing high-throughput growth bricks (`tools/growth_export/export_enigma_growth_coral.py`, the
exporter behind the 303 RELOADS/HT bricks): one brick per plate, time series x microplate well, optical density;
wells carry strain, medium (name and Condition), the added compound (a ChEBI term, or a COMO "molecules not in
ChEBI" term), its concentration and a replicate number.

Run with the BERIL venv python and Java 21 on PATH:
    PATH=/usr/lib/jvm/java-21-openjdk-amd64/bin:$PATH python tools/build_carlson_2018_growth_plates_coral_import.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "growth_export"))
import export_enigma_growth_coral as ex  # noqa: E402
from growth_media_map_cas import normalize  # noqa: E402
sys.path.insert(0, str(HERE))
import carlson_2018_compounds as cc  # noqa: E402

REPO = HERE.parent
RELEASE = "20261209"
TAG = f"carlson_2018_growth_plates_{RELEASE}"
OUT = REPO / f"coral_import/{TAG}"
SRC = REPO / "coral_import/carlson_2018_growth_plates_source"
PAPER_XLSX = REPO / "coral_import/carlson_2018_ion_sensitivity_source/41396_2018_328_MOESM2_ESM.xlsx"
EXPORT = REPO / "sync-coral-to-berdl/exports/sync-20261125-134831/coral_export/static_tsv"
STAGED = Path("/tmp/claude-1000/-scratch-jmc-BERDL-ENIGMA-CORAL/e08931f7-7c7d-4424-a1ff-a5f1bad88ee0/scratchpad/stagedval")
CHEBI = Path("/home/coral/prod/data_import/ontologies/chebi.obo")
DOI = "10.1038/s41396-018-0328-1"
CAMPAIGN = "ENIGMA Microbial Isolation Characterization <ENIGMA:0000004>"
PERSON = "Hans Carlson <ENIGMA:0000060>"
PROTO = "carlson-2018-inorganic-ion-sensitivity"
LINK = "http://mprice.dev.microbesonline.org/cgi-bin/Fitness/plate_overview.pl?growth_plate={}"
STRAINS = {"pseudo6_N2E2": "FW300-N2E2", "rhododanobacter_10B1": "FW104-10B01"}   # database label -> CORAL Strain
# plate set -> (Table S5 column(s), how the pairing was established)
SETS = [
    (range(1436, 1442), "N2E2 LB/aerobic", "IC50s re-estimated from these curves agree with the column (about 15%); the two LB runs fit both LB columns equally and are assigned by run date, the table's columns being in upload order"),
    (range(1454, 1460), "N2E2 LB/nitrate", "paired by strain, medium, atmosphere and run date; re-estimated IC50s differ about twofold, so the pairing is not confirmed by the curves"),
    (range(1442, 1448), "N2E2 Glucose/aerobic (probable)", "database medium RCH2_defined_glucose_YE; best-fitting glucose run for this column (re-estimated IC50s within about 45%) and uploaded with the LB, LB/nitrate and lactate runs that precede and follow it in the table"),
    (range(1448, 1454), "N2E2 Lactate/aerobic (probable)", "database medium RCH2_defined_YE; the best-fitting run for this column (re-estimated IC50s within about 27%) and uploaded with the LB, LB/nitrate and glucose runs; the database does not name the carbon source"),
    (range(1490, 1496), "N2E2 LB/aerobic (2)", "IC50s re-estimated from these curves agree with the column (about 15%); assigned to the second LB column by run date (uploaded with the KB run)"),
    (range(1496, 1502), "N2E2 KB/aerobic", "IC50s re-estimated from these curves agree with the column (about 20%)"),
    (list(range(1568, 1574)) + [1579], "N2E2 Glucose/aerobic (2) (probable)", "paired by strain, medium and run date (uploaded with the 0.25x-minerals run); re-estimated IC50s within about 70%"),
    (range(1574, 1579), "N2E2 Glucose/aerobic 0.25xMinerals", "IC50s re-estimated from these curves agree with the column (about 35%)"),
    (range(1774, 1780), "N2E2 R2A/aerobic", "IC50s re-estimated from these curves agree with the column (about 12%)"),
    (range(1786, 1792), "10B01 R2A/aerobic", "IC50s re-estimated from these curves at the final reading (about 115 h) agree with the column (about 20%)"),
    (range(1822, 1828), "none: repeat of the 10B01 R2A/aerobic run (November 2017)", "same strain and medium as the tabulated run; the October run (plates 1786-1791) fits the column better, so this run is not an input of the IC50 brick"),
    (range(1828, 1834), "10B01 R2A/nitrate", "paired by strain, medium and atmosphere only; re-estimated IC50s differ about threefold, so the pairing is not confirmed by the curves"),
]


def ex_names() -> dict[str, str]:
    """term id -> name for ChEBI and the staged COMO."""
    out = {}
    for f in (CHEBI, STAGED / "names/context_measurement_ontology.obo"):
        cur = None
        with open(f, errors="ignore") as h:
            for line in h:
                if line.startswith("id: "):
                    cur = line[4:].strip()
                elif cur and line.startswith("name: "):
                    out[cur] = line[6:].strip(); cur = None
    return out


def run_check(path: Path) -> tuple[bool, str]:
    cp = (STAGED / "classpath.txt").read_text().strip()
    proc = subprocess.run(["java", "-Xmx8g", "-cp", cp, "gov.lbl.enigma.app.CheckGenericStaged", str(path)], capture_output=True, text=True)
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0 and "Generic is OK!" in out, out


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    for d in ("json", "static", "process", "check", "reports"):
        (OUT / d).mkdir(parents=True)
    with (EXPORT / "Strain.tsv").open() as h:
        strains = {r["name"] for r in csv.DictReader(h, delimiter="\t")}
    with (EXPORT / "Condition.tsv").open() as h:
        conditions = {r["name"] for r in csv.DictReader(h, delimiter="\t")}
    with (EXPORT.parents[1] / "berdl_upload/data/ddt_ndarray.tsv").open() as h:
        existing_bricks = {r["ddt_ndarray_name"] for r in csv.DictReader(h, delimiter="\t")}
    for s in STRAINS.values():
        if s not in strains:
            raise ValueError(f"no Strain {s}")
    meta = {int(r["plate"]): r for r in csv.DictReader((SRC / "plate_metadata.tsv").open(), delimiter="\t")}
    plates = [(p, col, how) for ids, col, how in SETS for p in ids]
    if len(plates) != 72 or len({p for p, _, _ in plates}) != 72:
        raise ValueError("expected 72 distinct plates")

    # ---- compound mapping: exporter's existing ChEBI table first, then CAS number -> CORAL's ChEBI, else Condition
    ex.UNIT_MAP["vol%"] = {"term_name": "volume percentage", "oterm_ref": "UO:0000165", "oterm_name": "volume percentage"}
    simple = ex.load_simple_mapping(SRC / "media_mixes_compounds_simple_chebi_edited.tsv")
    cas = cc.table_s3_cas(PAPER_XLSX)
    compounds: Counter = Counter()
    tables = {}
    for p, _, _ in plates:
        rows, times = ex.parse_plate(SRC / f"plates/plate_{p}.tsv")
        tables[p] = (rows, times)
        for r in rows:
            c = (r.get("Condition_1") or "").strip()
            if c:
                compounds[c] += 1
            if (r.get("Condition_2") or "").strip() or (r.get("Condition_3") or "").strip():
                raise ValueError(f"plate {p}: unexpected second addition")
    missing_cas = [c for c in compounds if cc.key(c) not in cas]
    if missing_cas:
        raise ValueError(f"compounds not in Table S3: {missing_cas}")
    terms = cc.map_compounds(sorted(compounds, key=str.lower), cas, dict(simple), normalize, CHEBI)
    names = ex_names()
    mapping_rows = []
    for c, (tid, tname, basis) in terms.items():
        if names.get(tid) is None:
            raise ValueError(f"{c}: term {tid} not in the staged ontologies")
        simple[normalize(c)] = (tid, tname)
        mapping_rows.append([c, cas[cc.key(c)] or "", tid, names[tid], basis, compounds[c]])
    with (OUT / "reports/compound_mapping.tsv").open("w", newline="") as h:
        w = csv.writer(h, delimiter="\t", lineterminator="\n")
        w.writerow(["compound", "cas", "term_id", "term_name", "basis", "wells"]); w.writerows(mapping_rows)

    # ---- bricks
    ex.JSON_DIR = OUT / "json"
    built, proc_rows = [], []
    for p, col, how in plates:
        rows, times = tables[p]
        m = meta[p]
        labels = {r["Background"] for r in rows}
        media = {r["Media"] for r in rows}
        if len(labels) != 1 or len(media) != 1 or len(rows) != 384 or m["date_kind"] != "uploaded" or m["temperature_min"] != m["temperature_max"]:
            raise ValueError(f"plate {p}: unexpected layout {labels} {media} {len(rows)}")
        strain = STRAINS[labels.pop()]
        medium = media.pop()
        if medium not in conditions:
            raise ValueError(f"plate {p}: no Condition for medium {medium}")
        for r in rows:
            if any((r.get(t) or "").strip() == "" for t in times):
                raise ValueError(f"plate {p} well {r['Well']}: missing reading")
        base = f"{m['date'].replace('-', '')}_{strain}_IonArray_{p}"
        name = f"{base}.ndarray"
        if name in existing_bricks:
            raise ValueError(f"{name} exists")
        smid = sorted({r["strainMutantId"] for r in rows})
        comments = [f"Deutschbauer Lab strainMutantID is {', '.join(smid)}", f"Deutschbauer Lab plate ID is {p}",
                    f"Growth curves of the 80-inorganic-ion array of Carlson et al., ISME J 2019 (doi:{DOI}), from the Arkin and Deutschbauer lab growth curve "
                    f"database. Corresponds to Table S5 column: {col}; {how}. The fitted IC50s are in carlson_inorganic_ion_ic50_2018",
                    "The date is the day the plate was uploaded to the growth curve database; the run date is not recorded. Each run is six plates that "
                    "together give 12 two-fold concentrations of each compound; wells with dimethyl sulfoxide are the no-inhibitor controls and wells with "
                    "chloramphenicol the no-growth controls. Concentrations are as recorded in the database"]
        obj = ex.build_json(rows=rows, time_columns=times, name=name,
                            description=f"Deutschbauer Lab growth curves, 80-inorganic-ion array, {strain} in {medium}"
                                        f"{' (anaerobic)' if m['anaerobic'] == 'Yes' else ''}, growth curve database plate {p} (Carlson et al. 2018)",
                            instrument=m["instrument"], iso_date=m["date"], anaerobic=1 if m["anaerobic"] == "Yes" else 0, canonical_strain=strain,
                            aliases=dict(STRAINS), simple_mapping=simple, complex_terms=set(), temperature=m["temperature_min"],
                            array_comments=comments, array_link=LINK.format(p))
        obj["array_context"].append({"value_type": {"term_name": "publication", "oterm_ref": "ME:0000432", "oterm_name": "publication"},
                                     "value": {"scalar_type": "string", "string_value": f"doi:{DOI}"}})
        tvs = obj["dim_context"][1]["typed_values"]      # every compound has a term: drop the exporter's all-null Condition link for additions
        obj["dim_context"][1]["typed_values"] = [tv for tv in tvs if not (tv["values"]["scalar_type"] == "object_ref" and all(v is None for v in tv["values"]["object_refs"]))]
        mol = [tv for tv in obj["dim_context"][1]["typed_values"] if tv["value_type"]["oterm_ref"] == "ME:0000381"]
        if len(mol) != 1 or any(v is None for v in mol[0]["values"]["oterm_refs"]):
            raise ValueError(f"plate {p}: compound without a term")
        refs = obj["dim_context"][1]["typed_values"][1]["values"]["object_refs"]
        if set(refs) != {strain}:
            raise ValueError(f"plate {p}: strain refs {set(refs)}")
        path = OUT / "json" / f"generic_growth_{base}.json"
        path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
        ok, out = run_check(path)
        (OUT / "check" / (path.name + ".check")).write_text(out)
        if not ok:
            raise RuntimeError(f"CheckGeneric failed for {path}:\n{out[-2000:]}")
        built.append((p, name, path.name, strain, medium, m["date"], m["anaerobic"], len(times), col))
        proc_rows.append({"process": "Assay Growth <PROCESS:0000006>", "person": PERSON, "campaign": CAMPAIGN, "protocol": PROTO, "date_start": "", "date_end": "",
                          "input_objects": f"Strain: {strain}", "output_objects": f"Generic: {name}"})
    print(f"built {len(built)} bricks, CheckGeneric OK", flush=True)

    proc = OUT / f"process/process_assay_growth_carlson_2018_growth_plates_{RELEASE}.tsv"
    with proc.open("w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(proc_rows[0]), delimiter="\t", lineterminator="\n"); w.writeheader(); w.writerows(proc_rows)
    with (OUT / "reports/plate_manifest.tsv").open("w", newline="") as h:
        w = csv.writer(h, delimiter="\t", lineterminator="\n")
        w.writerow(["plate", "brick", "json_file", "strain", "medium", "upload_date", "anaerobic", "timepoints", "table_s5_column"]); w.writerows(built)
    files = [f"json/{b[2]}" for b in built] + [f"process/{proc.name}"]
    (OUT / "files_to_import.txt").write_text("\n".join(files) + "\n")
    (OUT / "import_to_coral.py").write_text("\n".join([
        "# Do not run alone: coral_import/carlson_2018_ion_sensitivity_20261208/import_all_to_coral.py loads the protocol, these bricks and",
        "# processes, then the paper's bricks, in the right order.",
        ] + [f"toolx.upload_brick('{b[2]}')" for b in built]
        + [f"toolx.upload_process('Assay Growth', '{proc.name}')", ""]))
    n_chebi = sum(1 for r in mapping_rows if r[2].startswith("CHEBI:"))
    summary = {"release": RELEASE, "bricks": len(built), "compounds": len(mapping_rows), "compounds_as_chebi": n_chebi,
               "compounds_as_como": len(mapping_rows) - n_chebi,
               "hashes": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in files}}
    (OUT / "reports/build_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    sets = "\n".join(f"| {min(ids)}-{max(ids)} ({len(list(ids))}) | {col} | {how} |" for ids, col, how in SETS)
    (OUT / "README.md").write_text(f"""# CORAL import package: growth curves behind Carlson et al. 2018 Table S5 ({RELEASE})

Built by `tools/build_carlson_2018_growth_plates_coral_import.py` from 72 plates of the Arkin and Deutschbauer lab growth
curve database (`coral_import/carlson_2018_growth_plates_source/`). Needs the COMO updates
`ontology_update_20261208_inhibition` and `ontology_update_20261209_compounds`; loaded by
`coral_import/carlson_2018_ion_sensitivity_20261208/import_all_to_coral.py` (protocol `{PROTO}` first).

72 bricks `<upload date>_<strain>_IonArray_<plate>.ndarray`, each [time points, 384 wells] of optical density, in the format of
the existing high-throughput growth bricks. Every compound has an ontology term: {n_chebi} ChEBI, {len(mapping_rows) - n_chebi}
COMO "molecules not in ChEBI" (`reports/compound_mapping.tsv`). One Assay Growth process per brick ({PERSON}, {CAMPAIGN}; no dates).

| Plates | Table S5 column | Basis of the pairing |
| --- | --- | --- |
{sets}

Not included: the raw readings of the Table S6 isolate screen (not found in the database); array runs in media the paper does
not tabulate (plates 1460-1471, 1580-1585), the 2016 pilot runs (1326-1382), the Rhodanobacter MT42 run (1792-1797) and the
arrayed-isolate Al/Ca/Mn dose plates (1614-1637).
""")
    print(json.dumps({k: v for k, v in summary.items() if k != "hashes"}, indent=1))


if __name__ == "__main__":
    main()
