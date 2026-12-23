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
from collections import Counter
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
# WS1: the last reading of hazen_hobo_WS1_20180730_20190622 is the export's 2019-06-22 13:30 EDT reading (paired in sequence, see fix_2019)
WS1_AFTER = dt.datetime(2019, 6, 22, 13, 30, tzinfo=EASTERN)
WS1_BEFORE = dt.datetime(2022, 5, 9, 14, 15, tzinfo=EASTERN)     # first reading of hazen_hobo_WS1_20220509_20221231
WS3_BEFORE = dt.datetime(2023, 7, 25, 9, 30, tzinfo=EASTERN)     # first reading of hazen_hobo_WS3_20230725_20240522_v2
BUG = ("Solar radiation includes the readings of 1,000 W/m2 and more, which the reader used to drop because the export writes them with a thousands comma. Recovered 2026-12-23: the export has one column per logger for each measurement, and the builder let the blank column of one logger hide the "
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


MPS_TO_MPH = 2.2369363
STORED_NOW = Path("/scratch/jmc/coral_stored_27ws")
EXPORT_NOW = REPO / "sync-coral-to-berdl/exports/sync-20261222-144533/berdl_upload/data"
WIND, GUST, RH = "wind_speed_mile_per_hour", "gust_speed_mile_per_hour", "relative_humidity_percent"


def fix_2019(bid, station, change, report, retime=False, old_logger_late=None):
    """v3 of a 2018-2019 station brick: the readings of the HOBOlink logger (from 2019-04-23) have wind and gust speed in m/s under an mph
    unit; for WS1 they are also stamped later than the station export says."""
    mu.STORED, mu.EXPORT_DATA = STORED_NOW, EXPORT_NOW
    st, cols, times, values = mu.load_stored(bid)
    k = next(i for i, x in enumerate(times) if x >= change)
    n = len(times) - k
    seg = [v for c in (WIND, GUST) for v in values[c][k:] if v is not None]
    before = [v for v in values[GUST][max(0, k - 4000):k] if v]
    # the sensor's m/s readings are multiples of 0.5 up to 7.5 and 0.5-steps offset by 0.1 above that (8.1, 8.6, 9.1, ...; the field log's daily maxima show the same values)
    half = lambda v: abs(v * 2 - round(v * 2)) < 1e-6 or (v > 8 and abs((v - 0.1) * 2 - round((v - 0.1) * 2)) < 1e-6)
    assert all(half(v) for v in seg), f"{bid}: values after the change are not steps of 0.5"
    assert sum(abs(v * 2 - round(v * 2)) < 1e-6 for v in before) < 0.6 * len(before), f"{bid}: values before the change also step by 0.5"
    for c in (WIND, GUST):
        values[c] = values[c][:k] + [None if v is None else round(v * MPS_TO_MPH, 4) for v in values[c][k:]]
    notes = [f"Replaces {st['name']} ({bid}). The last {n} readings, from the station's HOBOlink logger (installed 2019-04-23), had wind speed and gust speed in m/s "
             "under the mile-per-hour unit: the source workbook's header says mph for the whole file, but these values step by 0.5 (the sensor's resolution, 0.5 m/s = 1.12 mph) "
             f"and pair one to one with the station export's mph readings. They are now multiplied by {MPS_TO_MPH} so the whole column is mph. No other value changed"]
    if retime:
        _, crows = mu.cm_table("hazen_hobo_ws1")
        ex = [(x, v) for x, v, p, s in crows if v.get(RH) is not None][:n]
        assert len(ex) == n and all(abs(a[1][RH] - b) < 0.051 for a, b in zip(ex, values[RH][k:])), f"{bid}: export readings do not line up"
        shift = sorted({round((a - b[0]).total_seconds() / 60) for a, b in zip(times[k:], ex)})
        times = times[:k] + [x for x, _ in ex]
        assert times == sorted(times) and len(set(times)) == len(times)
        notes.append(f"The same {n} readings were stamped {shift[0]} to {shift[-1]} minutes late (199 minutes for all but the first day): they are the export's readings in the same order "
                     "(relative humidity equal for every one). How the times diverged: the logger read every 5 minutes for its first 86 readings and every 10 after; the source "
                     "workbook starts 70 minutes later than the export and spaces 14 of those 5-minute readings 10 minutes apart, which adds another 70, and the earlier brick "
                     "added an hour to the workbook's times. Their datetimes are now the export's. Check against the sun, which shading cannot explain: with the old times "
                     "light lasted until about 3 hours after sunset on every clear day; with the export's times first light is about 20 minutes after sunrise and last light "
                     "about 20 minutes before sunset, as in the station's later record")
    moved = 0
    if old_logger_late:
        start, minutes = old_logger_late
        k0 = next(i for i, x in enumerate(times) if x >= start)
        moved = k - k0
        times = times[:k0] + [x + dt.timedelta(minutes=minutes) for x in times[k0:k]] + times[k:]
        assert times == sorted(times) and len(set(times)) == len(times)
        notes.append(f"The {moved} readings of the station's first logger from {mu.iso(times[k0])} to {mu.iso(times[k - 1])} (its second and third deployments) were stamped "
                     f"{minutes} minutes early and are moved {minutes} minutes later. Evidence: the raw logger downloads (old_data/Bkgd_Site_20181005_20181120.csv, "
                     "Bkgd_Site_20181005_20181209.csv and Bkgd_Site_20190124_20190322.csv, which state their offsets and agree with each other) give every matched reading "
                     "60 minutes later than the earlier brick; air pressure and temperature changes at this station led the Area 2 station's by 60 to 70 minutes in these "
                     "periods against 0 to 10 before and after; and first light fell 21 to 28 minutes before sunrise. The first deployment (to 2018-09-10) and the "
                     "readings from 2019-04-23 were right and are unchanged")
    rows = [{c: values[c][i] for c in cols} for i in range(len(times))]
    defs_ = {c: mu.var_def(x) for c, x in zip(cols, st["typed_values"])}
    new_name = mu.next_name(st["name"])
    obj = mu.assemble(st, new_name, st["description"], notes, (times, rows), cols, defs_)
    ab.write_brick(obj)
    if retime:
        assert times[-1] == WS1_AFTER, times[-1]
    report += [f"## {new_name}", "", f"- replaces {st['name']} ({bid}); {len(times)} rows; {n} readings from {mu.iso(times[k])}: wind and gust x {MPS_TO_MPH}"
               + (f"; datetimes moved earlier by {shift[0]} to {shift[-1]} minutes; last reading now {mu.iso(times[-1])}" if retime else "")
               + (f"; {moved} old-logger readings moved {old_logger_late[1]} minutes later" if moved else ""),
               f"- gust after the change: max {max(v for v in values[GUST][k:] if v is not None):g} mph; before: max {max(v for v in values[GUST][:k] if v is not None):g} mph", ""]
    return st["name"], new_name


SOLAR = "solar_radiation_watt_per_square_meter"
COMMA = ("The export writes values of 1,000 and more with a thousands comma (\"1,001\"), which the reader dropped until 2026-12-23: every solar radiation reading of "
         "1,000 W/m2 or more was blank. ")


def restore_solar(bid, station, table, tst, d, report, clock_change=None):
    """A new version of an export-derived brick whose solar radiation lost its readings of 1,000 W/m2 and more.
    No existing value may change, except on a spring clock-change morning (clock_change), where the earlier brick dropped the export's
    02:00-02:45 EST readings and gave the following readings the previous hour's values."""
    with (EXPORT_NOW / f"{bid}.tsv").open() as h:
        old = {dt.datetime.fromisoformat(r["time_series_datetime"]): r for r in csv.DictReader(h, delimiter="\t")}
    with (EXPORT_NOW / "ddt_ndarray.tsv").open() as h:
        meta = next(r for r in csv.DictReader(h, delimiter="\t") if r["ddt_ndarray_id"] == bid)
    cols, crows = mu.cm_table(table)
    lo, hi = min(old), max(old)
    rows = [(x, v, s) for x, v, p, s in crows if p == "licor export" and lo <= x <= hi]
    rows = [r for r in rows if any(r[1].get(c) is not None for c in cols if c != BATTERY)]      # battery-only rows are not stored (as in make)
    seen = {x for x, _, _ in rows}
    assert not set(old) - seen, sorted(set(old) - seen)[:3]
    added = sorted(seen - set(old))
    restored, filled, changed = 0, Counter(), []
    for x, v, _ in rows:
        r = old.get(x)
        if r is None:
            continue
        for c in cols:
            o = float(r[c]) if r.get(c, "") != "" else None
            n = v.get(c)
            if o is None and n is None:
                continue
            if c == SOLAR and o is None and n >= 1000:
                restored += 1
            elif o is None:
                filled[c] += 1          # a blank that hid a value logged in the same minute (the masking bug)
            elif n is None or abs(o - n) > 1e-9 * max(1, abs(o)):
                changed.append((x, c))
    days = {x.astimezone(EASTERN).date().isoformat() for x, _ in changed} | {x.astimezone(EASTERN).date().isoformat() for x in added}
    if days - ({clock_change} if clock_change else set()):
        raise ValueError(f"{bid}: values differ outside the clock-change morning: {sorted(days)} {changed[:3]}")
    assert restored, bid
    name = mu.next_name(meta["ddt_ndarray_name"])
    old_notes = [c[1] for c in json.loads(meta["ddt_ndarray_metadata"]) if c[0].startswith("comment") and not c[1].startswith("Provenance:")]
    note = (f"Replaces {meta['ddt_ndarray_name']} ({bid}). " + COMMA + f"The {restored} such readings of this period are restored from the export"
            + "".join(f"; {n} {c.replace('_', ' ')} values that a blank had hidden are also restored" for c, n in filled.items()))
    if added or changed:
        times_changed = sorted({x for x, _ in changed})
        note += (f". On {clock_change} the {len(added)} readings of {added[0].astimezone(EASTERN):%H:%M} to {added[-1].astimezone(EASTERN):%H:%M} EDT, which the earlier brick dropped, are restored, "
                 f"and the {len(times_changed)} readings of {times_changed[0].astimezone(EASTERN):%H:%M} to {times_changed[-1].astimezone(EASTERN):%H:%M}, to which it had given the previous "
                 "hour's values, are corrected from the export")
    note += ". No other value changed. " + " ".join(old_notes)
    obj, _, _ = make(station, name, meta["ddt_ndarray_description"], note, rows, cols, tst, d, report)
    assert obj["dim_context"][0]["size"] == len(old) + len(added)
    report += [f"- replaces {meta['ddt_ndarray_name']} ({bid}): {restored} solar radiation readings of 1,000 W/m2 or more restored; other blanks filled: {dict(filled)}; "
               f"clock-change morning: {len(added)} readings added, {len({x for x, _ in changed})} corrected ({len(changed)} cells); no other value changed", ""]
    return meta["ddt_ndarray_name"], obj["name"]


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
    STORED_KEEP = (mu.STORED, mu.EXPORT_DATA)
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
                       + "The station's wind, temperature, humidity, dew point, pressure, solar radiation and soil water content sensors recorded throughout. The rainfall "
                       "values are unchanged except on 2023-03-12: the four readings of 03:00 to 03:45 EDT, which the earlier brick dropped, are restored, and the three of "
                       "04:00 to 04:30, to which it had given the previous hour's values, are corrected from the export. Soil water content is as recorded, including "
                       "negative readings.", rows, cols, tst, d, report)
    upd.append((old, obj["name"]))
    # ---- the two 2018-2019 bricks: wind units, and the WS1 clock
    upd.append(fix_2019("Brick0002482", "WS1", dt.datetime(2019, 4, 23, 16, 35, tzinfo=EASTERN), report, retime=True))
    upd.append(fix_2019("Brick0002481", "WS2", dt.datetime(2019, 4, 23, 15, 35, tzinfo=EASTERN), report, old_logger_late=(dt.datetime(2018, 10, 5, tzinfo=EASTERN), 60)))
    # ---- existing export-derived bricks that lost their solar radiation readings of 1,000 W/m2 and more
    mu.STORED, mu.EXPORT_DATA = STORED_KEEP
    upd.append(restore_solar("Brick0002353", "WS2", "hazen_hobo_ws2", tst, d, report))
    upd.append(restore_solar("Brick0002487", "WS3", "hazen_hobo_ws3", tst, d, report, clock_change="2024-03-10"))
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
