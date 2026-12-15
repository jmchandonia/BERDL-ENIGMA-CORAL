#!/usr/bin/env python3
"""Write the CORAL in-place rename scripts for metagenome bins batch 1 from rename/rename_map.tsv.

  rename/01_preflight.py   read-only: every record exists with the expected old name (and link), no new name is
                           taken, the name index agrees, every bin's assembly is one being renamed, nothing else in
                           CORAL holds these names. Run with skills/update-coral/scripts/coral_kernel.py.
  rename/02_rename.py      the change: repeats the preflight, saves the records, then for each record sets the new
                           name (and link), updates the name index, and sets each bin's `assembly` to the assembly's
                           new name; every write is guarded by the expected old value. Run with run_long.py after
                           the user's approval.
The plan is embedded in the scripts, so nothing needs to be staged for the preflight.
usage: build_batch1_rename_scripts.py <package dir>
"""
import csv, json, sys
from pathlib import Path

pkg = Path(sys.argv[1])
rows = list(csv.DictReader((pkg / "rename/rename_map.tsv").open(), delimiter="\t"))
plan = [[r["type"], r["id"], r["old_name"], r["new_name"], r["old_link"], r["new_link"]] for r in rows]
asm = {r["old_name"]: r["new_name"] for r in rows if r["type"] == "Assembly"}
COMMON = '''from coral.dataprovider import DataProvider
from coral import toolx
from coral import services
import json, collections
services._init_services()
A = services.arango_service
PLAN = json.loads(%r)
ASM = json.loads(%r)          # assembly old name -> new name, for the bins' assembly field

def preflight():
    problems = []; docs = {}
    for t in ("Reads", "Assembly", "Bin"):
        keys = [p[1] for p in PLAN if p[0] == t]
        got = {d["_key"]: d for d in A.find("FOR d IN @@c FILTER d._key IN @k RETURN d", {"@c": "SDT_" + t, "k": keys}, size=100000)}
        names = set(A.find("FOR d IN @@c RETURN d.name", {"@c": "SDT_" + t}, size=1000000))
        index = {d["pk_id"]: d["upk_id"] for d in A.find("FOR d IN SYS_ObjectTypeID FILTER d.type_name == @t AND d.pk_id IN @k RETURN d", {"t": t, "k": keys}, size=100000)}
        for _, k, old, new, old_link, new_link in [p for p in PLAN if p[0] == t]:
            d = got.get(k)
            if d is None: problems.append(("missing record", k)); continue
            if d["name"] != old: problems.append(("unexpected name", k, old, d["name"]))
            if old_link and d.get("link") != old_link: problems.append(("unexpected link", k, d.get("link")))
            if new in names: problems.append(("new name taken", k, new))
            if index.get(k) != old: problems.append(("name index differs", k, index.get(k)))
            if t == "Bin" and d.get("assembly") not in ASM: problems.append(("bin on an assembly not being renamed", k, d.get("assembly")))
        docs[t] = got
    new = [p[3] for p in PLAN]
    if len(new) != len(set((p[0], p[3]) for p in PLAN)): problems.append(("duplicate new names",))
    # bins of these assemblies that are NOT in the plan would be left pointing at an old assembly name
    extra = A.find("FOR b IN SDT_Bin FILTER b.assembly IN @a AND b._key NOT IN @k RETURN [b._key, b.name, b.assembly]", {"a": list(ASM), "k": [p[1] for p in PLAN if p[0] == "Bin"]}, size=100000)
    if extra: problems.append(("bins outside the plan on these assemblies", len(extra), extra[:3]))
    # (a probe on 2026-12-15 found these names only in SDT_Reads, SDT_Assembly, SDT_Bin and the name index)
    return problems, docs
''' % (json.dumps(plan), json.dumps(asm))

(pkg / "rename/01_preflight.py").write_text('''# Read-only preflight for the batch 1 in-place rename (see README). Run with coral_kernel.py.
''' + COMMON + '''
problems, docs = preflight()
print("plan:", dict(collections.Counter(p[0] for p in PLAN)), "| records found:", {t: len(v) for t, v in docs.items()})
print("problems:", len(problems)); [print("  ", p) for p in problems[:20]]
ids = ["SDT_" + p[0] + "/" + p[1] for p in PLAN]
procs = A.find("RETURN [LENGTH(FOR p IN SYS_ProcessInput FILTER p._from IN @i OR p._to IN @i RETURN 1), LENGTH(FOR p IN SYS_ProcessOutput FILTER p._from IN @i OR p._to IN @i RETURN 1)]", {"i": ids})
print("process input / output links to these records (kept, by id):", procs)
''')

(pkg / "rename/02_rename.py").write_text('''# In-place rename for metagenome bins batch 1. CHANGES CORAL. Run with run_long.py only after the user approved it.
''' + COMMON + '''
DIR = "/home/coral/prod/data_import/data/"
problems, docs = preflight()
print("preflight problems:", len(problems), problems[:10])
if problems: raise RuntimeError("preflight failed; nothing written")
before = {t: v for t, v in docs.items()}
before["index"] = A.find("FOR d IN SYS_ObjectTypeID FILTER d.type_name IN ['Reads', 'Assembly', 'Bin'] AND d.pk_id IN @k RETURN d", {"k": [p[1] for p in PLAN]}, size=100000)
json.dump(before, open(DIR + "metagenome_bins_batch1_records_before_20261215.json", "w"), indent=1, sort_keys=True)
print("saved the records and index entries to", DIR + "metagenome_bins_batch1_records_before_20261215.json")
REN = """LET doc = DOCUMENT(CONCAT(@c, "/", @key))
LET taken = LENGTH(FOR t IN @@c FILTER t.name == @new RETURN 1)
FILTER doc != null AND doc.name == @old AND taken == 0
UPDATE doc WITH @set IN @@c OPTIONS { mergeObjects: true, ignoreRevs: false }
RETURN NEW.name"""
IDX = """FOR d IN SYS_ObjectTypeID FILTER d.type_name == @t AND d.pk_id == @key AND d.upk_id == @old
UPDATE d WITH { upk_id: @new } IN SYS_ObjectTypeID RETURN NEW.upk_id"""
done = collections.Counter()
for t, k, old, new, old_link, new_link in PLAN:
    s = {"name": new}
    if new_link: s["link"] = new_link
    if t == "Bin": s["assembly"] = ASM[docs["Bin"][k]["assembly"]]
    r = A.find(REN, {"c": "SDT_" + t, "@c": "SDT_" + t, "key": k, "old": old, "new": new, "set": s})
    if r != [new]: raise RuntimeError("rename failed at %s %s: %r (done so far %s)" % (t, k, r, dict(done)))
    r = A.find(IDX, {"t": t, "key": k, "old": old, "new": new})
    if r != [new]: raise RuntimeError("name index update failed at %s %s: %r (done so far %s)" % (t, k, r, dict(done)))
    done[t] += 1
print("renamed:", dict(done))
ok = 0
for t in ("Reads", "Assembly", "Bin"):
    now = {d["_key"]: d for d in A.find("FOR d IN @@c FILTER d._key IN @k RETURN d", {"@c": "SDT_" + t, "k": [p[1] for p in PLAN if p[0] == t]}, size=100000)}
    idx = {d["pk_id"]: d["upk_id"] for d in A.find("FOR d IN SYS_ObjectTypeID FILTER d.type_name == @t AND d.pk_id IN @k RETURN d", {"t": t, "k": list(now)}, size=100000)}
    for _, k, old, new, old_link, new_link in [p for p in PLAN if p[0] == t]:
        d = now[k]; good = d["name"] == new and idx.get(k) == new and (not new_link or d["link"] == new_link) and (t != "Bin" or d["assembly"] in ASM.values())
        ok += good
print("records verified after the change:", ok, "of", len(PLAN))
print("bins still naming an old assembly:", A.find("RETURN LENGTH(FOR b IN SDT_Bin FILTER b.assembly IN @a RETURN 1)", {"a": list(ASM)})[0])
''')
print("wrote", len(plan), "renames;", len(asm), "assemblies")
