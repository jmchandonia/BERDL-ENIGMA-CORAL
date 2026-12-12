#!/usr/bin/env python3
"""Look up ontology terms for CORAL modelling.

usage:
  find_term.py <text or CURIE> [...]          search names and synonyms (case-insensitive substring), or show a CURIE
  find_term.py --children <CURIE>             list the direct children of a term
  find_term.py --next-id ME                   next free identifier for a prefix
  find_term.py --list <file stem>             every term of one ontology file, one line each
                                              (e.g. data_type_ontology, process_ontology, enigma_specific_ontology)
  options: --ontologies DIR (default $CORAL_ONTOLOGIES or the installed directory)
           --all   also search the large ontologies (chebi, envo, ncbitaxon, go); by default only when asked
           --in <file stem>   search one ontology file only, e.g. --in chebi

For each term: identifier, name, scalar type, where it may be used (data variable, dimension, dimension variable,
property), permitted units, parents, synonyms, definition. Use the name exactly as printed in brick JSON.

Units are printed two ways. "units:" lists the units the term accepts. "unit class (children only):" names a class
whose CHILDREN are accepted; the class itself is rejected by the validator. Unit names are taken from
unit_standalone.obo, the file the validator reads.
Settings: the ontology directory is --ontologies, else $CORAL_ONTOLOGIES, else CORAL_ONTOLOGIES in the .env file of
the repository this skill lives in, else the installed directory.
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


def default_ontologies():
    if os.environ.get("CORAL_ONTOLOGIES"):
        return os.environ["CORAL_ONTOLOGIES"]
    env = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".env")
    if os.path.exists(env):
        for line in open(env):
            if line.startswith("CORAL_ONTOLOGIES="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "/home/coral/prod/data_import/ontologies"


KIDS = {}


def show(t, names):
    pv = t["pv"]
    roles = [r for r in ("data_variable", "dimension", "dimension_variable", "property") if pv.get("is_valid_" + r) == "true"]
    print(f"{t['id']}  {t.get('name','')}   [{t['file']}]" + ("   OBSOLETE" if t.get("obsolete") else ""))
    if pv.get("data_type") or roles:
        print(f"    scalar type: {pv.get('data_type','-')}   usable as: {', '.join(roles) or '-'}" + ("   (microtype)" if pv.get("is_microtype") == "true" else ""))
    if pv.get("valid_units"):
        print("    units: " + ", ".join(f"{u} {names.get(u,'')}".strip() for u in pv["valid_units"].split()))
    for cls in pv.get("valid_units_parent", "").split():
        kids = sorted(KIDS.get(cls, []))
        print(f"    unit class (children only): {cls} {names.get(cls,'')} -> " + (", ".join(f"{k} {names.get(k,'')}" for k in kids[:40]) or "no children found"))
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
    ont = default_ontologies()
    everything, only, children, next_id, listing, queries = False, None, None, None, None, []
    while args:
        a = args.pop(0)
        if a == "--ontologies": ont = args.pop(0)
        elif a == "--all": everything = True
        elif a == "--in": only = args.pop(0)
        elif a == "--children": children = args.pop(0)
        elif a == "--next-id": next_id = args.pop(0)
        elif a == "--list": listing = only = args.pop(0)
        else: queries.append(a)
    if not (queries or children or next_id or listing):
        print(__doc__); sys.exit(2)
    curie_q = [q for q in queries if re.fullmatch(r"[A-Za-z]+:[\w.]+", q)]
    need_large = everything or bool(only) or any(q.split(":")[0].lower() in ("chebi", "envo", "ncbitaxon", "go", "uo") for q in curie_q + ([children] if children else []))
    terms = {}
    paths = sorted(glob.glob(os.path.join(ont, "*.obo")), key=lambda p: (os.path.basename(p) != "unit_standalone.obo", p))
    if not paths:
        sys.exit(f"no .obo files in {ont}")
    for path in paths:
        stem = os.path.basename(path)[:-4]
        if only and stem != only and not stem.startswith("unit"): continue
        if not only and stem in LARGE and not need_large and stem != "uo": continue
        if stem in ("generics_demo", "chebi_stub_module", "uo_stub_module"): continue
        for t in parse(path):
            terms.setdefault(t["id"], t)
    names = {i: t.get("name", "") for i, t in terms.items()}
    for t in terms.values():
        for par in t["isa"]:
            KIDS.setdefault(par, []).append(t["id"])
    if listing:
        rows = sorted((t for t in terms.values() if t["file"] == listing + ".obo"), key=lambda t: t["id"])
        print(f"{len(rows)} terms in {listing}.obo")
        for t in rows:
            par = ", ".join(names.get(x, x) for x in t["isa"])
            print(f"{t['id']}\t{t.get('name','')}" + (f"\t(under: {par})" if par else "") + ("\tOBSOLETE" if t.get("obsolete") else ""))
        return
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
            hits = [t for t in terms.values() if (not only or t["file"] == only + ".obo") and (ql in t.get("name", "").lower() or any(ql in s.lower() for s in t["syn"]))]
            hits.sort(key=lambda t: (t.get("name", "").lower() != ql, len(t.get("name", "")), t["id"]))
        print(f"== {q}: {len(hits)} term(s)" + ("" if need_large else "   (large ontologies not searched; add --all or --in chebi)"))
        cap = 25 if need_large and not only else 100
        for t in hits[:cap]: show(t, names)
        if len(hits) > cap: print(f"   ... {len(hits) - cap} more; narrow the search, or use --list <file stem>")


if __name__ == "__main__":
    main()
