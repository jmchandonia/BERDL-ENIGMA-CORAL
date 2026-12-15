#!/usr/bin/env python3
"""Apply the shotgun_metagenomics restructure planned by plan_edr_metagenome_restructure.py.

Run in the area's directory (on dipa: /data/edr/shotgun_metagenomics; then the same on niya):

    apply_edr_metagenome_restructure.py <plan dir>            # dry run: checks everything, moves nothing
    apply_edr_metagenome_restructure.py <plan dir> --apply

<plan dir> holds moves.tsv and manifest_new.tsv. Before moving anything it checks that every source file exists,
no destination exists, the current manifest differs from the planned one only in File Name on the planned rows, and
all moves stay on one filesystem (so each is a rename, not a copy). With --apply it renames the files, removes the
emptied reads/ folders, saves the manifest as manifest-<yymmdd>-before-restructure.tsv and installs the new one.
A second run reports the moves already done and does nothing more.
"""
import csv, os, shutil, sys, time


def main():
    if len(sys.argv) < 2 or not os.path.exists("manifest.tsv"): sys.exit(__doc__)
    plan, apply = sys.argv[1], "--apply" in sys.argv
    moves = list(csv.DictReader(open(f"{plan}/moves.tsv"), delimiter="\t"))
    done = [m for m in moves if not os.path.exists(m["from"]) and os.path.exists(m["to"])]
    todo = [m for m in moves if os.path.exists(m["from"]) and not os.path.exists(m["to"])]
    bad = [m for m in moves if m not in done and m not in todo]
    dev = {os.stat(os.path.dirname(m["from"])).st_dev for m in todo} | {os.stat(".").st_dev}
    old = list(csv.reader(open("manifest.tsv"), delimiter="\t")); new = list(csv.reader(open(f"{plan}/manifest_new.tsv"), delimiter="\t"))
    planned = {m["from"]: m["to"] for m in moves}
    same_manifest = old == new
    drift = [] if same_manifest else [o for o, n in zip(old, new) if o != n and not (o[:3] + o[4:] == n[:3] + n[4:] and planned.get(o[3]) == n[3])]
    if len(old) != len(new) and not same_manifest: drift.append(["row count", len(old), len(new)])
    print(f"{len(moves)} moves planned: {len(done)} already done, {len(todo)} to do, {len(bad)} in an unexpected state")
    print(f"manifest: {'already the new one' if same_manifest else 'differs from the plan only as planned' if not drift else 'HAS DRIFTED from the plan: ' + str(drift[:3])}")
    for m in bad[:10]: print("  UNEXPECTED:", m["from"], "->", m["to"])
    if bad or drift or len(dev) != 1: sys.exit("not safe to apply; re-run the planner against the current area")
    if not apply:
        for m in todo[:4]: print("  would move", m["from"], "->", m["to"])
        print("dry run; nothing moved. Add --apply."); return
    for m in todo:
        os.makedirs(os.path.dirname(m["to"]), exist_ok=True); os.rename(m["from"], m["to"])
    for d in sorted({os.path.dirname(m["from"]) for m in moves if "/reads/" in m["from"]}):
        for x in (d, os.path.dirname(d)):
            if os.path.isdir(x) and not os.listdir(x): os.rmdir(x)
    if not same_manifest:
        shutil.copy2("manifest.tsv", f"manifest-{time.strftime('%y%m%d')}-before-restructure.tsv")
        tmp = "manifest.tsv.new"; shutil.copy(f"{plan}/manifest_new.tsv", tmp); os.replace(tmp, "manifest.tsv")
    missing = [r[3] for r in new[1:] if not os.path.exists(r[3])]
    print(f"moved {len(todo)} files; manifest installed; manifest files missing afterwards: {len(missing)}")


if __name__ == "__main__":
    main()
