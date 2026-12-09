#!/usr/bin/env python3
"""Build the CORAL import package for the inorganic-ion sensitivity data of Carlson et al. 2018.

Source: Supplementary Table file of Carlson HK, Price MN, Callaghan M, et al. "The selective pressures on the
microbial community in a metal-contaminated aquifer", ISME J 13:937-949 (2019; online 2018), doi 10.1038/s41396-018-0328-1
(`coral_import/carlson_2018_ion_sensitivity_source/41396_2018_328_MOESM2_ESM.xlsx`).

* `carlson_isolate_ion_sensitivity_2018` (Table S6): 194 rows (193 arrayed ORFRC isolates; FW305-37 twice) x 17 treatments (single ions, ion
  mixtures and pH at the mean concentrations of groundwater with >5% Rhodanobacter): growth as percent of the
  no-stress controls, and the paper's inhibition call (more than 2 standard deviations below the control mean; not
  derivable from the percentage).
* `carlson_inorganic_ion_ic50_2018` (Tables S5, S3): 80 inorganic compounds x 11 strain/medium conditions
  (FW104-10B01, FW300-N2E2): IC50 with the bounds of its 95% confidence interval. Values outside the tested
  concentration range (">0.005", "<0.0000024") are null with an above/below flag and the tested limit.

Not taken: Table S5 selectivity indices (ratios of the IC50s); Table S6 taxonomy, isolation conditions and source
well (Strain records); Table S1 (100 Well Survey data in CORAL); raw OD600 readings are not in the supplement.

Needs the COMO update `coral_import/ontology_update_20261208_inhibition` (ME:0000529-0000532).

Run with the BERIL venv python (openpyxl):
    python tools/build_carlson_2018_ion_sensitivity_coral_import.py
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "growth_export"))
import build_sso_batch_ab_coral_import as ab  # noqa: E402
import carlson_2018_compounds as cc  # noqa: E402
import export_enigma_growth_coral as gex  # noqa: E402
from growth_media_map_cas import normalize as gnorm  # noqa: E402
from build_sso_batch_ab_coral_import import T, bool_var, brick, comment, ctx, float_var, oterm_value, sval, typed, write_process  # noqa: E402

REPO = ab.REPO
RELEASE = "20261208"
TAG = f"carlson_2018_ion_sensitivity_{RELEASE}"
OUT = REPO / f"coral_import/{TAG}"
EXPORT = REPO / "sync-coral-to-berdl/exports/sync-20261125-134831/coral_export/static_tsv"
STAGED = Path("/tmp/claude-1000/-scratch-jmc-BERDL-ENIGMA-CORAL/e08931f7-7c7d-4424-a1ff-a5f1bad88ee0/scratchpad/stagedval")
SRC = REPO / "coral_import/carlson_2018_ion_sensitivity_source/41396_2018_328_MOESM2_ESM.xlsx"
DOI = "10.1038/s41396-018-0328-1"
GROWTH = REPO / "coral_import/carlson_2018_growth_plates_20261209"
GROWTH_SRC = REPO / "coral_import/carlson_2018_growth_plates_source"
CHEBI = Path("/home/coral/prod/data_import/ontologies/chebi.obo")
CAMPAIGN = "ENIGMA Microbial Isolation Characterization <ENIGMA:0000004>"
PERSON_KEY = "Hans Carlson"
PROTO = "carlson-2018-inorganic-ion-sensitivity"
T.update({"microbial growth": "DA:0000019", "strain": "ME:0000042", "strain ID": "ME:0000044", "condition": "ME:0000006",
          "media name": "ME:0000049", "media addition": "ME:0000052", "optical density": "ME:0000127", "publication": "ME:0000432",
          "CAS registry number": "ME:0000428", "electron acceptor": "ME:0000058", "position": "ME:0000339", "upper": "ME:0000340",
          "lower": "ME:0000341", "confidence": "ME:0000160", "confidence unit": "ME:0000380", "statistic": "ME:0000146",
          "relative growth": "ME:0000529", "growth inhibition": "ME:0000530", "half maximal inhibitory concentration": "ME:0000531",
          "confidence interval bound": "ME:0000532", "molar": "UO:0000062", "millimolar": "UO:0000063",
          "ENIGMA Microbial Isolation Characterization": "ENIGMA:0000004", "Deutschbauer Lab": "ENIGMA:0000058"})

# Table S6 treatment columns, in file order: label as printed, normalized label, pH stated in the label, and for
# single-ion treatments the Table S1 column whose ">5% Rhodanobacter" average is the dose
TREATMENTS = [
    ("U, Mn, Al, Cd, Zn, Co, Ni, pH 4", "U, Mn, Al, Cd, Zn, Co, Ni mixture, pH 4", 4.0, None),
    ("Ca", "Ca", None, "Ca  (mM)"), ("Nitrate", "nitrate", None, "Nitrate (mM)"),
    ("Cr(VI)", "Cr(VI)", None, None), ("Cr(III)", "Cr(III)", None, None),
    ("All other parameters, pH 7", "all other parameters, pH 7", 7.0, None),
    ("ph4", "pH 4", 4.0, None), ("ph5", "pH 5", 5.0, None), ("ph6", "pH 6", 6.0, None),
    ("U", "U", None, "U  (mM)"), ("Mn", "Mn", None, "Mn  (mM)"), ("Al", "Al", None, "Al  (mM)"), ("Cd", "Cd", None, "Cd  (mM)"),
    ("Zn", "Zn", None, "Zn  (mM)"), ("Co", "Co", None, "Co  (mM)"), ("Ni", "Ni", None, "Ni  (mM)"),
    ("U, Mn, Al, Cd, Zn, Co, Ni, pH 7", "U, Mn, Al, Cd, Zn, Co, Ni mixture, pH 7", 7.0, None),
]
# Table S5 condition blocks, in file order: label as printed -> strain, medium, electron acceptor, replicate
CONDITIONS = [
    ("10B01 R2A/aerobic", "FW104-10B01", "R2A", "dioxygen", 1), ("10B01 R2A/nitrate", "FW104-10B01", "R2A", "nitrate", 1),
    ("N2E2 R2A/aerobic", "FW300-N2E2", "R2A", "dioxygen", 1), ("N2E2 LB/aerobic", "FW300-N2E2", "LB", "dioxygen", 1),
    ("N2E2 LB/nitrate", "FW300-N2E2", "LB", "nitrate", 1), ("N2E2 Glucose/aerobic", "FW300-N2E2", "minimal medium, glucose", "dioxygen", 1),
    ("N2E2 Lactate/aerobic", "FW300-N2E2", "minimal medium, lactate", "dioxygen", 1), ("N2E2 LB/aerobic (2)", "FW300-N2E2", "LB", "dioxygen", 2),
    ("N2E2 KB/aerobic", "FW300-N2E2", "King's B", "dioxygen", 1), ("N2E2 Glucose/aerobic (2)", "FW300-N2E2", "minimal medium, glucose", "dioxygen", 2),
    ("N2E2 Glucose/aerobic 0.25xMinerals", "FW300-N2E2", "minimal medium, glucose, 0.25x minerals", "dioxygen", 1),
]


def stage_validator() -> None:
    ab.ONTOLOGIES = STAGED / "names"
    cp = (STAGED / "classpath.txt").read_text().strip()

    def run(json_path):
        proc = subprocess.run(["java", "-Xmx8g", "-cp", cp, "gov.lbl.enigma.app.CheckGenericStaged", str(json_path)], capture_output=True, text=True)
        out = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode == 0 and "Generic is OK!" in out, out
    ab.run_checkgeneric = run


def sheet(wb, prefix: str) -> list[list]:
    ws = [w for w in wb.worksheets if w.title.startswith(prefix)]
    if len(ws) != 1:
        raise ValueError(f"sheet {prefix}: {len(ws)} matches")
    return [list(r) for r in ws[0].iter_rows(values_only=True)]


def fctx(key: str, value: float, unit: str) -> dict:
    return dict(ctx(key, {"scalar_type": "float", "float_value": value}), value_units=ab.term(unit))


def build_screen(wb, strains: set[str]):
    s6 = sheet(wb, "Table S6")
    hdr = [None if c is None else str(c).strip() for c in s6[10]]
    labels = [t[0] for t in TREATMENTS]
    if hdr[0] != "Isolate ID" or hdr[7:24] != labels or hdr[24:41] != labels or s6[9][8] != "% growth relative to control" or s6[9][25] != "Growth inhibition?":
        raise ValueError(f"Table S6 header changed: {hdr}")
    rows = [r for r in s6[11:] if r[0]]
    ids = [str(r[0]).strip() for r in rows]
    seen: Counter = Counter()
    reps = []
    for i in ids:
        seen[i] += 1; reps.append(seen[i])
    dup = sorted(i for i, n in seen.items() if n > 1)
    if len(ids) != 194 or dup != ["FW305-37"] or seen["FW305-37"] != 2 or [i for i in ids if i not in strains]:
        raise ValueError(f"Table S6 isolates: {len(ids)} rows, not in CORAL: {[i for i in ids if i not in strains]}")
    s1 = sheet(wb, "Table S1")
    if s1[4][0] != "Average concentration in wells with >5% Rhodanobacter":
        raise ValueError("Table S1 average row moved")
    avg = {str(c).strip(): v for c, v in zip(s1[3], s1[4]) if c}
    s1cols = {str(c).strip(): str(c) for c in s1[3] if c}
    doses = []
    for _, _, _, col in TREATMENTS:
        key = None if col is None else col.strip()
        if key is not None and key not in s1cols:
            raise ValueError(f"Table S1 column {col!r} missing")
        doses.append(None if key is None else float(avg[key]))
    growth, calls = [], []
    for r in rows:
        for j in range(17):
            g, c = r[7 + j], r[24 + j]
            if not isinstance(g, (int, float)) or c not in ("Yes", "No"):
                raise ValueError(f"{r[0]}: unexpected cell {g!r} / {c!r}")
            growth.append(float(g)); calls.append(c == "Yes")
    dim_strain = {"data_type": ab.term("strain"), "size": len(ids), "typed_values": [
        {"value_type": ab.term("strain ID"), "values": {"scalar_type": "object_ref", "object_refs": ids, "string_values": ids}},
        typed("replicate series", "int", reps, "count unit")]}
    dim_treat = {"data_type": ab.term("condition"), "size": 17, "typed_values": [
        typed("media addition", "string", [t[1] for t in TREATMENTS]),
        float_var("pH", "pH unit", [], [t[2] for t in TREATMENTS]),
        float_var("concentration", "millimolar", [ctx("category", sval("media addition"))], doses)]}
    variables = [
        float_var("relative growth", "percent", [ctx("measurement", oterm_value("optical density")), ctx("relative", sval("no-stress control cultures"))], growth),
        bool_var("growth inhibition", [ctx("method", sval("growth more than 2 standard deviations below the mean of the no-stress control cultures"))], calls),
    ]
    array_context = [
        ctx("ENIGMA campaign", oterm_value("ENIGMA Microbial Isolation Characterization")), ctx("personnel", oterm_value("Deutschbauer Lab")),
        ctx("publication", sval(f"doi:{DOI}")), ctx("media name", sval("R2A, buffered")),
        comment(f"Source: Table S6 ('Arrayed Isolates') of the Supplementary Tables file (41396_2018_328_MOESM2_ESM.xlsx) of Carlson et al., ISME J 2019, "
                f"doi:{DOI}: sensitivity of arrayed Oak Ridge isolates to individual inorganic ions, ion mixtures and pH. The table has 194 rows for 193 "
                "isolates: FW305-37 is listed twice with different results, kept here as replicate series 1 and 2 in table order"),
        comment("Isolates were grown aerobically in buffered R2A with each treatment at the mean concentration observed in 100 Well Survey groundwater "
                "samples with more than 5% Rhodanobacter; growth was read as OD600. 'relative growth' is growth as a percentage of the isolate's no-stress "
                "control cultures (the sheet's column heading; the table title calls it '% inhibition', but values near 100 carry the call 'No'). "
                "'growth inhibition' is the paper's call: growth at least 2 standard deviations below the mean of the positive (no-stress) controls, "
                "so the cut-off differs by isolate and cannot be recomputed from the percentage"),
        comment("Treatments ('media addition') are named as in the table. pH is given only where the table states it. 'concentration' is the dose of the "
                "single-ion treatments Ca, nitrate, U, Mn, Al, Cd, Zn, Co and Ni, taken from the row 'Average concentration in wells with >5% Rhodanobacter' "
                "of the same file's Table S1; it is null for the mixtures and pH treatments (several components), for 'all other parameters', and for "
                "Cr(VI) and Cr(III), for which Table S1 has only total Cr (0.00215 mM)"),
        comment("Not taken from Table S6: RDP taxonomy, GenBank 16S accession, isolation conditions, source well, PTMW02 sequence type and the "
                "contaminated-well flag (properties of the isolates). The OD600 readings behind the percentages are not in the supplement"),
    ]
    b = brick("carlson_isolate_ion_sensitivity_2018",
              "Deutschbauer Lab growth of 193 Oak Ridge isolates under 17 inorganic-ion, ion-mixture and pH treatments at contaminated-groundwater concentrations "
              "(Carlson et al. 2018, Table S6): growth relative to no-stress controls and the inhibition call",
              "microbial growth", array_context, [dim_strain, dim_treat], variables)
    return b, ids, {"inhibited_cells": sum(calls), "cells": len(calls), "growth_min": min(growth), "growth_max": max(growth)}


def parse_cell(v, where: str):
    """-> (value, limit, above, below)"""
    if isinstance(v, (int, float)):
        return float(v), None, False, False
    m = re.fullmatch(r"([<>])\s*([0-9.]+)", str(v).strip()) if v is not None else None
    if not m:
        raise ValueError(f"{where}: unexpected cell {v!r}")
    return None, float(m.group(2)), m.group(1) == ">", m.group(1) == "<"


def cas_ok(c: str) -> bool:
    m = re.fullmatch(r"(\d{2,7})-(\d\d)-(\d)", c)
    if not m:
        return False
    digits = (m.group(1) + m.group(2))[::-1]
    return sum((i + 1) * int(x) for i, x in enumerate(digits)) % 10 == int(m.group(3))


def cas_number(v, name: str, fixes: list[str]):
    """Table S3 CAS number; Excel turned five into date serials (7791-07-3 -> day 2151829) and two carry a zero-padded check digit."""
    if isinstance(v, str) and v.strip() == "synthetic, see methods":
        return None
    if isinstance(v, str) and cas_ok(v.strip()):
        return v.strip()
    if isinstance(v, (int, float)):
        d = dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
        alt = f"{d.year}-{d.month:02d}-{d.day}"
    else:
        m = re.fullmatch(r"(\d+)-(\d\d)-0(\d)", str(v).strip())
        alt = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    if not cas_ok(alt):
        raise ValueError(f"{name}: CAS number {v!r} not recoverable")
    fixes.append(f"{name}: {v} -> {alt}")
    return alt


def build_ic50(wb, strains: set[str]):
    s5, s3 = sheet(wb, "Table S5"), sheet(wb, "Table S3")
    if [str(c).strip() for c in s3[8][:5]] != ["96 Well Plate Position", "Compound", "CAS number", "stock concentration in M", "stock concentration in mM"]:
        raise ValueError("Table S3 header changed")
    cas, fixes = {}, []
    for r in s3[9:]:
        if r[1] and str(r[1]).strip() != "control":
            name = str(r[1]).strip()
            if name in cas:
                raise ValueError(f"Table S3 duplicate compound {name}")
            cas[name] = (cas_number(r[2], name, fixes), str(r[0]).strip(), float(r[3]))
    blocks = [(j, str(c).strip()) for j, c in enumerate(s5[5]) if c is not None and j < 35]
    if [b[1] for b in blocks] != [c[0] for c in CONDITIONS] or [b[0] for b in blocks] != list(range(2, 35, 3)):
        raise ValueError(f"Table S5 condition blocks changed: {blocks}")
    if [str(c).strip() for c in s5[6][:5]] != ["Inorganic ion parameter", "Compound", "IC50", "95% CI lower", "95% CI upper"]:
        raise ValueError("Table S5 header changed")
    for c in CONDITIONS:
        if c[1] not in strains:
            raise ValueError(f"no Strain {c[1]}")
    rows = [r for r in s5[7:] if r[1]]
    names = [str(r[1]).strip() for r in rows]
    if len(names) != 80 or set(names) != set(cas):
        raise ValueError("Table S5 compounds do not match Table S3")
    params = [None if r[0] is None else str(r[0]).strip() for r in rows]   # blank where the compound is not a field-survey parameter
    cols = {k: [] for k in ("v", "lim", "above", "below", "lo", "lo_lim", "lo_above", "lo_below", "hi", "hi_lim", "hi_above", "hi_below")}
    stats = Counter()
    for r in rows:
        for j, label in blocks:
            for off, pre in ((0, ""), (1, "lo_"), (2, "hi_")):
                v, lim, a, b = parse_cell(r[j + off], f"{r[1]} / {label}")
                key = "v" if pre == "" else pre[:-1]
                cols[key].append(v); cols[(pre + "lim") if pre else "lim"].append(lim)
                cols[(pre + "above") if pre else "above"].append(a); cols[(pre + "below") if pre else "below"].append(b)
                stats[("IC50", "lower", "upper")[off] + (" above" if a else " below" if b else " value")] += 1
    terms = cc.map_compounds(names, cc.table_s3_cas(SRC), gex.load_simple_mapping(GROWTH_SRC / "media_mixes_compounds_simple_chebi_edited.tsv"), gnorm, CHEBI)
    for n, (tid, _, _) in terms.items():
        if tid not in ab.NAMES:
            raise ValueError(f"{n}: term {tid} not in the staged ontologies")
        if cc.table_s3_cas(SRC)[cc.key(n)] != cas[n][0]:
            raise ValueError(f"{n}: CAS mismatch between readers")
    dim_cmp = {"data_type": ab.term("molecule"), "size": 80, "typed_values": [
        typed("media addition", "string", names),
        {"value_type": ab.term("molecule from list"), "values": {"scalar_type": "oterm_ref", "oterm_refs": [terms[n][0] for n in names],
                                                                  "string_values": [ab.NAMES[terms[n][0]] for n in names]}},
        typed("CAS registry number", "string", [cas[n][0] for n in names]),
        typed("category", "string", params, None, [ctx("category", sval("ORFRC field survey parameter"))]),
        float_var("concentration", "molar", [ctx("category", sval("stock solution"))], [cas[n][2] for n in names])]}
    dim_cond = {"data_type": ab.term("condition"), "size": 11, "typed_values": [
        {"value_type": ab.term("strain ID"), "values": {"scalar_type": "object_ref", "object_refs": [c[1] for c in CONDITIONS], "string_values": [c[1] for c in CONDITIONS]}},
        typed("media name", "string", [c[2] for c in CONDITIONS]),
        {"value_type": ab.term("electron acceptor"), "values": {"scalar_type": "oterm_ref", "oterm_refs": [T[c[3]] for c in CONDITIONS], "string_values": [ab.NAMES[T[c[3]]] for c in CONDITIONS]}},
        typed("replicate series", "int", [c[4] for c in CONDITIONS], "count unit")]}
    ic50 = oterm_value("half maximal inhibitory concentration")
    rng = ctx("relative", sval("tested concentration range"))
    variables = [
        float_var("half maximal inhibitory concentration", "molar", [], cols["v"]),
        float_var("concentration", "molar", [ctx("category", sval("tested concentration limit")), ctx("measurement", ic50)], cols["lim"]),
        bool_var("above", [ctx("measurement", ic50), rng], cols["above"]),
        bool_var("below", [ctx("measurement", ic50), rng], cols["below"]),
    ]
    for pos, pre in (("lower", "lo"), ("upper", "hi")):
        bound = [ctx("measurement", ic50), ctx("position", oterm_value(pos)), fctx("confidence", 0.95, "confidence unit")]
        flag = [ctx("measurement", ic50), ctx("statistic", oterm_value("confidence interval bound")), ctx("position", oterm_value(pos)), rng]
        variables += [
            float_var("confidence interval bound", "molar", bound, cols[pre]),
            float_var("concentration", "molar", [ctx("category", sval("tested concentration limit")), ctx("measurement", ic50),
                                                 ctx("statistic", oterm_value("confidence interval bound")), ctx("position", oterm_value(pos))], cols[pre + "_lim"]),
            bool_var("above", flag, cols[pre + "_above"]),
            bool_var("below", flag, cols[pre + "_below"]),
        ]
    array_context = [
        ctx("ENIGMA campaign", oterm_value("ENIGMA Microbial Isolation Characterization")), ctx("personnel", oterm_value("Deutschbauer Lab")),
        ctx("publication", sval(f"doi:{DOI}")),
        comment(f"Source: Table S5 ('IC50s') and Table S3 ('80 Inorganic Ion Array') of the Supplementary Tables file (41396_2018_328_MOESM2_ESM.xlsx) of "
                f"Carlson et al., ISME J 2019, doi:{DOI}: IC50 of 80 inorganic compounds for Rhodanobacter sp. FW104-10B01 and Pseudomonas fluorescens "
                "FW300-N2E2 under 11 growth conditions"),
        comment("IC50 is the concentration (M) that inhibits growth (OD600) by 50% relative to cultures without the compound, from dose-response fits; "
                "the confidence interval bounds are the lower and upper bounds of the 95% confidence interval of the fit. Per the methods, the 24-h time "
                "point was used for most dose-response analyses and 48 h for comparisons between FW300-N2E2 and FW104-10B01; the table does not say which "
                "applies to each column"),
        comment("Where the table prints a limit instead of a number ('>0.005', '<0.0000024': the estimate lies outside the tested concentration range), "
                "the value is null, 'above' or 'below' is true, and the printed limit is in 'concentration, category = tested concentration limit'; this is "
                "done separately for the IC50 and for each bound"),
        comment("Conditions: strain; medium (R2A, LB, King's B, or the chemically defined minimal medium of the same file's Table S4 with glucose or "
                "lactate; '0.25x minerals' as labelled); electron acceptor dioxygen for the table's 'aerobic' and nitrate for its 'nitrate' (anaerobic, "
                "nitrate-respiring) columns; replicate series 2 for the columns the table labels '(2)'. Compounds ('media addition') are named as in the "
                "table, each with its ontology term ('molecule from list': the ChEBI term, or a COMO 'molecules not in ChEBI' term for the metal-NTA "
                "complexes, four hydrates and twelve compounds ChEBI lacks; the same terms as on the growth-curve bricks) and with the CAS number and "
                "stock concentration of Table S3; 'ORFRC field survey parameter' is the table's first column and is "
                "given only for the compound listed against a parameter measured in the field survey"),
        comment("CAS numbers are those of Table S3, null for the eight metal-NTA complexes ('synthetic, see methods'). Seven were restored from "
                "spreadsheet damage and verified with the CAS check digit (five had been converted to dates, two had a zero-padded check digit): "
                + "; ".join(fixes)),
        comment("Not taken: the selectivity indices of Table S5 (ratios of these IC50s with a non-overlap test). The dose-response OD600 readings are not "
                "in the supplement; the plates found in the Arkin and Deutschbauer lab growth curve database are the <upload date>_<strain>_IonArray_<plate> "
                "bricks, which are the inputs of this brick's Computation process. Each of those bricks names its Table S5 column and how firmly it "
                "was paired; the lactate and both glucose pairings are probable, and the two nitrate pairings are not confirmed by the curves"),
    ]
    b = brick("carlson_inorganic_ion_ic50_2018",
              "Deutschbauer Lab IC50s of 80 inorganic compounds for Rhodanobacter sp. FW104-10B01 and Pseudomonas fluorescens FW300-N2E2 under 11 growth "
              "conditions, with 95% confidence interval bounds (Carlson et al. 2018, Table S5)",
              "microbial growth", array_context, [dim_cmp, dim_cond], variables)
    return b, dict(sorted(stats.items())), sum(1 for p in params if p), fixes


def main() -> None:
    stage_validator()
    hc = None
    for blk in (STAGED / "names/enigma_specific_ontology.obo").read_text().split("[Term]"):
        if re.search(r"^name: Hans Carlson$", blk, re.M):
            hc = re.search(r"^id: (\S+)", blk, re.M).group(1)
    if not hc:
        raise ValueError("no person term for Hans Carlson")
    T[PERSON_KEY] = hc
    T.setdefault("nitrate", "CHEBI:17632"); T.setdefault("dioxygen", "CHEBI:15379")
    ab.load_ontology_names()
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    ab.OUT = OUT
    ab.JSON_OUT, ab.STATIC_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT = (OUT / d for d in ("json", "static", "process", "check", "reports"))
    for d in (ab.JSON_OUT, ab.STATIC_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT):
        d.mkdir(parents=True)
    with (EXPORT / "Strain.tsv").open() as h:
        strains = {r["name"] for r in csv.DictReader(h, delimiter="\t")}
    with (EXPORT / "Protocol.tsv").open() as h:
        if PROTO in {r["name"] for r in csv.DictReader(h, delimiter="\t")}:
            raise ValueError("protocol exists")
    wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
    screen, ids, screen_stats = build_screen(wb, strains)
    ic50, ic_stats, n_params, cas_fixes = build_ic50(wb, strains)
    paths = [ab.write_brick(screen), ab.write_brick(ic50)]
    with (ab.STATIC_OUT / f"Protocol_additions_{TAG}.tsv").open("w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=["name", "description", "link"], delimiter="\t", lineterminator="\n"); w.writeheader()
        w.writerow({"name": PROTO, "link": f"https://doi.org/{DOI}", "description":
                    "High-throughput inorganic-ion growth inhibition assays of Carlson et al., ISME J 13:937-949 (2019). Dose-response: an array of 80 "
                    "inorganic compounds (Table S3) was serially diluted in 384-well microplates; cultures were added in 2x medium to a final OD600 of 0.02 "
                    "in 80 uL; aerobic plates were sealed with gas-permeable seals and shaken at 700 rpm at 30 C, anaerobic (nitrate-respiring) plates were "
                    "sealed and grown without shaking in an anaerobic chamber (10% CO2, 5% H2, 85% N2). Growth was read as OD600 on a Tecan M1000 Pro; IC50s "
                    "and 95% confidence intervals come from dose-response fits, at 24 h for most analyses and 48 h for comparisons of FW300-N2E2 with "
                    "FW104-10B01. Isolate screen: arrayed isolates were grown overnight in R2A, pelleted and resuspended at OD600 0.01-0.06 in buffered R2A "
                    "(30 mM pH buffers for the pH profiles) with inorganic ions at the mean concentrations of groundwater samples with more than 5% "
                    "Rhodanobacter; an isolate was scored as inhibited when growth was at least 2 standard deviations below the mean of the no-stress "
                    "control cultures."})
    person = f"{PERSON_KEY} <{hc}>"
    with (GROWTH / "reports/plate_manifest.tsv").open() as h:
        growth = list(csv.DictReader(h, delimiter="\t"))
    inputs = [g["brick"] for g in growth if not g["table_s5_column"].startswith("none")]
    if len(growth) != 72 or len(inputs) != 66:
        raise ValueError(f"growth package: {len(growth)} bricks, {len(inputs)} inputs")
    procs = []
    p1 = ab.PROCESS_OUT / f"process_assay_growth_carlson_2018_isolate_screen_{RELEASE}.tsv"
    write_process(p1, [{"process": "Assay Growth <PROCESS:0000006>", "person": person, "campaign": CAMPAIGN, "protocol": PROTO, "date_start": "", "date_end": "",
                        "input_objects": ", ".join(f"Strain: {s}" for s in sorted(set(ids))), "output_objects": f"Generic: {screen['name']}"}])
    p2 = ab.PROCESS_OUT / f"process_computation_carlson_2018_ic50_{RELEASE}.tsv"
    write_process(p2, [{"process": "Computation <PROCESS:0000036>", "person": person, "campaign": CAMPAIGN, "protocol": PROTO, "date_start": "", "date_end": "",
                        "input_objects": ", ".join(f"Generic: {b}" for b in inputs), "output_objects": f"Generic: {ic50['name']}"}])
    procs = [("Assay Growth", p1), ("Computation", p2)]
    files = [f"static/Protocol_additions_{TAG}.tsv"] + [f"json/{p.name}" for p in paths] + [f"process/{p.name}" for _, p in procs]
    (OUT / "files_to_import.txt").write_text("\n".join(files) + "\n")
    gproc = [l.strip() for l in (GROWTH / "import_to_coral.py").read_text().splitlines() if l.startswith("toolx.")]
    (OUT / "import_all_to_coral.py").write_text("\n".join([
        "# Run on the CORAL hub after installing ontology_update_20261208_inhibition and ontology_update_20261209_compounds (toolx.upload_ontologies())",
        "# and copying every file in files_to_import.txt of BOTH packages (this one and carlson_2018_growth_plates_20261209) to",
        "# /home/coral/prod/data_import/data/ on coral-enigma. Order: protocol; growth-curve bricks and their processes; the paper's bricks; processes.",
        f"toolx.update_core('Protocol_additions_{TAG}.tsv', 'Protocol')"] + gproc + [f"toolx.upload_brick('{p.name}')" for p in paths]
        + [f"toolx.upload_process('{kind}', '{p.name}')" for kind, p in procs] + [""]))
    summary = {"release": RELEASE, "isolate_rows": len(ids), "isolates": len(set(ids)), "treatments": len(TREATMENTS), "screen": screen_stats, "compounds": 80, "conditions": len(CONDITIONS),
               "ic50_cells": ic_stats, "compounds_with_field_parameter": n_params, "cas_numbers_restored": cas_fixes,
               "hashes": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in files}}
    (ab.REPORT_OUT / "build_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (OUT / "README.md").write_text(f"""# CORAL import package: Carlson et al. 2018 inorganic-ion sensitivity ({RELEASE})

Built by `tools/build_carlson_2018_ion_sensitivity_coral_import.py` from the paper's Supplementary Tables file
(`coral_import/carlson_2018_ion_sensitivity_source/`, doi:{DOI}). Needs the COMO update
`coral_import/ontology_update_20261208_inhibition` (relative growth ME:0000529, growth inhibition ME:0000530, half maximal
inhibitory concentration ME:0000531, confidence interval bound ME:0000532) and `coral_import/ontology_update_20261209_compounds`
(24 compound terms) installed and reloaded first.

| Brick | Shape | Variables |
| --- | --- | --- |
| carlson_isolate_ion_sensitivity_2018 | 194 rows (193 isolates; FW305-37 twice) x 17 treatments | relative growth (percent of no-stress controls), growth inhibition call |
| carlson_inorganic_ion_ic50_2018 | 80 compounds x 11 conditions | IC50 (M) and lower/upper 95% confidence interval bounds, each with tested limit and above/below flags |

Protocol `{PROTO}`. Processes ({person}, {CAMPAIGN}; no dates: the paper gives none): Assay Growth, 193 strains -> isolate-screen brick;
Computation, 66 growth-curve bricks of `coral_import/carlson_2018_growth_plates_20261209` -> IC50 brick. Load with `import_all_to_coral.py`.
Isolate screen: {screen_stats['inhibited_cells']} of {screen_stats['cells']} cells called inhibited; relative growth {screen_stats['growth_min']:.1f} to {screen_stats['growth_max']:.1f} percent.
IC50 table cells: {json.dumps(ic_stats)}; {n_params} of 80 compounds carry a field-survey parameter.\nCAS numbers restored from spreadsheet damage (check digit verified): {'; '.join(cas_fixes)}.
""")
    print(json.dumps({k: v for k, v in summary.items() if k != "hashes"}, indent=1))


if __name__ == "__main__":
    main()
