#!/usr/bin/env python3
"""Replacement bricks for two 27 Well Survey Chakraborty-lab bricks whose values are wrong in CORAL
(found 2026-12 while checking the SI geochemistry table against CORAL; AGENT_LOG 2026-12-18 and 2026-12-21).

1. chakraborty_c_n_27ws (Brick0000075): four of the five variables hold each other's values, for every sample.
   The lab files (`2019_Summer/Fall_27-Well Survey/Chakraborty - C and N/`) give TC, DOC, DIC, TN, DON; the brick has
   TC right and the other four in reverse order (DOC holds DON, DIC holds TN, TN holds DIC, DON holds DOC).
   The replacement puts each value under its own variable. Checked here against the lab files before writing.
2. chakraborty_anions_27ws (Brick0000074): EU05-D18 and FW106-D18 (2019-09-03) carry each other's anions, as in the
   lab's own files (`Anions_Area 1_EU05.csv`, `Anions_Area 3_all wells.csv`). The replacement exchanges the two
   samples' values and says so in an array comment.

Each replacement is the hub's stored brick (data_store/<BrickID>, copied read-only to --stored) with only those
values moved, a `_v2` name, and an Update Data process from the old brick.
"""
from __future__ import annotations
import argparse, collections, csv, json, re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import build_sso_batch_ab_coral_import as ab          # noqa: E402
import build_sso_oneoff_16s_coral_import as oo        # noqa: E402
import build_chebi_term_fix_coral_import as cf        # noqa: E402
from build_sso_batch_ab_coral_import import comment, write_process  # noqa: E402

OUT = REPO / "coral_import" / "27ws_corrections_20261221"
EXPORT = REPO / "sync-coral-to-berdl/exports/sync-20261217-144454/berdl_upload/data"
LAB = Path("/mnt/net/dipa.jmcnet/data/backup/google-drive/enigma_team_drive_data_enigma_backup/2019_Summer／Fall_27-Well Survey")
TODAY = "2026-12-21"
CAMPAIGN = "27 Well Survey <ENIGMA:0000101>"
# The two old bricks are registered in CORAL (SYS_ObjectTypeID.upk_id) under earlier names, and a process file must
# name its input by the registered key, not by the brick's current name (found when the first load stopped).
REGISTERED = {"Brick0000075": "chakraborty-cn-27ws.hndarray", "Brick0000074": "chakraborty-anions-27ws.hndarray"}


def num(x):
    try:
        return round(float(x), 4)
    except (TypeError, ValueError):
        return None


def lab_c_n():
    """(well, day) -> {TC, DOC, DIC, TN, DON} from the four lab files."""
    d = LAB / "Chakraborty - C and N"
    lab = collections.defaultdict(dict)
    for fn, key in (("Area2_DOC.tsv", "DOC"), ("Area2_TN.tsv", "TN")):
        rows = list(csv.reader((d / fn).open(encoding="utf-8-sig"), delimiter="\t"))
        for r in rows[1:]:
            for day, v in zip(rows[0][1:], r[1:]):
                if num(v) is not None:
                    lab[(r[0].strip(), day.strip())][key] = num(v)
    for r in list(csv.reader((d / "Area2_all wells_DON.csv").open(encoding="utf-8-sig")))[1:]:
        if len(r) >= 3 and num(r[2]) is not None:
            lab[(r[0].split("_day")[0], r[1].strip())]["DON"] = num(r[2])
    for r in list(csv.reader((d / "Area3_all wells_DOC and TN.csv").open(encoding="utf-8-sig")))[1:]:
        if len(r) >= 4:
            k = (r[0].split("_day")[0].split("-D")[0], r[1].strip())
            for key, v in (("DOC", r[2]), ("TN", r[3])):
                if num(v) is not None:
                    lab[k][key] = num(v)
    for r in csv.reader((d / "EU05+FW106+GW835_TC+DOC+DIC+TN+DON.csv").open(encoding="utf-8-sig")):
        m = re.match(r"(.+)-D(\d+)$", r[1]) if len(r) > 7 else None
        if m:
            lab[(m.group(1), str(int(m.group(2))))].update({k: num(v) for k, v in zip(("TC", "DOC", "DIC", "TN", "DON"), r[3:8]) if num(v) is not None})
    return lab


def fix_c_n(stored, report):
    obj, _ = cf.convert(stored, {}, set())
    names = obj["dim_context"][0]["typed_values"][0]["values"]["string_values"]
    tv = obj["typed_values"]
    order = ["TC", "DOC", "DIC", "TN", "DON"]                      # what the five variables are declared as
    old = {k: list(t["values"]["float_values"]) for k, t in zip(order, tv)}
    new = {"TC": old["TC"], "DOC": old["DON"], "DIC": old["TN"], "TN": old["DIC"], "DON": old["DOC"]}
    lab = lab_c_n()
    n_ok = n_nolab = 0
    for i, s in enumerate(names):
        m = re.match(r"(.+)-D(\d+)$", s)
        row = lab.get((m.group(1), str(int(m.group(2))))) if m else None
        for k in order:
            v = new[k][i]
            if v is None:
                continue
            if row is None or row.get(k) is None:
                n_nolab += 1
            elif abs(row[k] - round(v, 4)) > 1e-3:
                raise ValueError(f"{s} {k}: corrected value {v} is not the lab's {row[k]}")
            else:
                n_ok += 1
    for k, t in zip(order, tv):
        t["values"]["float_values"] = new[k]
    obj["array_context"].append(comment(
        f"Replaces {stored['name']} (Brick0000075): in that brick four variables held each other's values for every sample "
        "(DOC held DON, DIC held TN, TN held DIC, DON held DOC; total carbon was right). Each value is now under its own variable; "
        "checked against the Chakraborty lab files"))
    report += ["## chakraborty_c_n_27ws -> chakraborty_c_n_27ws_v2", "",
               f"- {len(names)} samples; values moved between four variables, none altered.",
               f"- {n_ok} corrected values equal the lab files; {n_nolab} have no lab value to compare (samples not in the four lab files read); 0 disagree.",
               "- Non-empty counts per variable, old -> new: " + ", ".join(f"{k} {sum(v is not None for v in old[k])} -> {sum(v is not None for v in new[k])}" for k in order), ""]
    return obj


def fix_anions(stored, report):
    obj, _ = cf.convert(stored, {}, set())
    names = obj["dim_context"][0]["typed_values"][0]["values"]["string_values"]
    mols = obj["dim_context"][1]["typed_values"][0]["values"]["string_values"]
    a, b = names.index("EU05-D18"), names.index("FW106-D18")
    n = len(mols)
    lines = []
    for t in obj["typed_values"]:
        key = next(k for k in t["values"] if k.endswith("_values"))
        v = t["values"][key]
        assert len(v) == len(names) * n
        ra, rb = v[a * n:(a + 1) * n], v[b * n:(b + 1) * n]
        v[a * n:(a + 1) * n], v[b * n:(b + 1) * n] = rb, ra
        lines.append(f"  - {t['value_type']['term_name']}: EU05-D18 {dict(zip(mols, ra))} <-> FW106-D18 {dict(zip(mols, rb))}")
    obj["array_context"].append(comment(
        f"Replaces {stored['name']} (Brick0000074): the anion values of EU05-D18 and FW106-D18 (both 2019-09-03) are exchanged. "
        "The lab's files give each sample the other's values (EU05-D18 nitrate 2407.05 ppm, FW106-D18 6.87 ppm), against every "
        "other day at both wells; nothing else changed"))
    report += ["## chakraborty_anions_27ws -> chakraborty_anions_27ws_v2", "",
               f"- {len(names)} samples x {n} anions; only EU05-D18 and FW106-D18 change (values before the exchange):"] + lines + [""]
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stored", required=True, help="directory with the hub's data_store files Brick0000074 and Brick0000075")
    args = ap.parse_args()
    oo.stage_validator()
    ab.load_ontology_names()
    if OUT.exists():
        raise FileExistsError(OUT)
    ab.OUT = OUT
    ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT = (OUT / d for d in ("json", "process", "check", "reports"))
    for d in (ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT):
        d.mkdir(parents=True)
    csv.field_size_limit(10 ** 9)
    nd = {r["ddt_ndarray_id"]: r for r in csv.DictReader((EXPORT / "ddt_ndarray.tsv").open(), delimiter="\t")}
    used = {r["ddt_ndarray_name"] for r in nd.values()}
    report = ["# 27 Well Survey corrections: replacement bricks (2026-12-21)", ""]
    rows = []
    for bid, fix in (("Brick0000075", fix_c_n), ("Brick0000074", fix_anions)):
        if nd[bid]["withdrawn_date"] or nd[bid]["superceded_by_ddt_ndarray_id"]:
            raise ValueError(f"{bid} is no longer current")
        stored = json.loads((Path(args.stored) / bid).read_text())
        obj = fix(stored, report)
        if obj["name"] in used:
            raise ValueError(obj["name"] + " already exists")
        ab.write_brick(obj)
        rows.append({"process": "Update Data <PROCESS:0000053>", "person": "John-Marc Chandonia <ENIGMA:0000057>", "campaign": CAMPAIGN, "protocol": "null",
                     "date_start": TODAY, "date_end": TODAY, "input_objects": f"Generic: {REGISTERED[bid]}", "output_objects": f"Generic: {obj['name']}"})
    pname = "process_update_data_27ws_corrections_20261221.tsv"
    write_process(ab.PROCESS_OUT / pname, rows)
    files = [f"json/{r['output_objects'].replace('Generic: ', '').rsplit('.', 1)[0]}.json" for r in rows] + ["process/" + pname]
    (OUT / "files_to_import.txt").write_text("\n".join(files) + "\n")
    (OUT / "import_to_coral.py").write_text("\n".join([f"toolx.upload_brick('{Path(f).name}')" for f in files[:-1]] + [f"toolx.upload_process('Update Data', '{pname}')"]) + "\n")
    (ab.REPORT_OUT / "build_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
