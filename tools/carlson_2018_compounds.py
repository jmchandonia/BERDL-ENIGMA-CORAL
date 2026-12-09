"""Compound -> ontology term mapping shared by the Carlson et al. 2018 builders.

Order: (1) the ChEBI mapping already used by the high-throughput growth bricks, (2) a ChEBI term carrying the compound's
CAS number in CORAL's ChEBI, (3) three ChEBI terms found by name, (4) a COMO "molecules not in ChEBI" term
(coral_import/ontology_update_20261209_compounds). Names are matched ignoring case and spaces.
"""
from __future__ import annotations

import re

# (normalized COMO name, database/paper spellings, CAS, linked ChEBI ids, related-name synonyms)
AL, CD, CR, CO, CU, MN, NI, ZN, NTA = "CHEBI:28984", "CHEBI:22977", "CHEBI:28073", "CHEBI:27638", "CHEBI:28694", "CHEBI:18291", "CHEBI:28112", "CHEBI:27363", "CHEBI:44557"
COMO_TERMS = [
    ("ME:0000533", "aluminum-NTA", ["Aluminum-NTA"], None, [AL, NTA], ["aluminium nitrilotriacetate"], "Aluminium complex of nitrilotriacetic acid (NTA), prepared to keep the metal soluble."),
    ("ME:0000534", "cadmium-NTA", ["Cadmium-NTA"], None, [CD, NTA], ["cadmium nitrilotriacetate"], "Cadmium complex of nitrilotriacetic acid (NTA)."),
    ("ME:0000535", "chromium-NTA", ["Chromium-NTA"], None, [CR, NTA], ["chromium nitrilotriacetate"], "Chromium complex of nitrilotriacetic acid (NTA)."),
    ("ME:0000536", "cobalt-NTA", ["Cobalt-NTA"], None, [CO, NTA], ["cobalt nitrilotriacetate"], "Cobalt complex of nitrilotriacetic acid (NTA)."),
    ("ME:0000537", "copper-NTA", ["Copper-NTA"], None, [CU, NTA], ["copper nitrilotriacetate"], "Copper complex of nitrilotriacetic acid (NTA)."),
    ("ME:0000538", "manganese-NTA", ["Manganese-NTA"], None, [MN, NTA], ["manganese nitrilotriacetate"], "Manganese complex of nitrilotriacetic acid (NTA)."),
    ("ME:0000539", "nickel-NTA", ["Nickel-NTA"], None, [NI, NTA], ["nickel nitrilotriacetate"], "Nickel complex of nitrilotriacetic acid (NTA)."),
    ("ME:0000540", "zinc-NTA", ["Zinc-NTA"], None, [ZN, NTA], ["zinc nitrilotriacetate"], "Zinc complex of nitrilotriacetic acid (NTA)."),
    ("ME:0000541", "gold(III) chloride hydrate", ["gold (III) chloride hydrate"], "27988-77-8", ["CHEBI:30076"], ["gold trichloride"], "Hydrate of gold trichloride (CHEBI:30076); ChEBI has only the anhydrous compound."),
    ("ME:0000542", "lithium chloride hydrate", ["Lithium chloride hydrate"], "85144-11-2", ["CHEBI:48607"], ["lithium chloride"], "Hydrate of lithium chloride (CHEBI:48607); ChEBI has only the anhydrous compound."),
    ("ME:0000543", "potassium tellurite hydrate", ["Potassium tellurite hydrate"], "123333-66-4", ["CHEBI:75248"], ["potassium tellurite"], "Hydrate of potassium tellurite (CHEBI:75248); ChEBI has only the anhydrous compound."),
    ("ME:0000544", "sodium perchlorate monohydrate", ["Sodium perchlorate monohydrate"], "7791-07-3", ["CHEBI:132103"], ["sodium perchlorate"], "Monohydrate of sodium perchlorate (CHEBI:132103); ChEBI has only the anhydrous compound."),
    ("ME:0000545", "bismuth(III) chloride", ["bismuth(III) chloride"], "7787-60-2", [], ["bismuth trichloride", "BiCl3"], "Bismuth(III) chloride."),
    ("ME:0000546", "europium(III) chloride", ["Europium(III) chloride"], "10025-76-0", [], ["europium trichloride", "EuCl3"], "Europium(III) chloride."),
    ("ME:0000547", "gallium(III) chloride", ["Gallium(III) chloride", "Gallium(III)chloride"], "13450-90-3", [], ["gallium trichloride", "GaCl3"], "Gallium(III) chloride."),
    ("ME:0000548", "platinum(IV) chloride", ["platinum (IV) chloride"], "13454-96-1", [], ["platinum tetrachloride", "PtCl4"], "Platinum(IV) chloride."),
    ("ME:0000549", "vanadium(III) chloride", ["vanadium chloride"], "7718-98-1", [], ["vanadium trichloride", "VCl3"], "Vanadium(III) chloride."),
    ("ME:0000550", "potassium hexahydroxoantimonate", ["potassium hexahydroxoantimonate"], "12208-13-8", [], ["potassium hexahydroxoantimonate(V)"], "Potassium hexahydroxoantimonate(V)."),
    ("ME:0000551", "potassium tellurate hydrate", ["potassium tellurate hydrate"], "314041-10-6", [], ["potassium tellurate"], "Hydrate of potassium tellurate."),
    ("ME:0000552", "sodium hypophosphite monohydrate", ["Sodium hypophosphite monohydrate"], "10039-56-2", [], ["sodium phosphinate monohydrate", "sodium hypophosphite"], "Monohydrate of sodium hypophosphite (sodium phosphinate)."),
    ("ME:0000553", "sodium phosphite dibasic pentahydrate", ["Sodium phosphite dibasic pentahydrate"], "13517-23-2", [], ["disodium phosphonate pentahydrate", "sodium phosphite"], "Pentahydrate of disodium phosphite (disodium phosphonate)."),
    ("ME:0000554", "sodium pyrophosphate dibasic", ["Sodium pyrophosphate dibasic"], "7758-16-9", [], ["disodium dihydrogen diphosphate", "disodium pyrophosphate"], "Disodium dihydrogen diphosphate (ChEBI has only the tetrasodium salt)."),
    ("ME:0000555", "sodium thiophosphate tribasic hydrate", ["Sodium thiophosphate tribasic hydrate"], "10489-48-2", [], ["trisodium thiophosphate hydrate", "sodium thiophosphate"], "Hydrate of trisodium thiophosphate."),
    ("ME:0000556", "ethylenediamine-N,N'-disuccinic acid", ["Ethylenediamine-N,N'-disuccinic acid"], "20846-91-7", [], ["EDDS"], "Ethylenediamine-N,N'-disuccinic acid (EDDS), a chelator."),
]
BY_NAME = {"ferric-nta": ("CHEBI:132238", "iron(III) nitrilotriacetate"), "sodiumfluorophosphate": ("CHEBI:86431", "sodium fluorophosphate"),
           "sodiummetasilicate": ("CHEBI:60720", "sodium silicate")}


def key(name: str) -> str:
    return re.sub(r"\s+", "", name.lower())


COMO_BY_KEY = {key(s): (t[0], t[1]) for t in COMO_TERMS for s in [t[1]] + t[2]}


def chebi_by_cas(chebi_obo, wanted: set[str]) -> dict[str, list[tuple[str, str]]]:
    hits: dict[str, set[str]] = {}
    label: dict[str, str] = {}
    obsolete = set()
    cur = None
    with open(chebi_obo, errors="ignore") as h:
        for line in h:
            if line.startswith("[Term]"):
                cur = None
            elif line.startswith("id: CHEBI:"):
                cur = line[4:].strip()
            elif cur and line.startswith("name: "):
                label[cur] = line[6:].strip()
            elif cur and line.startswith("xref: CAS:"):
                cas = line[10:].split()[0]
                if cas in wanted:
                    hits.setdefault(cas, set()).add(cur)
            elif cur and line.startswith("is_obsolete: true"):
                obsolete.add(cur)
    return {cas: [(c, label[c]) for c in sorted(ids) if c not in obsolete] for cas, ids in hits.items()}


def map_compounds(names, cas_of: dict[str, str | None], existing: dict[str, tuple[str, str]], normalize, chebi_obo) -> dict[str, tuple[str, str, str]]:
    """name -> (term id, term name, basis). `existing` is the growth exporter's table keyed by its normalize()."""
    by_cas = chebi_by_cas(chebi_obo, {v for v in cas_of.values() if v})
    out = {}
    for n in names:
        k = key(n)
        old = existing.get(normalize(n), ("", ""))
        cands = by_cas.get(cas_of.get(k) or "", [])
        if old[0]:
            out[n] = (old[0], old[1], "ChEBI term already used by the high-throughput growth bricks")
        elif k in COMO_BY_KEY:
            out[n] = (*COMO_BY_KEY[k], "COMO term (molecules not in ChEBI)")
        elif k in BY_NAME:
            out[n] = (*BY_NAME[k], "ChEBI term found by name")
        elif cands:
            pick = [c for c in cands if "decahydrate" in c[1]] if k == key("sodium tetraborate decahydrate") else cands
            if len(pick) != 1:
                raise ValueError(f"{n}: ambiguous CAS match {cands}")
            out[n] = (*pick[0], f"ChEBI term with CAS number {cas_of[k]}")
        else:
            raise ValueError(f"{n}: no term")
    return out


def cas_ok(c: str) -> bool:
    m = re.fullmatch(r"(\d{2,7})-(\d\d)-(\d)", c)
    if not m:
        return False
    digits = (m.group(1) + m.group(2))[::-1]
    return sum((i + 1) * int(x) for i, x in enumerate(digits)) % 10 == int(m.group(3))


def table_s3_cas(xlsx) -> dict[str, str | None]:
    """key(compound) -> CAS number from Table S3 of the paper, repairing the cells Excel damaged (see the IC50 brick)."""
    import datetime as dt
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    ws = [w for w in wb.worksheets if w.title.startswith("Table S3")][0]
    out = {}
    for r in list(ws.iter_rows(values_only=True))[9:]:
        if not r[1] or str(r[1]).strip() == "control":
            continue
        v = r[2]
        if isinstance(v, str) and v.strip() == "synthetic, see methods":
            cas = None
        elif isinstance(v, str) and cas_ok(v.strip()):
            cas = v.strip()
        elif isinstance(v, (int, float)):
            d = dt.date(1899, 12, 30) + dt.timedelta(days=int(v)); cas = f"{d.year}-{d.month:02d}-{d.day}"
        else:
            m = re.fullmatch(r"(\d+)-(\d\d)-0(\d)", str(v).strip()); cas = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
        if cas is not None and not cas_ok(cas):
            raise ValueError(f"{r[1]}: CAS {v!r}")
        out[key(str(r[1]))] = cas
    out[key("Dimethyl Sulfoxide")] = "67-68-5"      # plate controls, not in Table S3
    out[key("Chloramphenicol")] = "56-75-7"
    return out
