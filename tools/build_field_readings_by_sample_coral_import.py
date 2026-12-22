#!/usr/bin/env python3
"""Re-key two Hazen-lab field-reading bricks from the well Location to the Samples collected on that visit.

Rule (user, 2026-12-21): a brick is keyed by well and date only when no samples were taken; field readings made
while samples were being collected belong to those samples. The pump-test and pilot field bricks already give every
sample of a visit its own row with the shared readings; these two were built keyed by Location instead:

  Brick0002089 hazen_field_spring2019_integrated_sampling        33 well visits
  Brick0002090 hazen_field_sso_initial_well_characterization_2023_v2   28 port visits x (pump start, pump end)

Each replacement is the hub's stored brick with the first dimension replaced by the visit's Samples (every CORAL
Sample of that well or port and date), the readings repeated for each, and the location, port, depth and date
variables dropped because the Sample record carries them. Values are not altered. One Update Data process each.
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

OUT = REPO / "coral_import" / "field_readings_by_sample_20261221"
EXPORT = REPO / "sync-coral-to-berdl/exports/sync-20261221-163827/berdl_upload/data"
TODAY = "2026-12-21"
norm = lambda x: re.sub(r"[^A-Z0-9]", "", x.upper())


def rekey(stored, groups, keep, note, report):
    """groups: for each row of the first dimension, the list of Sample names; keep: names of first-dimension variables to keep."""
    obj, _ = cf.convert(stored, {}, set())
    d0 = obj["dim_context"][0]
    n = d0["size"]
    assert len(groups) == n and all(groups), [i for i, g in enumerate(groups) if not g]
    idx = [i for i, g in enumerate(groups) for _ in g]            # old row of each new row
    names = [s for g in groups for s in g]
    assert len(set(names)) == len(names), [s for s, c in collections.Counter(names).items() if c > 1]
    extra = []
    for t in d0["typed_values"]:
        if t["value_type"]["term_name"] in keep:
            t = json.loads(json.dumps(t))
            for k in list(t["values"]):
                if k.endswith("_values") or k in ("object_refs", "oterm_refs"):
                    t["values"][k] = [t["values"][k][i] for i in idx]
            extra.append(t)
    inner = 1
    for d in obj["dim_context"][1:]:
        inner *= d["size"]
    for t in obj["typed_values"]:
        for k in list(t["values"]):
            if k.endswith("_values"):
                v = t["values"][k]
                assert len(v) == n * inner
                t["values"][k] = [x for i in idx for x in v[i * inner:(i + 1) * inner]]
    obj["dim_context"][0] = ab.sample_dim(names, extra)
    # the comment that explained the Location key is replaced
    obj["array_context"] = [c for c in obj["array_context"] if not (c["value_type"]["term_name"] == "comment" and re.match(r"One row per (well|port) visit", c["value"]["string_value"]))]
    obj["array_context"].append(comment(note))
    report += [f"## {stored['name']} -> {obj['name']}", "", f"- {n} visits -> {len(names)} sample rows (samples per visit: {min(map(len, groups))} to {max(map(len, groups))}); "
               f"first-dimension variables kept: {', '.join(keep) or 'none'}.", f"- first visit: {groups[0][:6]}{' ...' if len(groups[0]) > 6 else ''}", ""]
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stored", required=True)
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
    samples = list(csv.DictReader((EXPORT / "sdt_sample.tsv").open(), delimiter="\t"))
    nd = {r["ddt_ndarray_id"]: r for r in csv.DictReader((EXPORT / "ddt_ndarray.tsv").open(), delimiter="\t")}
    used = {r["ddt_ndarray_name"] for r in nd.values()}
    by_loc_date = collections.defaultdict(list)
    for s in samples:
        by_loc_date[(norm(s["sdt_location_name"]), s["date"])].append(s["sdt_sample_name"])
    report = ["# Field readings re-keyed from Location to Sample (2026-12-21)", ""]
    rows = []

    # --- spring 2019
    st = json.loads((Path(args.stored) / "Brick0002089").read_text())
    tv = {t["value_type"]["oterm_name"]: t["values"] for t in st["dim_context"][0]["typed_values"]}
    locs, dates = tv["environmental sample location ID"]["object_refs"], tv["date"]["string_values"]
    groups = [sorted(by_loc_date[(norm(l), d)]) for l, d in zip(locs, dates)]
    obj = rekey(st, groups, ["time"],
                "One row per sample: every sample collected on a well visit carries that visit's field readings, so rows of the same "
                "well and date repeat the same values. Time is the earliest collection time recorded for the visit. Replaces "
                f"{st['name']} (Brick0002089), which was keyed by the well Location and date; no value changed", report)
    ab.write_brick(obj)
    rows.append(("Brick0002089", st["name"], obj["name"], "Spring 2019 Integrated Sampling"))

    # --- 2023 initial well characterization
    st = json.loads((Path(args.stored) / "Brick0002090").read_text())
    tv = {t["value_type"]["oterm_name"]: t["values"] for t in st["dim_context"][0]["typed_values"]}
    ports, dates = tv["location"]["string_values"], tv["date"]["string_values"]
    by_port = collections.defaultdict(list)
    for s in samples:
        m = re.match(r"^([A-Z]\d+-(?:SZ\d|VSZ|VZ)\w*)-(\d{8})-", s["sdt_sample_name"])
        if m:
            by_port[(m.group(1), m.group(2))].append(s["sdt_sample_name"])
    groups = [sorted(by_port[(p, d.replace("-", ""))]) for p, d in zip(ports, dates)]
    obj = rekey(st, groups, [],
                "One row per sample: every sample collected on a port visit carries that visit's field readings (pump start and pump end), "
                "so the samples of one port and date repeat the same values. The port, its depth and the date are on the Sample record. "
                f"Replaces {st['name']} (Brick0002090), which was keyed by the well Location, port and date; no value changed", report)
    ab.write_brick(obj)
    rows.append(("Brick0002090", st["name"], obj["name"], None))

    campaign = {}
    for r in csv.DictReader((EXPORT / "sys_process.tsv").open(), delimiter="\t"):
        for b in re.findall(r"Brick\d{7}", r["output_objects"]):
            campaign.setdefault(b, f"{r['campaign_sys_oterm_name']} <{r['campaign_sys_oterm_id']}>")
    prow = []
    for bid, old, new, _ in rows:
        if new in used:
            raise ValueError(new + " exists")
        prow.append({"process": "Update Data <PROCESS:0000053>", "person": "John-Marc Chandonia <ENIGMA:0000057>", "campaign": campaign[bid], "protocol": "null",
                     "date_start": TODAY, "date_end": TODAY, "input_objects": f"Generic: {old}", "output_objects": f"Generic: {new}"})
    pname = "process_update_data_field_readings_by_sample_20261221.tsv"
    write_process(ab.PROCESS_OUT / pname, prow)
    files = [f"json/{r[2].rsplit('.', 1)[0]}.json" for r in rows] + ["process/" + pname]
    (OUT / "files_to_import.txt").write_text("\n".join(files) + "\n")
    (OUT / "import_to_coral.py").write_text("\n".join([f"toolx.upload_brick('{Path(f).name}')" for f in files[:-1]] + [f"toolx.upload_process('Update Data', '{pname}')"]) + "\n")
    (ab.REPORT_OUT / "build_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
