#!/usr/bin/env python3
"""27 Well Survey stable isotopes (Stahl Lab): replacement for stahl_stable_isotope_27ws (Brick0000078).

Source: ENIGMA team Google Drive, 2019_Summer/Fall_27-Well Survey/Stahl - isotopes/Isotopes/
2020_1215_Stahl_Hunt_Wankel_Bowman_UW_WHIO_UCD_Isotopesanalyses_v3.xlsx, sheet `Total data` (the folder's README
names it as the curated table): 108 samples = 27 wells x 4 sampling days.

Why a replacement and not an addition. Brick0000078 (loaded 2021-04-28 from the March 2020 v1 workbook) is wrong
in two ways, shown by matching its values to v1: every row holds the values of the sample one row earlier in the
sheet (DP13-D43 holds DP13-D36's values, ED04-D36 holds DP13-D60's, ...; DP13-D36 is absent), and six of its
eight variables hold another column (its nitrate d15N and d18O are the water d18O and d2H, its water d2H and d18O
are the nitrate d18O and d15N, its nitrite concentration and d18O are exchanged). It has no nitrous oxide data.

Nothing is loaded by this script; it writes coral_import/stahl_isotopes_27ws_20261223 for review.
"""
from __future__ import annotations
import csv, sys
from pathlib import Path
import openpyxl

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import build_sso_batch_ab_coral_import as ab          # noqa: E402
import build_sso_oneoff_16s_coral_import as oo        # noqa: E402
from build_sso_batch_ab_coral_import import comment, ctx, sval, term, oterm_value, typed, float_var, bool_var, sample_dim, below_ctx, brick, write_process  # noqa: E402

OUT = REPO / "coral_import" / "stahl_isotopes_27ws_20261223"
EXPORT = REPO / "sync-coral-to-berdl/exports/sync-20261222-144533/berdl_upload/data"
SRC = Path("/mnt/net/dipa.jmcnet/data/backup/google-drive/enigma_team_drive_data_enigma_backup/2019_Summer／Fall_27-Well Survey/Stahl - isotopes/Isotopes/"
           "2020_1215_Stahl_Hunt_Wankel_Bowman_UW_WHIO_UCD_Isotopesanalyses_v3.xlsx")
ab.T.update({"isotope ratio": "ME:0000403", "isotope": "ME:0000408", "per mil": "UO:0000168", "nitrous oxide": "CHEBI:17045", "water": "CHEBI:15377",
             "15N": "CHEBI:36934", "18O": "CHEBI:33815", "2H": "CHEBI:29237", "Stahl Lab": "ENIGMA:0000081", "Kristopher Hunt": "ENIGMA:0000164",
             "nanomole": "UO:0000041", "27 Well Survey": "ENIGMA:0000101"})
HEAD = {4: "ORNL Sampling Day", 5: "ORNL Sample Site", 6: "uM_NO3", 8: "δ15N_NO3", 10: "δ15N_NO3_stdev", 11: "δ15N_NO3_n", 12: "δ18O_NO3", 13: "δ18O_NO3_stdev", 14: "δ18O_NO3_n",
        15: "Flag", 16: "uM_NO2", 17: "δ15N_NO2", 18: "δ15N_NO2_stdev", 19: "δ15N_NO2_n", 20: "δ18O_NO2", 21: "δ18O_NO2_stdev", 22: "δ18O_NO2_n", 23: "Flag",
        24: "nmol if < 5, red", 26: "uM_N2O", 27: "Stdev_uM_N2O", 28: "δ15N_N2O", 29: "stdev_15N_N2O", 30: "δ18O_N2O", 31: "stdev_18O_N2O", 32: "SP_N2O", 33: "stdev_SP_N2O",
        35: "δ2H_H2O", 36: "δ18O_H2O", 38: "Sample date"}
FLAGS = {"#": "no isotope measurement attempted, concentration too low", "***": "isotope measurement attempted, but no isotope data was resolvable",
         "To be rerun": "to be rerun", "<LOD": "below the limit of detection"}


def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def main():
    oo.stage_validator()
    ab.load_ontology_names()
    for k in ("nitrous oxide", "15N", "18O", "2H", "per mil", "isotope ratio", "Kristopher Hunt", "27 Well Survey"):
        print(f"  term check: {k} = {ab.T[k]} {ab.NAMES[ab.T[k]]}")
    if OUT.exists():
        raise FileExistsError(OUT)
    ab.OUT = OUT
    ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT = (OUT / d for d in ("json", "process", "check", "reports"))
    for d in (ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT):
        d.mkdir(parents=True)
    known = {r["sdt_sample_name"]: r for r in csv.DictReader((EXPORT / "sdt_sample.tsv").open(), delimiter="\t")}
    R = [list(r) for r in openpyxl.load_workbook(SRC, data_only=True)["Total data"].iter_rows(values_only=True)]
    for j, name in HEAD.items():
        assert str(R[1][j]).strip() == name, (j, R[1][j], name)
    body = [r for r in R[2:] if r[5] and isnum(r[4])]
    names = [f"{r[5]}-D{int(r[4])}" for r in body]
    assert len(names) == 108 == len(set(names)) and all(n in known for n in names)
    date_diff = sorted({(int(r[4]), str(r[38])[:10], known[n]["date"]) for n, r in zip(names, body) if known[n]["date"] != str(r[38])[:10]})
    assert date_diff == [(43, "2019-10-17", "2019-10-16")], date_diff
    f = lambda j: [float(r[j]) if isnum(r[j]) else None for r in body]
    mol = lambda m: [ctx("molecule from list", oterm_value(m))]
    iso = lambda m, i: mol(m) + [ctx("isotope", oterm_value(i))]
    def ratio(m, i, j, jsd=None, jn=None):
        out = [float_var("isotope ratio", "per mil", iso(m, i), f(j))]
        if jsd is not None:
            out.append(float_var("standard deviation", "per mil", [ctx("measurement", oterm_value("isotope ratio"))] + iso(m, i), f(jsd)))
        if jn is not None:
            out.append(typed("count", "int", [int(r[jn]) if isnum(r[jn]) else None for r in body], "count unit", [ctx("measurement", oterm_value("isotope ratio"))] + iso(m, i)))
        return out
    # nitrate: a concentration of 0 flagged <LOD is a non-detect
    no3 = [None if (r[15] == "<LOD" and r[6] == 0) else (float(r[6]) if isnum(r[6]) else None) for r in body]
    no3_below = [r[15] == "<LOD" for r in body]
    no2 = f(16)
    no2_below = [r[16] == "<LOD" for r in body]
    assert all(isnum(r[16]) or r[16] == "<LOD" for r in body)
    flag = lambda j: [FLAGS[str(r[j])] if r[j] else None for r in body]
    sp_ctx = iso("nitrous oxide", "15N") + [ctx("category", sval("site preference (delta 15N of the central N minus delta 15N of the terminal N)"))]
    variables = ([float_var("concentration", "uM", mol("nitrate"), no3), bool_var("below", below_ctx(mol("nitrate")), no3_below)]
                 + ratio("nitrate", "15N", 8, 10, 11) + ratio("nitrate", "18O", 12, 13, 14)
                 + [typed("comment", "string", flag(15), None, mol("nitrate"))]
                 + [float_var("concentration", "uM", mol("nitrite"), no2), bool_var("below", below_ctx(mol("nitrite")), no2_below)]
                 + ratio("nitrite", "15N", 17, 18, 19) + ratio("nitrite", "18O", 20, 21, 22)
                 + [typed("comment", "string", flag(23), None, mol("nitrite"))]
                 + [float_var("concentration", "uM", mol("nitrous oxide"), f(26)),
                    float_var("standard deviation", "uM", [ctx("measurement", oterm_value("concentration"))] + mol("nitrous oxide"), f(27))]
                 + ratio("nitrous oxide", "15N", 28, 29) + ratio("nitrous oxide", "18O", 30, 31)
                 + [float_var("isotope ratio", "per mil", sp_ctx, f(32)),
                    float_var("standard deviation", "per mil", [ctx("measurement", oterm_value("isotope ratio"))] + sp_ctx, f(33))]
                 + ratio("water", "2H", 35) + ratio("water", "18O", 36))
    reps = [n for n, r in zip(names, body) if r[53]]
    low = [n for n, r in zip(names, body) if isnum(r[24])]
    context = [ctx("personnel", oterm_value("Stahl Lab")), ctx("personnel", oterm_value("Kristopher Hunt")), ctx("ENIGMA campaign", oterm_value("27 Well Survey")),
               ctx("instrument", sval("Water isotopes: LWIA V2 (Los Gatos Research) laser analyser; nitrate, nitrite and nitrous oxide isotopes by mass spectrometry")),
               comment("Replaces stahl_stable_isotope_27ws.hndarray (Brick0000078), which was wrong throughout: each of its rows held the values of the sample one row earlier "
                       "in the source sheet (DP13-D36 was absent), and six of its eight variables held another column (nitrate delta 15N and delta 18O were the water delta 18O "
                       "and delta 2H, water delta 2H and delta 18O were the nitrate delta 18O and delta 15N, nitrite concentration and delta 18O were exchanged). "
                       "This brick is rebuilt from the later curated workbook and adds nitrous oxide"),
               comment("One row per sample: 27 wells on four days of the 27 Well Survey (day 36 = 2019-10-02, 43 = 2019-10-16, 52 = 2019-10-30, 60 = 2019-11-13). "
                       "The workbook and its README date day 43 as 2019-10-17; the field log has day 43 on 2019-10-16, the day its 27 isotope aliquots were collected, and "
                       "the samples are matched by day number. "
                       "Concentrations in uM; isotope ratios are delta values in per mil; standard deviation and count are over the replicate analyses of that sample. "
                       "Site preference of nitrous oxide is the difference in delta 15N between the central and the terminal nitrogen"),
               comment("Non-detects: nitrate reported as 0 with the flag '<LOD' and nitrite reported as '<LOD' are null with 'below detection limit' true. "
                       "The comment variables give the sheet's flags in words (# = no isotope measurement attempted, concentration too low; *** = attempted, but no isotope "
                       "data was resolvable; To be rerun). TMW07-D52 has nitrate flagged <LOD and a nitrate delta 15N, as in the sheet"),
               comment(f"Nitrite isotopes of {len(low)} samples were measured on less than 5 nmol (the sheet's 'nmol if < 5' column, in red: lower precision): " + ", ".join(low)),
               comment(f"Water isotope values of {len(reps)} samples are the mean of two replicate analyses ({', '.join(reps)}); the others are single analyses"),
               comment("Since the March 2020 version of this workbook (v1) 10 nitrate isotope pairs were revised and 13 added, 3 nitrate and 4 nitrite concentrations were added, "
                       "and the nitrous oxide data are new; nitrite and water isotope values are unchanged"),
               comment("Source: ENIGMA team Google Drive, 2019_Summer/Fall_27-Well Survey/Stahl - isotopes/Isotopes/"
                       "2020_1215_Stahl_Hunt_Wankel_Bowman_UW_WHIO_UCD_Isotopesanalyses_v3.xlsx, sheet 'Total data' (the folder's README names it as the curated table; its "
                       "'Nitrous oxide' sheet holds the same nitrous oxide values). Not stored: the nitrate concentration in mM, an unlabelled second nitrate delta 15N column "
                       "that disagrees with the labelled one, the nitrate-nitrite delta 15N difference, coordinates and laboratory ids")]
    obj = brick("stahl_stable_isotope_27ws_v2", "Stahl Lab stable isotopes of nitrate, nitrite, nitrous oxide and water in the 27 Well Survey groundwater samples",
                "chemical measurement", context, [sample_dim(names)], variables)
    ab.write_brick(obj)
    pname = "process_update_data_stahl_isotopes_27ws_20261223.tsv"
    write_process(ab.PROCESS_OUT / pname, [{"process": "Update Data <PROCESS:0000053>", "person": "John-Marc Chandonia <ENIGMA:0000057>", "campaign": "27 Well Survey <ENIGMA:0000101>",
                                             "protocol": "null", "date_start": "2026-12-23", "date_end": "2026-12-23", "input_objects": "Generic: stahl_stable_isotope_27ws.hndarray",
                                             "output_objects": "Generic: " + obj["name"]}])
    (OUT / "files_to_import.txt").write_text(f"json/stahl_stable_isotope_27ws_v2.json\nprocess/{pname}\n")
    (OUT / "import_to_coral.py").write_text(f"toolx.upload_brick('stahl_stable_isotope_27ws_v2.json')\ntoolx.upload_process('Update Data', '{pname}')\n")
    report = ["# 27 Well Survey stable isotopes, replacement brick (2026-12-23)", "", f"## {obj['name']}", "", f"- {len(names)} samples, {len(variables)} variables", "",
              "| variable | context | unit | non-null | min | max |", "|---|---|---|---|---|---|"]
    for v in variables:
        k = next(x for x in v["values"] if x.endswith("_values"))
        vals = [x for x in v["values"][k] if x is not None]
        c = "; ".join(str(x["value"].get("string_value")) for x in v.get("value_context", []))
        num = vals and isinstance(vals[0], (int, float)) and not isinstance(vals[0], bool) and k != "boolean_values"
        report.append(f"| {v['value_type']['term_name']} | {c[:70]} | {(v.get('value_units') or {}).get('term_name', '')} | {len(vals) if k != 'boolean_values' else sum(1 for x in vals if x)} "
                      f"| {min(vals):.4g} | {max(vals):.4g} |" if num else
                      f"| {v['value_type']['term_name']} | {c[:70]} | | {len(vals) if k != 'boolean_values' else str(sum(1 for x in vals if x)) + ' true'} | | |")
    (ab.REPORT_OUT / "build_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
