#!/usr/bin/env python3
"""One-time rebuild of the weather rows that came from the LI-COR exports (weather-exports-20261223).

Two reader bugs, found 2026-12-23, lost data from every 'licor export' row of
hazen_hobo_ws1, hazen_hobo_ws2 and hazen_hobo_ws3:

1. Masking.  An export row has one column per logger for the same measurement
   (a station's old and new logger).  cm_build.py kept the first candidate for
   a timestamp even when it was blank, so the blank column of one logger hid
   the other logger's value.  Lost: all of WS1 from 2019-04-23 to 2022-05-05,
   everything but rainfall at WS3 from 2022-05-09 to 2023-07-25, and 887 soil
   water values at WS2.
2. Thousands comma.  The exports write values of 1,000 and more as "1,001";
   parse_float returned None for them, so every solar radiation reading of
   1,000 W/m2 or more was blank.

Both are fixed (cm_build.py _accept; tools/build_continuous_monitoring_coral.py
parse_float and index_record).  This script replaces the export rows with the
rows staged by the fixed code:

  1. per table: counts the live 'licor export' rows and the other rows, and
     refuses to go on if any row mixes provenances;
  2. DELETEs the pure export rows;
  3. appends the staged rows with Loader.append, which skips every timestamp
     the table already has, so LI-COR API rows win over the export as in a
     full build;
  4. checks: other rows untouched, no export row shares a timestamp with an
     API row, no duplicate timestamps, export rows equal the rows appended and
     are not fewer than before; refreshes table_metadata; records the run.

Re-runnable: after a failure between a DELETE and the end of its append, run
again with --resume TABLE[,TABLE] naming the tables already deleted.

    fix_weather_exports_20261223.py --staging <dir from cm_build.py --mode backfill --exports-only --no-state> [--dry-run]

Run through run_daily.sh --exec (proxy chain up, daily lock held).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import cm_common as cm
import cm_load

RUN_ID = "weather-exports-20261223"
TABLES = ["hazen_hobo_ws1", "hazen_hobo_ws2", "hazen_hobo_ws3"]
EXPORT = "licor export"
SOLAR = "solar_radiation_watt_per_square_meter"


def connect(token: str, wait: int = 300):
    deadline = time.monotonic() + wait
    while True:
        try:
            spark = cm_load.spark_session(token)
            spark.sql("SELECT 1").collect()
            return spark
        except Exception as exc:
            if time.monotonic() > deadline:
                raise
            print(f"Spark Connect not ready ({exc!r}); retrying", flush=True)
            time.sleep(15)


def count(spark, sql: str) -> int:
    return int(spark.sql(sql).collect()[0][0])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", default="", help="comma-separated tables whose export rows an earlier failed run already deleted")
    args = parser.parse_args()
    resume = {t for t in args.resume.split(",") if t}

    manifest = json.loads((args.staging / "manifest.json").read_text())
    if manifest.get("mode") != "backfill" or "licor_export_naive_timestamps" not in manifest.get("stats", {}):
        sys.exit(f"{args.staging} is not a cm_build.py --mode backfill --exports-only staging")
    staged_info = {}
    for table in TABLES:
        info = manifest["tables"].get(table)
        if not info:
            sys.exit(f"{args.staging} has no {table} table")
        frame = pd.read_csv(args.staging / info["tsv"], sep="\t", dtype=str, keep_default_na=False, usecols=lambda c: c in (SOLAR, "provenance"))
        solar_big = int((pd.to_numeric(frame[SOLAR], errors="coerce") >= 1000).sum()) if SOLAR in frame else 0
        if not solar_big:
            sys.exit(f"staged {table} has no solar radiation of 1,000 W/m2 or more: the staging was not built with the fixed reader")
        if set(frame["provenance"]) != {EXPORT}:
            sys.exit(f"staged {table} holds rows that are not from an export")
        staged_info[table] = (info, solar_big)
        print(f"staged {table}: {info['rows']} rows, {info['first_timestamp']} .. {info['last_timestamp']}; {solar_big} solar readings >= 1000")

    cm.load_env_file(cm.credentials_file())
    spark = connect(os.environ["KBASE_AUTH_TOKEN"])
    ns = ".".join(f"`{p}`" for p in cm.NAMESPACE.split("."))
    ts = cm.TIMESTAMP_COLUMN
    if count(spark, f"SELECT count(*) FROM {ns}.ingest_runs WHERE ingest_run_id = '{RUN_ID}'"):
        sys.exit(f"{RUN_ID} is already recorded in ingest_runs; refusing to apply it twice")

    started = datetime.now(timezone.utc)
    details: dict = {"staging": str(args.staging), "tables": {}}
    before = {}
    for table in TABLES:
        target = f"{ns}.`{table}`"
        export_before = count(spark, f"SELECT count(*) FROM {target} WHERE provenance = '{EXPORT}'")
        other_before = count(spark, f"SELECT count(*) FROM {target} WHERE provenance <> '{EXPORT}'")
        mixed = count(spark, f"SELECT count(*) FROM {target} WHERE provenance LIKE '%{EXPORT}%' AND provenance <> '{EXPORT}'")
        solar_before = count(spark, f"SELECT count(*) FROM {target} WHERE provenance = '{EXPORT}' AND {SOLAR} >= 1000")
        try:
            snap = spark.sql(f"SELECT snapshot_id FROM {target}.snapshots ORDER BY committed_at DESC LIMIT 1").collect()
            snapshot = str(snap[0][0]) if snap else None
        except Exception as exc:
            snapshot = f"unavailable ({exc.__class__.__name__})"
        before[table] = (export_before, other_before)
        details["tables"][table] = {"export_rows_before": export_before, "other_rows_before": other_before, "snapshot_before": snapshot,
                                    "staged_rows": staged_info[table][0]["rows"]}
        print(f"live {table}: {export_before} export rows ({solar_before} with solar >= 1000), {other_before} other rows, {mixed} mixed; snapshot {snapshot}")
        if mixed:
            sys.exit(f"{table}: rows mixing export and other provenance exist; this script only handles pure export rows")
        if table in resume and export_before:
            sys.exit(f"--resume names {table} but it still has export rows (the DELETE did not happen)")
        if table not in resume and not export_before and table != "hazen_hobo_ws1":
            sys.exit(f"{table} has no export rows; use --resume {table} only after a failed earlier run")
        if solar_before:
            sys.exit(f"{table} already has export rows with solar >= 1000: it looks rebuilt already")

    if args.dry_run:
        for table in TABLES:
            print(f"[dry-run] {table}: would delete {before[table][0]} export rows and append the {staged_info[table][0]['rows']} staged rows "
                  f"(skipping timestamps the {before[table][1]} other rows have)")
        return

    loader = cm_load.Loader(spark, RUN_ID, False)
    all_ok = True
    total_staged = total_appended = 0
    for table in TABLES:
        info = staged_info[table][0]
        target = f"{ns}.`{table}`"
        columns = list(info["columns"])
        if table not in resume:
            spark.sql(f"DELETE FROM {target} WHERE provenance = '{EXPORT}'")
            left = count(spark, f"SELECT count(*) FROM {target} WHERE provenance = '{EXPORT}'")
            print(f"{table}: deleted the export rows; {left} remain")
            if left:
                sys.exit(f"{table}: DELETE left export rows behind; stopping before the append")
        loader.ensure_table(table, columns, info["metadata"]["description"], loader.existing_tables())
        t0 = time.monotonic()
        staged, appended = loader.append(table, args.staging / info["tsv"], columns)
        total_staged += staged
        total_appended += appended
        print(f"{table}: appended {appended} of {staged} staged rows ({staged - appended} skipped as already present) in {time.monotonic() - t0:.0f}s")
        export_after = count(spark, f"SELECT count(*) FROM {target} WHERE provenance = '{EXPORT}'")
        other_after = count(spark, f"SELECT count(*) FROM {target} WHERE provenance <> '{EXPORT}'")
        overlap = count(spark, f"SELECT count(*) FROM {target} e JOIN {target} a ON a.{ts} = e.{ts} WHERE e.provenance = '{EXPORT}' AND a.provenance <> '{EXPORT}'")
        dups = count(spark, f"SELECT count(*) FROM (SELECT {ts} FROM {target} GROUP BY {ts} HAVING count(*) > 1)")
        solar_after = count(spark, f"SELECT count(*) FROM {target} WHERE provenance = '{EXPORT}' AND {SOLAR} >= 1000")
        checks = {
            "other_rows_unchanged": other_after == before[table][1],
            "no_export_api_overlap": overlap == 0,
            "no_duplicate_timestamps": dups == 0,
            "export_rows_equal_appended": export_after == appended or table in resume,
            "export_rows_not_fewer": export_after >= before[table][0],
            "solar_1000_restored": solar_after > 0,
        }
        details["tables"][table].update({"export_rows_after": export_after, "other_rows_after": other_after, "rows_appended": appended,
                                         "rows_skipped_as_present": staged - appended, "solar_1000_after": solar_after, "checks": checks})
        print(f"{table}: export rows {before[table][0]} -> {export_after}; other rows {other_after}; overlap {overlap}; duplicates {dups}; solar >= 1000: {solar_after}")
        for name, ok in checks.items():
            print(f"  {name}: {'ok' if ok else 'CHECK'}")
        all_ok = all_ok and all(checks.values())
    if not all_ok:
        sys.exit("a check failed; nothing recorded in ingest_runs (the append is dedup-safe: investigate, then re-run with --resume)")

    loader.write_table_metadata({}, loader.existing_tables())
    loader.record_run(
        {
            "ingest_run_id": RUN_ID, "mode": "correction",
            "started_at": pd.Timestamp(started), "finished_at": pd.Timestamp.now(tz="UTC"), "status": "ok",
            "tables_loaded": len(TABLES), "rows_staged": total_staged, "rows_appended": total_appended,
            "details": json.dumps({"correction": "the rows of hazen_hobo_ws1, hazen_hobo_ws2 and hazen_hobo_ws3 that come from the LI-COR exports were rebuilt after two "
                                   "reader fixes: a blank export column no longer hides the other logger's value for the same measurement (all of WS1 from "
                                   "2019-04-23 to 2022-05-05 and everything but rainfall at WS3 from 2022-05-09 to 2023-07-25 had been lost), and values the "
                                   "export writes with a thousands comma are read (solar radiation of 1,000 W/m2 and more had been blank). Rows from the "
                                   "LI-COR API were untouched and win where the two overlap", **details}),
        },
        loader.existing_tables(),
    )
    print(f"recorded {RUN_ID} in ingest_runs; table_metadata refreshed")


if __name__ == "__main__":
    main()
