#!/usr/bin/env python3
"""Finish registering the staged KBase batch in the EDR (run on dipa in shotgun_metagenomics after the copy).

    finalize_chivian_2022_kbase.py <package dir> <staged sizes tsv> [--apply]

Checks that every staged file is present with the staged size and that every file named in the batch's manifest
rows exists; with --apply appends the manifest rows that are not there yet (only if all checks pass) and takes the
dated read-only manifest snapshot. Nothing is overwritten.
"""
import csv, os, shutil, sys, time
pkg, sizes, apply = sys.argv[1], sys.argv[2], "--apply" in sys.argv
want = [l.rstrip("\n").split("\t") for l in open(sizes)]
missing = [p for p, s in want if not os.path.exists(p)]
differ = [p for p, s in want if os.path.exists(p) and os.path.getsize(p) != int(s)]
rows = list(csv.reader(open(f"{pkg}/edr/manifest_rows.tsv"), delimiter="\t"))[1:]
nofile = [r[3] for r in rows if not os.path.exists(r[3])]
have = {tuple(r) for r in csv.reader(open("manifest.tsv"), delimiter="\t")}
new = [r for r in rows if tuple(r) not in have]
parts = [os.path.join(d, f) for d, _, fs in os.walk(".") for f in fs if f.endswith(".part") or ".fastq.gz." in f]
print(f"staged files: {len(want)}; missing here: {len(missing)}; size differs: {len(differ)}; partial files: {len(parts)}")
print(f"manifest rows in the batch: {len(rows)}; files missing: {len(nofile)}; rows still to append: {len(new)}")
for x in (missing + differ + nofile + parts)[:10]: print("  PROBLEM", x)
if missing or differ or nofile or parts: sys.exit("not complete; nothing changed")
if not apply: sys.exit(0)
if new:
    with open("manifest.tsv", "a", newline="") as h: csv.writer(h, delimiter="\t", lineterminator="\n").writerows(new)
snap = f"manifest-{time.strftime('%y%m%d')}.tsv"
if not os.path.exists(snap):
    shutil.copy2("manifest.tsv", snap); os.chmod(snap, 0o444)
n = sum(1 for _ in open("manifest.tsv")) - 1
print(f"appended {len(new)} rows; manifest has {n} rows; snapshot {snap}")
