#!/usr/bin/env python3
"""27 Well Survey (2019): what the Hazen field log holds that CORAL does not.

Source: ENIGMA team Google Drive, 2019_Summer/Fall_27-Well Survey/Hazen - Field Log and TROLL data/
27Well_2019_Field_Log.xlsx (last updated 2025-12-01), sheets `Master` and `Weather Data`. Found by the December
2026 header review of the Drive (GOOGLE_DRIVE_DATA_INVENTORY.md section 10, A4 and A5).

1. `hazen_troll_27ws_v2` replaces `hazen_troll_27ws` (Brick0000082). Its eight sonde variables equal the Master
   sheet exactly; v2 adds dissolved oxygen as percent saturation, the depth to water, the casing stick-up used for
   it, the time of the reading and the instrument.
2. `hazen_aodc_27ws`: acridine orange direct counts (cells/mL, CV) of 211 samples, and the samples recorded as too
   numerous to count.
3. `hazen_hobo_WS1_daily_20190501_20191230`: daily maximum, minimum and mean wind speed, gust speed and air
   temperature of the Area 2 weather station, which the station's raw export no longer holds for this period,
   and the daily rainfall the sheet attributes to the Y-12 tower.

Nothing is loaded by this script; it writes coral_import/27ws_field_log_20261222 for review.
"""
from __future__ import annotations
import collections, csv, datetime as dt, sys, zoneinfo
from pathlib import Path
import openpyxl

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import build_sso_batch_ab_coral_import as ab          # noqa: E402
import build_sso_oneoff_16s_coral_import as oo        # noqa: E402
from build_sso_batch_ab_coral_import import comment, ctx, sval, term, oterm_value, typed, float_var, sample_dim, brick, write_process  # noqa: E402

OUT = REPO / "coral_import" / "27ws_field_log_20261222"
EXPORT = REPO / "sync-coral-to-berdl/exports/sync-20261222-144533/berdl_upload/data"
SRC = Path("/mnt/net/dipa.jmcnet/data/backup/google-drive/enigma_team_drive_data_enigma_backup/2019_Summer／Fall_27-Well Survey/"
           "Hazen - Field Log and TROLL data/27Well_2019_Field_Log.xlsx")
SRC_NOTE = ("Source: ENIGMA team Google Drive, 2019_Summer/Fall_27-Well Survey/Hazen - Field Log and TROLL data/27Well_2019_Field_Log.xlsx "
            "(last updated 2025-12-01), sheet ")
EASTERN = zoneinfo.ZoneInfo("America/New_York")
ab.T.update({"physical measurement": "DA:0000002", "datetime": "ME:0000180", "redox potential": "ME:0000125", "specific conductivity": "ME:0000301",
             "salinity": "ME:0000302", "practical salinity unit": "ME:0000309", "millivolt": "UO:0000247", "meter per second": "UO:0000094",
             "foot": "ME:0000310", "top": "ME:0000311", "bottom": "ME:0000312", "maximum": "ME:0000152", "minimum": "ME:0000151",
             "wind speed": "ME:0000316", "gust speed": "ME:0000317", "rainfall": "ME:0000319", "inch": "ME:0000323",
             "Hazen Lab": "ENIGMA:0000066", "Dominique Joyner": "ENIGMA:0000068"})


def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def by_name(name, prefixes):
    hits = [k for k, v in ab.NAMES.items() if v == name and k.split(":")[0] in prefixes]
    if len(hits) != 1:
        raise ValueError(f"term {name!r}: {hits}")
    return hits[0]


def stamp(t: dt.datetime) -> str:
    d = t.replace(microsecond=0, tzinfo=EASTERN)
    off = d.strftime("%z")
    return d.strftime("%Y-%m-%dT%H:%M:%S.000") + off[:3] + ":" + off[3:]


def string_var(type_key, values, context=None):
    return {"value_type": term(type_key), "values": {"scalar_type": "string", "string_values": values}, "value_context": context or []}


def read_master():
    wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
    M = [list(r) for r in wb["Master"].iter_rows(values_only=True)]
    hdr = M[2]
    expect = {0: "Sample ID", 9: "Depth to Water (ft BTOC)", 10: "TOC Stick Up", 11: "Depth to Water (ft BGS)", 14: "Time Measured", 15: "DO (mg/L)", 16: "DO (% Sat)",
              17: "ORP (mV)", 18: "Actual Conductivity (uS/cm)", 19: "Specific Conductivity (uS/cm)", 20: "pH", 21: "Temperature", 22: "Salinity (PSU)",
              23: "Nitrate (NO3 - N) (mg/L)", 25: "Instrument", 88: "AODC (cells/mL)", 89: "Comments", 90: "Total Dilution", 91: "CV %", 95: "Slides Prepared By",
              97: "Counted By", 98: "Date Counted"}
    for j, name in expect.items():
        assert str(hdr[j]).strip().startswith(name), (j, hdr[j], name)
    D = [list(r) for r in wb["Weather Data"].iter_rows(values_only=True)]
    return [r for r in M[3:] if r[0]], D


def build_troll(body, known, report):
    names = [r[0] for r in body]
    assert all(n in known for n in names) and len(set(names)) == len(names)
    f = lambda j: [float(r[j]) if isnum(r[j]) else None for r in body]
    when = [stamp(r[14]) if isinstance(r[14], dt.datetime) else None for r in body]
    do = [ctx("molecule from list", oterm_value("dioxygen")), ctx("physiochemical state", sval("dissolved"))]
    variables = [float_var("concentration", "mg/L", do, f(15)), float_var("saturation", "percent", do, f(16)),
                 float_var("redox potential", "millivolt", [], f(17)), float_var("conductivity", "uS/cm", [], f(18)),
                 float_var("specific conductivity", "uS/cm", [], f(19)), float_var("pH", "pH unit", [], f(20)),
                 float_var("temperature", "degree Celsius", [], f(21)), float_var("salinity", "practical salinity unit", [], f(22)),
                 float_var("concentration", "mg/L", [ctx("molecule from list", oterm_value("nitrate"))], f(23)),
                 float_var("depth", "foot", [ctx("top", sval("ground surface")), ctx("bottom", sval("water surface"))], f(11)),
                 float_var("elevation", "foot", [ctx("instrument", sval("casing")), ctx("top", sval("casing top")), ctx("bottom", sval("ground surface"))], f(10))]
    unsampled = sorted({r[1] for r in body if str(r[8]).startswith("DID NOT SAMPLE")})
    notes = [f"{r[0]}: {r[24]}" for r in body if isinstance(r[24], str)]
    off = [r[0] for r in body if isnum(r[11]) and abs(r[9] - r[10] - r[11]) >= 0.002]
    other_day = [f"{r[0]} ({r[14]:%Y-%m-%d %H:%M})" for r in body if isinstance(r[14], dt.datetime) and r[14].date() != r[3].date()]
    context = [ctx("personnel", oterm_value("Hazen Lab")), ctx("ENIGMA campaign", oterm_value("27 Well Survey")),
               ctx("instrument", sval("In-Situ Aqua TROLL 600, Aqua TROLL 500 and Level TROLL 400; the instrument of each row is on the sample dimension")),
               comment("Replaces hazen_troll_27ws.hndarray (Brick0000082). The eight variables of that brick are unchanged (all 13,787 values equal the Master sheet). "
                       "Added from the same sheet: dissolved oxygen as percent saturation, depth to water, the casing stick-up, the datetime of the reading and the instrument"),
               comment("One row per well and survey day (32 wells x 70 days, 2019-07-29 to 2019-12-04). Dissolved oxygen is dioxygen in mg/L and percent saturation; nitrate is the "
                       "sheet's 'Nitrate (NO3 - N) (mg/L)' column, recorded for the 210 samples that were also filtered for DNA"),
               comment("Depth is the depth to water below ground surface in feet, as the sheet gives it (its 'Depth to Water (ft BGS)' = depth below top of casing minus the stick-up). "
                       "Elevation of the casing top above ground is the stick-up the sheet used for that subtraction, which the sheet labels temporary and which differs from the "
                       "surveyed stick-up of the well construction record for some wells"
                       + (f". For {len(off)} rows ({', '.join(sorted({n.rsplit('-D', 1)[0] for n in off}))}) the sheet's two depths differ by 0.005 ft although the stick-up is 0" if off else "")),
               comment("Datetime is the sheet's 'Time Measured', stamped US Eastern with the offset of that date. " + (f"Readings dated the day before the sample date: {'; '.join(other_day)}" if other_day else "")),
               comment(f"Wells {', '.join(unsampled)} were not sampled ('DID NOT SAMPLE. Data only from Level TROLL 400 monitoring'): their rows hold only the water temperature and "
                       "depth to water of the Level TROLL 400 logger left in the well, which is also in the hazen_leveltroll400 bricks of those wells"),
               comment(SRC_NOTE + "Master. The sheet's daily weather columns repeat its Weather Data sheet for the sample date and are not stored here")]
    if notes:
        context.append(comment("Notes column of the sheet: " + "; ".join(notes)))
    dims = [sample_dim(names, [string_var("datetime", when), string_var("instrument", [str(r[25]) for r in body])])]
    obj = brick("hazen_troll_27ws_v2", "Hazen Lab field readings of the 27 Well Survey wells: dissolved oxygen, ORP, conductivity, pH, temperature, salinity, nitrate and depth to water",
                "environmental measurement", context, dims, variables)
    report += [f"## {obj['name']}", "", f"- {len(names)} samples; non-null per variable: " + ", ".join(
        f"{v['value_type']['term_name']} {sum(x is not None for x in v['values']['float_values'])}" for v in variables),
        f"- datetime {sum(w is not None for w in when)}; instruments {dict(collections.Counter(r[25] for r in body))}; unsampled wells {unsampled}", ""]
    return obj, names


def build_aodc(body, known, report):
    rows = [r for r in body if isnum(r[88]) or (isinstance(r[89], str) and "TNTC" in r[89].upper())]
    names = [r[0] for r in rows]
    assert all(n in known for n in names)
    def note(r):
        parts = ([] if not isnum(r[90]) else [f"dilution {r[90]:g}x"]) + ([str(r[89]).strip()] if r[89] else [])
        return "; ".join(parts) or None
    counted = [r[98] for r in rows if isinstance(r[98], dt.datetime)]
    cell = [ctx("category", oterm_value("cell")), ctx("method", sval("AODC"))]
    variables = [float_var("count", "cells per milliliter", cell, [float(r[88]) if isnum(r[88]) else None for r in rows]),
                 float_var("coefficient of variation", "percent", [ctx("measurement", oterm_value("count")), ctx("category", oterm_value("cell"))],
                           [float(r[91]) if isnum(r[88]) and isnum(r[91]) else None for r in rows])]
    tntc = [r[0] for r in rows if not isnum(r[88])]
    assert {r[92] for r in rows} == {"3.8% formaldehyde"} and {r[95] for r in rows} == {"D. C. Joyner"} and {r[97] for r in rows} == {"T. C. Hazen"}
    context = [ctx("personnel", oterm_value("Terry Hazen")), ctx("personnel", oterm_value("Dominique Joyner")), ctx("ENIGMA campaign", oterm_value("27 Well Survey")),
               ctx("method", sval("Acridine orange direct counts (AODC) of groundwater preserved in the field with 3.8% formaldehyde and stored at 4 C in 15 mL centrifuge tubes; "
                                  f"slides prepared by D. C. Joyner and counted by T. C. Hazen between {min(counted):%Y-%m-%d} and {max(counted):%Y-%m-%d}")),
               comment("Variables: cell count per mL and the coefficient of variation of the counts across microscope fields (percent). The sheet gives no per-field counts. "
                       "The comment of each sample gives the total dilution of the sample before counting and the counter's notes"),
               comment(f"{len(tntc)} samples the sheet marks TNTC (too numerous to count) have no count: {', '.join(tntc)}"),
               comment(SRC_NOTE + "Master, AODC columns. Older copies of this sheet (dated 2021-04-01) hold the same counts rounded to three significant figures")]
    obj = brick("hazen_aodc_27ws", "Hazen Lab AODC cell counts of the 27 Well Survey groundwater samples", "microbial abundance", context,
                [sample_dim(names, [typed("comment", "string", [note(r) for r in rows], None, [])])], variables)
    v = [r[88] for r in rows if isnum(r[88])]
    report += [f"## {obj['name']}", "", f"- {len(names)} samples ({len(v)} counts, {len(tntc)} TNTC); wells {len({r[1] for r in rows})}, days {len({r[2] for r in rows})}; "
               f"range {min(v):.3g} to {max(v):.3g} cells/mL; dilutions {dict(collections.Counter(r[90] for r in rows if isnum(r[90])))}", ""]
    return obj, names, min(counted).date().isoformat(), max(counted).date().isoformat()


def build_weather(D, report):
    hdr = D[0]
    want = {"Wind Speed": ("wind speed", "meter per second", 4), "Gust Speed": ("gust speed", "meter per second", 7), "Temperature": ("temperature", "degree Celsius", 10)}
    for label, (_, _, j) in want.items():
        for k, stat in enumerate(("Max", "Min", "Avg")):
            assert str(hdr[j + k]).startswith(f"{stat} {label} "), (hdr[j + k], stat, label)
    assert str(hdr[22]).startswith("RAIN DAILY TOTAL (in)")
    rows = [r for r in D[1:] if isinstance(r[0], dt.datetime)]
    days = [r[0].date().isoformat() for r in rows]
    assert days == sorted(days) and len(set(days)) == len(days)
    variables = []
    for label, (key, unit, j) in want.items():
        for k, stat in enumerate(("maximum", "minimum", "average")):
            variables.append(float_var(stat, unit, [ctx("measurement", oterm_value(key))], [float(r[j + k]) if isnum(r[j + k]) else None for r in rows]))
    variables.append(float_var("rainfall", "inch", [ctx("method", sval("Y-12 Data Tower daily total"))], [float(r[22]) if isnum(r[22]) else None for r in rows]))
    blank = [d for d, r in zip(days, rows) if not isnum(r[10])]
    context = [ctx("instrument", sval("HOBO Weather Station")),
               {"value_type": term("environmental sample location ID"), "value": {"scalar_type": "object_ref", "object_ref": "WS1"}},
               ctx("personnel", oterm_value("Hazen Lab")),
               comment("Daily maximum, minimum and mean of the Area 2 weather station (WS1) 10-minute readings of wind speed, gust speed and air temperature, as computed by the Hazen Lab. "
                       "A day here is the UTC day (20:00 to 20:00 Eastern Daylight Time): with that window the sheet's other columns (solar radiation, relative humidity, soil water "
                       "content, pressure) reproduce exactly from the station's raw export on all 241 complete days"),
               comment("Why only these three quantities: the station's LI-COR/HOBOlink export has no wind speed, gust speed or air temperature for this logger between 2019-04-23 and "
                       "2021-12-31, so after 2019-06-22 (the end of hazen_hobo_WS1_20180730_20190622_v2) these daily statistics are the only record. The sheet's solar radiation, "
                       "relative humidity, soil water content and pressure statistics can be recomputed from the raw 10-minute export and are not stored"),
               comment("Wind and gust speed are in m/s as the sheet says (the sensor reports in steps of 0.5 m/s). Rainfall is the sheet's 'RAIN DAILY TOTAL (in)', which the Master sheet "
                       "labels 'Rainfall Total Daily: Y-12 Data Tower (in.)': it is not this station's rain gauge, which recorded 3.60 in over the survey against 18.12 in here"),
               comment(SRC_NOTE + "Weather Data" + (f". No station values on {', '.join(blank)}" if blank else ""))]
    dim = {"data_type": term("time series"), "size": len(days), "typed_values": [string_var("date", days)]}
    obj = brick(f"hazen_hobo_WS1_daily_{days[0].replace('-', '')}_{days[-1].replace('-', '')}",
                "Daily wind speed, gust speed and air temperature statistics of the Area 2 weather station (WS1) and Y-12 daily rainfall, May to December 2019",
                "physical measurement", context, [dim], variables)
    report += [f"## {obj['name']}", "", f"- {len(days)} days {days[0]} to {days[-1]}; {len(variables)} variables; days without station values: {blank}; "
               f"rain total {sum(r[22] for r in rows if isnum(r[22])):.2f} in", ""]
    return obj, days


def main():
    oo.stage_validator()
    ab.load_ontology_names()
    ab.T["27 Well Survey"] = by_name("27 Well Survey", ("ENIGMA",))
    ab.T["elevation"] = by_name("elevation", ("ME",))
    for k in ("27 Well Survey", "elevation", "Hazen Lab", "Dominique Joyner", "salinity", "inch", "foot", "wind speed", "maximum"):
        print(f"  term check: {k} = {ab.T[k]} {ab.NAMES[ab.T[k]]}")
    if OUT.exists():
        raise FileExistsError(OUT)
    ab.OUT = OUT
    ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT = (OUT / d for d in ("json", "process", "check", "reports"))
    for d in (ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT):
        d.mkdir(parents=True)
    known = {r["sdt_sample_name"] for r in csv.DictReader((EXPORT / "sdt_sample.tsv").open(), delimiter="\t")}
    used = {r["ddt_ndarray_name"] for r in csv.DictReader((EXPORT / "ddt_ndarray.tsv").open(), delimiter="\t")}
    body, D = read_master()
    report = ["# 27 Well Survey field log: sonde brick v2, AODC and daily weather (2026-12-22)", ""]
    troll, _ = build_troll(body, known, report)
    aodc, aodc_names, a0, a1 = build_aodc(body, known, report)
    weather, days = build_weather(D, report)
    files = []
    for obj in (troll, aodc, weather):
        if obj["name"] in used:
            raise ValueError(obj["name"] + " exists")
        ab.write_brick(obj)
        files.append("json/" + obj["name"].replace(".hndarray", ".json"))
    campaign = f"27 Well Survey <{ab.T['27 Well Survey']}>"
    plan = [("Update Data", "process_update_data_27ws_field_log_20261222.tsv",
             [{"process": "Update Data <PROCESS:0000053>", "person": "John-Marc Chandonia <ENIGMA:0000057>", "campaign": campaign, "protocol": "null",
               "date_start": "2026-12-22", "date_end": "2026-12-22", "input_objects": "Generic: hazen_troll_27ws.hndarray", "output_objects": "Generic: " + troll["name"]}]),
            ("Assay Cell Counts", "process_assay_cell_counts_27ws_20261222.tsv",
             [{"process": "Assay Cell Counts <PROCESS:0000008>", "person": "Terry Hazen <ENIGMA:0000067>", "campaign": campaign, "protocol": "hazen-2016-aodc",
               "date_start": a0, "date_end": a1, "input_objects": ", ".join("Sample: " + n for n in aodc_names), "output_objects": "Generic: " + aodc["name"]}]),
            ("Assay Environment", "process_assay_environment_ws1_daily_20261222.tsv",
             [{"process": "Assay Environment <PROCESS:0000004>", "person": "Hazen Lab <ENIGMA:0000066>", "campaign": "Field Sampling <ENIGMA:0000095>", "protocol": "null",
               "date_start": days[0], "date_end": days[-1], "input_objects": "Location: WS1", "output_objects": "Generic: " + weather["name"]}])]
    lines = [f"toolx.upload_brick('{Path(f).name}')" for f in files]
    for ptype, pname, prow in plan:
        write_process(ab.PROCESS_OUT / pname, prow)
        files.append("process/" + pname)
        lines.append(f"toolx.upload_process('{ptype}', '{pname}')")
    (OUT / "files_to_import.txt").write_text("\n".join(files) + "\n")
    (OUT / "import_to_coral.py").write_text("\n".join(lines) + "\n")
    (ab.REPORT_OUT / "build_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
