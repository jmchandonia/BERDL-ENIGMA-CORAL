#!/usr/bin/env python3
"""Look up ontology terms for CORAL modelling.

usage:
  find_term.py <text or CURIE> [...]          search names and synonyms (case-insensitive substring), or show a CURIE
  find_term.py --children <CURIE>             list the direct children of a term
  find_term.py --next-id ME                   next free identifier for a prefix
  options: --ontologies DIR (default $CORAL_ONTOLOGIES or the installed directory)
           --all   also search the large ontologies (chebi, envo, ncbitaxon, go); by default only when asked
           --in <file stem>   search one ontology file only, e.g. --in chebi

For each term: identifier, name, scalar type, where it may be used (data variable, dimension, dimension variable,
property), permitted units, parents, synonyms, definition. Use the name exactly as printed in brick JSON.
"""
import os, re, sys, glob

LARGE = {"chebi", "envo", "ncbitaxon", "go", "tigr", "uo", "mixs"}


def parse(path):
    cur = None
    with open(path, errors="ignore") as h:
        for line in h:
            line = line.rstrip("\n")
            if line == "[Term]":
                if cur and "id" in cur:
                    yield cur
                cur = {"syn": [], "isa": [], "pv": {}, "xref": [], "file": os.path.basename(path)}
            elif line.startswith("[") and line.endswith("]"):
                if cur and "id" in cur:
                    yield cur
                cur = None
            elif cur is not None and ": " in line:
                k, v = line.split(": ", 1)
                if k == "id": cur["id"] = v.strip()
                elif k == "name": cur["name"] = v.strip()
                elif k == "def": cur["def"] = v
                elif k == "synonym":
                    m = re.match(r'"(.*?)"', v); cur["syn"].append(m.group(1) if m else v)
                elif k == "is_a": cur["isa"].append(v.split(" ! ")[0].strip())
                elif k == "xref": cur["xref"].append(v.split()[0])
                elif k == "is_obsolete": cur["obsolete"] = True
                elif k == "property_value":
                    m = re.match(r'(\S+) "(.*?)"', v)
                    if m: cur["pv"][m.group(1)] = m.group(2)
    if cur and "id" in cur:
        yield cur


def show(t, names):
    pv = t["pv"]
    roles = [r for r in ("data_variable", "dimension", "dimension_variable", "property") if pv.get("is_valid_" + r) == "true"]
    units = " ".join(filter(None, [pv.get("valid_units", ""), pv.get("valid_units_parent", "")]))
    print(f"{t['id']}  {t.get('name','')}   [{t['file']}]" + ("   OBSOLETE" if t.get("obsolete") else ""))
    if pv.get("data_type") or roles:
        print(f"    scalar type: {pv.get('data_type','-')}   usable as: {', '.join(roles) or '-'}" + ("   (microtype)" if pv.get("is_microtype") == "true" else ""))
    if units:
        print("    units: " + ", ".join(f"{u} {names.get(u,'')}".strip() for u in units.split()))
    if t["isa"]:
        print("    parents: " + ", ".join(f"{p} {names.get(p,'')}".strip() for p in t["isa"]))
    if t["syn"]:
        print("    synonyms: " + "; ".join(t["syn"][:8]))
    if t["xref"]:
        print("    xrefs: " + ", ".join(t["xref"][:8]))
    if t.get("def"):
        print("    def: " + t["def"][:300])


def main():
    args = sys.argv[1:]
    ont = os.environ.get("CORAL_ONTOLOGIES", "/home/coral/prod/data_import/ontologies")
    everything, only, children, next_id, queries = False, None, None, None, []
    while args:
        a = args.pop(0)
        if a == "--ontologies": ont = args.pop(0)
        elif a == "--all": everything = True
        elif a == "--in": only = args.pop(0)
        elif a == "--children": children = args.pop(0)
        elif a == "--next-id": next_id = args.pop(0)
        else: queries.append(a)
    if not (queries or children or next_id):
        print(__doc__); sys.exit(2)
    curie_q = [q for q in queries if re.fullmatch(r"[A-Za-z]+:[\w.]+", q)]
    need_large = everything or bool(only) or any(q.split(":")[0].lower() in ("chebi", "envo", "ncbitaxon", "go", "uo") for q in curie_q + ([children] if children else []))
    terms = {}
    for path in sorted(glob.glob(os.path.join(ont, "*.obo"))):
        stem = os.path.basename(path)[:-4]
        if only and stem != only: continue
        if not only and stem in LARGE and not need_large and stem != "uo": continue
        if stem in ("generics_demo", "chebi_stub_module", "uo_stub_module"): continue
        for t in parse(path):
            terms.setdefault(t["id"], t)
    names = {i: t.get("name", "") for i, t in terms.items()}
    if next_id:
        nums = [int(i.split(":")[1]) for i in terms if i.startswith(next_id + ":") and i.split(":")[1].isdigit()]
        print(f"{next_id}:{max(nums) + 1:07d}" if nums else f"no {next_id} terms found"); return
    if children:
        kids = sorted((t for t in terms.values() if children in t["isa"]), key=lambda t: t["id"])
        print(f"{len(kids)} children of {children} {names.get(children,'')}")
        for t in kids: show(t, names)
        return
    for q in queries:
        if q in terms:
            hits = [terms[q]]
        else:
            ql = q.lower()
            hits = [t for t in terms.values() if ql in t.get("name", "").lower() or any(ql in s.lower() for s in t["syn"])]
            hits.sort(key=lambda t: (t.get("name", "").lower() != ql, len(t.get("name", "")), t["id"]))
        print(f"== {q}: {len(hits)} term(s)" + ("" if need_large else "   (large ontologies not searched; add --all or --in chebi)"))
        for t in hits[:25]: show(t, names)
        if len(hits) > 25: print(f"   ... {len(hits) - 25} more")


if __name__ == "__main__":
    main()
