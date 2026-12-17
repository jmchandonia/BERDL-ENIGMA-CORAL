#!/usr/bin/env python3
"""One-off, after the shotgun area was reorganised by source (2026-12): give existing mapping results their new
unit id where they are still valid, so they are not recomputed.

A result OLD_vs_index_NNN.psl (with its .log) is valid for a current unit NEW when NEW has exactly one raw library
and the log shows the PSL was made from exactly that library's two read files. Such files are renamed to
NEW_vs_index_NNN.psl/.log. Nothing else is touched: results of ids that are no longer units stay where they are
and are ignored by the pipeline.

    carry_over_psl_to_sources.py --edr <EDR root> [--apply]
"""
import argparse, os, re, sys
from pathlib import Path
from pipeline_common import mapping_units

ap = argparse.ArgumentParser(); ap.add_argument("--edr", required=True); ap.add_argument("--apply", action="store_true")
args = ap.parse_args()
edr = Path(args.edr); psl_dir = edr / "shotgun_metagenomics" / "mapped_psl"
units = mapping_units(edr)
by_old = {}
for f in os.listdir(psl_dir):
    m = re.fullmatch(r"(.+)_vs_(index_\d+)\.log", f)
    if m: by_old.setdefault(m.group(1), []).append(m.group(2))
todo = []
for unit, info in sorted(units.items()):
    old = info["dir"].split("/")[0]
    if old == unit or len(info["pairs"]) != 1 or old not in by_old: continue
    want = {p.name for p in info["pairs"][0]}
    for idx in sorted(by_old[old]):
        log = psl_dir / f"{old}_vs_{idx}.log"; psl = psl_dir / f"{old}_vs_{idx}.psl"
        line = next((l for l in log.open(errors="replace") if l.startswith("Bowtie2:")), "")
        got = {Path(x).name for x in re.findall(r"[^\s,]+\.fastq\.gz", line)}
        new_psl = psl_dir / f"{unit}_vs_{idx}.psl"
        if got == want and psl.is_file() and not new_psl.exists():
            todo.append((psl, new_psl, log, psl_dir / f"{unit}_vs_{idx}.log"))
per = {}
for psl, new_psl, _, _ in todo: per[new_psl.name.split("_vs_")[0]] = per.get(new_psl.name.split("_vs_")[0], 0) + 1
print(f"{len(todo)} results to carry over for {len(per)} units")
for u, n in sorted(per.items()): print(f"  {units[u]['dir'].split('/')[0]} -> {u}\t{n}")
if args.apply:
    for psl, new_psl, log, new_log in todo:
        os.rename(log, new_log); os.rename(psl, new_psl)
    print("renamed", len(todo), "PSL files and their logs")
