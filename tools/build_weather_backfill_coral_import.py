#!/usr/bin/env python3
"""Weather-station records that a masking bug kept out of CORAL (found 2026-12-23).

A LI-COR/HOBOlink export row has one column per logger for the same measurement (a station's old and new logger).
Until 2026-12-23 the monitoring builders kept the first candidate they met for a timestamp even when it was blank,
so the blank column of one logger hid the other logger's value. `continuous_monitoring/cm_build.py` now lets a
value replace a blank from the same file. This script builds the CORAL bricks for what that recovers:

* WS1 (Area 2), 2019-06-22 to 2022-05-05: nothing of this period was loaded. One brick per export file (year).
* WS3 (Area 3), 2022-05-09 to 2023-07-25: `hazen_hobo_WS3_20220509_20230725_v2` (Brick0002486) holds rainfall
  only; the export has the station's other sensors too. A v3 replaces it.

Input: the output of `cm_build.py --mode backfill --exports-only --no-state` run with the fix (CM_FIX), and the
hub's stored copy of a current WS3 brick for the variable definitions. Nothing here touches the CORAL hub.
"""
from __future__ import annotations
import csv, datetime as dt, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_sso_batch_ab_coral_import as ab                # noqa: E402
import build_sso_oneoff_16s_coral_import as oo              # noqa: E402
import build_monitoring_update_coral_import as mu           # noqa: E402
from build_sso_batch_ab_coral_import import write_process   # noqa: E402

REPO = ab.REPO
OUT = REPO / "coral_import" / "weather_backfill_20261223"
SCRATCH = Path("/tmp/claude-1000/-scratch-jmc-BERDL-ENIGMA-CORAL/e08931f7-7c7d-4424-a1ff-a5f1bad88ee0/scratchpad")
CM_FIX = SCRATCH / "cmfix"
mu.CM_OUT = CM_FIX
EASTERN = mu.EASTERN
BATTERY = "charge_instrument_battery_volt"
# WS1: the last reading of hazen_hobo_WS1_20180730_20190622_v2 is the export's 2019-06-22 14:50 EDT reading (RH 93.8)
WS1_AFTER = dt.datetime(2019, 6, 22, 14, 50, tzinfo=EASTERN)
WS1_BEFORE = dt.datetime(2022, 5, 9, 14, 15, tzinfo=EASTERN)     # first reading of hazen_hobo_WS1_20220509_20221231
WS3_BEFORE = dt.datetime(2023, 7, 25, 9, 30, tzinfo=EASTERN)     # first reading of hazen_hobo_WS3_20230725_20240522_v2
BUG = ("Recovered 2026-12-23: the export has one column per logger for each measurement, and the builder let the blank column of one logger hide the "
       "other logger's value. ")


def defs():
    tst, tcols, _, _ = mu.load_stored("Brick0001359")
    return tst, {c: mu.var_def(t) for c, t in zip(tcols, tst["typed_values"])}


def make(station, name, description, comments, rows, cols, tst, d, report):
    n_all = len(rows)
    rows = [r for r in rows if any(r[1].get(c) is not None for c in cols if c != BATTERY)]
    keep = [c for c in cols if any(v.get(c) is not None for _, v, _ in rows)]
    missing = [c for c in keep if c not in d]
    if missing:
        raise ValueError(f"{name}: no variable definition for {missing}")
    times = [t for t, _, _ in rows]
    assert times == sorted(times) and len(set(times)) == len(times)
    sources = sorted({s for _, _, s in rows})
    st = dict(tst, array_context=[json.loads(json.dumps(c)) for c in tst["array_context"] if c["value_type"]["oterm_ref"] != "ME:0000011"])
    for c in st["array_context"]:
        if c["value_type"]["oterm_ref"] == "ME:0000228":
            c["value"] = {"scalar_type": "object_ref", "object_ref": station}
    first, last = times[0].astimezone(EASTERN), times[-1].astimezone(EASTERN)
    name = name or f"hazen_hobo_{station}_{first:%Y%m%d}_{last:%Y%m%d}.hndarray"
    battery = f" The export logs the battery voltage more often than the sensors; the {n_all - len(rows)} rows holding only the battery voltage are not stored." if n_all - len(rows) else ""
    obj = mu.assemble(st, name, description or f"Hazen Lab HOBO Weather Station Data for {station} from {first:%Y-%m-%d} to {last:%Y-%m-%d}",
                      [f"Provenance: licor_export, {', '.join(sources)}"] + [comments + battery], (times, [v for _, v, _ in rows]), keep, d)
    ab.write_brick(obj)
    report += [f"## {obj['name']}", "", f"- {len(rows)} rows, {mu.iso(times[0])} to {mu.iso(times[-1])}; source {', '.join(sources)}; battery-only rows dropped: {n_all - len(rows)}", "",
               "| variable | values | min | max |", "|---|---|---|---|"]
    for c in keep:
        vals = [v[c] for _, v, _ in rows if v.get(c) is not None]
        report.append(f"| {c} | {len(vals)} | {min(vals):g} | {max(vals):g} |")
    report.append("")
    return obj, f"{first:%Y-%m-%d}", f"{last:%Y-%m-%d}"


def main():
    oo.stage_validator()
    ab.load_ontology_names()
    if OUT.exists():
        raise FileExistsError(OUT)
    ab.OUT = OUT
    ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT = (OUT / x for x in ("json", "process", "check", "reports"))
    for x in (ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT):
        x.mkdir(parents=True)
    tst, d = defs()
    report = ["# Weather backfill 2026-12-23: build report", ""]
    new, upd = [], []
    # ---- WS1, one brick per export file
    cols, crows = mu.cm_table("hazen_hobo_ws1")
    assert {p for _, _, p, _ in crows} == {"licor export"}
    span = [(t, v, s) for t, v, p, s in crows if WS1_AFTER < t < WS1_BEFORE]
    for src in sorted({s for _, _, s in span}):
        rows = [r for r in span if r[2] == src]
        has_wind = any(v.get("wind_speed_mile_per_hour") is not None for _, v, _ in rows)
        obj, d0, d1 = make("WS1", None, None,
                           BUG + "This is the Area 2 station's older logger (20576271), none of whose export record had been loaded. "
                           + ("" if has_wind else "The export has no wind speed, gust speed, wind direction or air temperature for this logger in this period (those columns are empty in the "
                              "export itself); dew point and relative humidity are present. ")
                           + "Soil water content is as recorded, including the negative readings of a failed probe.", rows, cols, tst, d, report)
        new.append((obj, "WS1", d0, d1))
    # ---- WS3, the full record of the period Brick0002486 holds as rainfall only
    cols, crows = mu.cm_table("hazen_hobo_ws3")
    rows = [(t, v, s) for t, v, p, s in crows if t < WS3_BEFORE and p == "licor export"]
    old = "hazen_hobo_WS3_20220509_20230725_v2.hndarray"
    obj, d0, d1 = make("WS3", "hazen_hobo_WS3_20220509_20230725_v3.hndarray", "Hazen Lab HOBO Weather Station Data for WS3 from 2022-05-09 to 2023-07-25 (v3)",
                       f"Replaces {old} (Brick0002486), which held rainfall only and said the station recorded nothing else until 2023-07-25. " + BUG
                       + "The station's wind, temperature, humidity, dew point, pressure, solar radiation and soil water content sensors recorded throughout; the rainfall "
                       "values are unchanged. Soil water content is as recorded, including negative readings.", rows, cols, tst, d, report)
    upd.append((old, obj["name"]))
    # ---- processes and import list
    p_new, p_upd = "process_assay_environment_weather_backfill_20261223.tsv", "process_update_data_weather_backfill_20261223.tsv"
    write_process(ab.PROCESS_OUT / p_new, [{"process": "Assay Environment <PROCESS:0000004>", "person": "Hazen Lab <ENIGMA:0000066>", "campaign": "Field Sampling <ENIGMA:0000095>",
                                             "protocol": "null", "date_start": d0, "date_end": d1, "input_objects": f"Location: {loc}", "output_objects": f"Generic: {o['name']}"}
                                            for o, loc, d0, d1 in new])
    write_process(ab.PROCESS_OUT / p_upd, [{"process": "Update Data <PROCESS:0000053>", "person": "John-Marc Chandonia <ENIGMA:0000057>", "campaign": "Field Sampling <ENIGMA:0000095>",
                                             "protocol": "null", "date_start": "2026-12-23", "date_end": "2026-12-23", "input_objects": f"Generic: {a}", "output_objects": f"Generic: {b}"}
                                            for a, b in upd])
    j_new = [o["name"].rsplit(".", 1)[0] + ".json" for o, _, _, _ in new]
    j_upd = [b.rsplit(".", 1)[0] + ".json" for _, b in upd]
    (OUT / "files_to_import.txt").write_text("\n".join([f"json/{f}" for f in j_new + j_upd] + [f"process/{p_new}", f"process/{p_upd}"]) + "\n")
    (OUT / "import_to_coral.py").write_text("\n".join([f"toolx.upload_brick('{f}')" for f in j_new] + [f"toolx.upload_process('Assay Environment', '{p_new}')"]
                                                      + [f"toolx.upload_brick('{f}')" for f in j_upd] + [f"toolx.upload_process('Update Data', '{p_upd}')"]) + "\n")
    (ab.REPORT_OUT / "build_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
