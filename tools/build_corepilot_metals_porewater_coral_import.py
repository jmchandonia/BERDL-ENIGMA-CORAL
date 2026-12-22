#!/usr/bin/env python3
"""Core Pilot (2017 cores EB106 and EB271): total-digest metals and pore-water chemistry.

Two gaps found by the December 2026 header review of the Drive (GOOGLE_DRIVE_DATA_INVENTORY.md section 10, A1 and A2).

1. Adams Lab ICP-MS metals of the whole sediment (total digest), mg/kg: mean and SD of the replicate digests of each
   core segment, 54 isotopes. Source `2018_ENIGMA_Total_Soil_Final_Charts.xlsm`, sheets `<core> Avg (mg per Kg)` and
   `<core> SD (mg per Kg)`. One brick per core, samples x isotopes.
2. Hazen Lab (Ji-Won Moon) chemistry of the pore water centrifuged out of each core segment: anions (mg/L) and
   organic acids (uM) by ion chromatography, cations (mg/L), sulfide (HACH), and the volume of water recovered.
   Sources `EB106-upload.xlsx` and `EB271-HPLC-updated 170718.xlsx`. One brick per core, one variable per analyte.

Nothing is loaded by this script; it writes coral_import/corepilot_metals_porewater_20261222 for review.
"""
from __future__ import annotations
import argparse, collections, csv, json, re, sys
from pathlib import Path
import openpyxl

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import build_sso_batch_ab_coral_import as ab          # noqa: E402
import build_sso_oneoff_16s_coral_import as oo        # noqa: E402
from build_sso_batch_ab_coral_import import comment, ctx, sval, term, oterm_value, typed, float_var, bool_var, sample_dim, molecule_dim, below_ctx, brick, write_process  # noqa: E402

OUT = REPO / "coral_import" / "corepilot_metals_porewater_20261222"
EXPORT = REPO / "sync-coral-to-berdl/exports/sync-20261221-173732/berdl_upload/data"
DRIVE = Path("/mnt/net/dipa.jmcnet/data/backup/google-drive/shared_with_me_tabular")
METALS = DRIVE / "Campaigns_ENIGMA/2017 Field Sampling/Core Data/Metals_Adams/2018_ENIGMA_Total_Soil_Final_Charts.xlsm"
PORE = {"106": DRIVE / "Borehole 106_32717/EB106-upload.xlsx", "271": DRIVE / "Borehole 271_32017/EB271-HPLC-updated 170718.xlsx"}
ab.T.update({"statistic": "ME:0000146", "molecular weight": "ME:0000350", "presence": "ME:0000144", "helium": "CHEBI:30217",
             "microliter": "UO:0000101", "Core Pilot": "ENIGMA:0000021", "Ji-Won Moon": "ENIGMA:0000097", "Adams Lab": "ENIGMA:0000030",
             "fluoride": "CHEBI:17051", "chloride": "CHEBI:17996", "bromide": "CHEBI:15858", "sulfate": "CHEBI:16189", "phosphate": "CHEBI:26020",
             "sulfide": "CHEBI:26822", "lactate": "CHEBI:24996", "acetate": "CHEBI:30089", "propionate": "CHEBI:17272", "formate": "CHEBI:15740",
             "lithium": "CHEBI:30145", "sodium": "CHEBI:26708", "potassium": "CHEBI:26216", "magnesium": "CHEBI:25107", "calcium": "CHEBI:22984"})
# the three groundwater rows of the pore-water sheets: the pilot water sample of the nearest well (aliquot described "Nitrate/metals")
GROUNDWATER = {"EB106 Groundwater": "FW106-04-05-17", "EB115-24 Groundwater": "FW115-24-04-05-17", "EB271 Groundwater": "GW271-03-29-17"}
ANALYTES = [("Fluoride", "fluoride", "mg/L"), ("Chloride", "chloride", "mg/L"), ("Nitrite", "nitrite", "mg/L"), ("Bromide", "bromide", "mg/L"), ("Nitrate", "nitrate", "mg/L"),
            ("Sulfate", "sulfate", "mg/L"), ("Phosphate", "phosphate", "mg/L"), ("Sulfide§", "sulfide", "mg/L"), ("Lactate", "lactate", "uM"), ("Acetate", "acetate", "uM"),
            ("Propionate", "propionate", "uM"), ("Formate", "formate", "uM"), ("Lithium", "lithium", "mg/L"), ("Sodium", "sodium", "mg/L"), ("Ammonium", "ammonium", "mg/L"),
            ("Potassium", "potassium", "mg/L"), ("Magnesium", "magnesium", "mg/L"), ("Calcium", "calcium", "mg/L")]


def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def build_metals(core, known, report):
    wb = openpyxl.load_workbook(METALS, read_only=True, data_only=True)
    sheets = {}
    for kind in ("Avg", "SD"):
        R = [list(r) for r in wb[f"EB{core} {kind} (mg per Kg)"].iter_rows(values_only=True)]
        h = next(i for i, r in enumerate(R) if r and r[0] == "EB_Number")
        top = {}                                           # label rows above the header: keyed by their first non-empty cell
        for r in R[:h]:
            lab = next((str(c).strip() for c in r if c is not None), None)
            if lab:
                top[lab] = r
        sheets[kind] = (R[h], [r for r in R[h + 1:] if r and r[0] is not None], top)
    hdr, body, top = sheets["Avg"]
    cols = [j for j, c in enumerate(hdr) if c and re.match(r"\s*\d+\s+[A-Z][a-z]?\s+\[", str(c))]
    iso = []
    for j in cols:
        m = re.match(r"\s*(\d+)\s+([A-Z][a-z]?)\s+\[\s*(He|No Gas)\s*\]", str(hdr[j]))
        iso.append((int(m.group(1)), m.group(2), m.group(3) == "He"))
    assert [c for c in sheets["SD"][0]] [:len(hdr)] == hdr or [str(sheets["SD"][0][j]) for j in cols] == [str(hdr[j]) for j in cols]
    names, reps, mean, sd, below = [], [], [], [], []
    sdrows = {(r[0], r[1]): r for r in sheets["SD"][1]}
    for r in body:
        name = "EB%s-%s" % (core, str(r[1]).replace("_", "-"))
        if name not in known:
            raise ValueError(f"no CORAL sample {name}")
        s = sdrows[(r[0], r[1])]
        names.append(name); reps.append(int(r[3]))
        for j in cols:
            v = r[j] if isnum(r[j]) else None
            mean.append(v); sd.append(s[j] if (v is not None and isnum(s[j])) else None); below.append(v is None)
    dl_row = next((v for k, v in top.items() if k.startswith("DL")), None)
    dl = [(dl_row[j] if dl_row and isnum(dl_row[j]) else None) for j in cols]
    dil = top.get("Dilution"); quant = next((v for k, v in top.items() if "EMPTY" in k), None)
    by_dil = collections.defaultdict(list); maybe = []
    for (mass, sym, he), j in zip(iso, cols):
        by_dil[str(dil[j])].append(f"{sym}{mass}")
        if quant and str(quant[j]).strip().lower() == "maybe":
            maybe.append(f"{sym}{mass}")
    mol_extra = [typed("molecular weight", "float", [float(m) for m, _, _ in iso], "dalton"),
                 {"value_type": term("presence"), "values": {"scalar_type": "boolean", "boolean_values": [1 if he else 0 for _, _, he in iso]},
                  "value_context": [ctx("molecule from list", oterm_value("helium"))]}]
    if any(v is not None for v in dl):
        mol_extra.append(typed("detection limit", "float", [None if v is None else float(v) for v in dl], "ug/L"))
    dims = [sample_dim(names, [typed("count", "int", reps, "count unit", [ctx("experimental context", oterm_value("technical replicate"))])]),
            molecule_dim([f"element {sym}" for _, sym, _ in iso], mol_extra)]
    variables = [float_var("concentration", "mg/kg", [ctx("statistic", oterm_value("average"))], mean),
                 float_var("standard deviation", "mg/kg", [ctx("measurement", oterm_value("concentration"))], sd),
                 bool_var("below", below_ctx(), below)]
    context = [ctx("personnel", oterm_value("Adams Lab")), ctx("ENIGMA campaign", oterm_value("Core Pilot")),
               ctx("method", sval("ICP-MS of the digested whole sediment (total metals), reported per kg of sediment; the replicate count is the number of digests averaged")),
               comment("One row per core segment and isotope. Molecular weight is the isotope mass measured; helium = 1 marks measurement in helium collision mode, 0 no gas. "
                       "The detection limit is that of the instrument, in ug/L (ppb) of the measured solution, not per kg of sediment"),
               comment("Empty in the workbook means not detected or below the blank: concentration is null and 'below detection limit' is true"),
               comment("Dilution of the digest: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in sorted(by_dil.items()))),
               comment("The workbook marks these isotopes 'Quantitative: Maybe' (semi-quantitative): " + (", ".join(maybe) or "none")),
               comment("This is a separate total digest, not the sum of the sequential extraction fractions in adams_metals_corepilot_%s_v2" % core),
               comment("Source: ENIGMA Google Drive, Campaigns_ENIGMA/2017 Field Sampling/Core Data/Metals_Adams/2018_ENIGMA_Total_Soil_Final_Charts.xlsm "
                       f"(saved 2018-05-15), sheets 'EB{core} Avg (mg per Kg)' and 'EB{core} SD (mg per Kg)'. The workbook's recovery-adjusted depths are not loaded")]
    obj = brick(f"adams_total_metals_corepilot_{core}", f"Adams Lab ICP-MS total metals (whole-sediment digest) of the Core Pilot EB{core} core segments, mean and standard deviation",
                "chemical measurement", context, dims, variables)
    n_b = sum(below)
    report += [f"## {obj['name']}", "", f"- {len(names)} samples x {len(iso)} isotopes; replicates: {dict(collections.Counter(reps))}; {n_b} of {len(mean)} cells not detected; "
               f"SD present for {sum(v is not None for v in sd)}; detection limits for {sum(v is not None for v in dl)} isotopes.",
               f"- semi-quantitative: {', '.join(maybe)}", f"- first sample {names[0]}: " + ", ".join(f"{s}{m} {mean[i]:.4g}±{sd[i]:.3g}" for i, (m, s, _) in list(enumerate(iso))[:6] if mean[i] is not None), ""]
    return obj, names


def build_porewater(core, known, report):
    ws = openpyxl.load_workbook(PORE[core], data_only=True).worksheets[0]
    R = [list(r) for r in ws.iter_rows(values_only=True)]
    h = next(i for i, r in enumerate(R) if "Fluoride" in r)
    hdr = R[h]
    end = next((j for j in range(2, len(hdr)) if hdr[j] and str(hdr[j]).startswith("Extraction")), len(hdr))   # a second block starts here (EB271)
    col = {str(c).strip(): j for j, c in enumerate(hdr[:end]) if c}
    rows = []                                              # (sample, {analyte: cell}, extraction volume)
    for r in R[h + 1:]:
        lab = str(r[0]).strip() if r[0] is not None else ""
        if re.fullmatch(r"EB%s-\d\d-\d\d" % core, lab):
            rows.append((lab, {a: r[col[a]] for a, _, _ in ANALYTES if a in col}, r[col["Extraction (μL)*"]]))
        elif lab in GROUNDWATER:
            rows.append((GROUNDWATER[lab], {a: r[col[a]] for a, _, _ in ANALYTES if a in col}, None))
        for j in range(max(end - 1, 2), len(r)):            # groundwater row of the second block: its label is just left of that block
            if isinstance(r[j], str) and r[j].strip() in GROUNDWATER:
                c2 = {str(c).strip(): k for k, c in enumerate(hdr) if c and k > j}
                rows.append((GROUNDWATER[r[j].strip()], {a: r[c2[a]] for a, _, _ in ANALYTES if a in c2}, None))
    names = [n for n, _, _ in rows]
    missing = [n for n in names if n not in known]
    if missing or len(set(names)) != len(names):
        raise ValueError(f"samples not in CORAL or repeated: {missing}")
    vol, vol_note = [], []
    for n, _, v in rows:
        if isnum(v): vol.append(float(v))
        else:
            vol.append(None)
            if v not in (None, ""): vol_note.append(f"{n}: '{v}'")
    variables, summary = [], []
    for a, key, unit in ANALYTES:
        if a not in col:
            continue
        conc, limit, flag = [], [], []
        for _, cells, _ in rows:
            c = cells.get(a)
            if isnum(c):
                conc.append(float(c)); limit.append(None); flag.append(False)
            elif isinstance(c, str) and c.strip().startswith("<"):
                conc.append(None); limit.append(float(c.strip()[1:])); flag.append(True)
            elif isinstance(c, str) and c.strip().upper() == "BD":
                conc.append(None); limit.append(None); flag.append(True)
            else:                                           # empty, N/A, "No samples"
                conc.append(None); limit.append(None); flag.append(None)
        mol = [ctx("molecule from list", oterm_value(key))]
        variables.append(float_var("concentration", unit, mol, conc))
        if any(v is not None for v in limit):
            variables.append(float_var("detection limit", unit, mol, limit))
        if any(flag):
            variables.append(bool_var("below", below_ctx(mol), flag))
        summary.append(f"{key} {sum(v is not None for v in conc)}" + (f" (+{sum(1 for f in flag if f)} below limit)" if any(flag) else ""))
    gw = [n for n in names if not n.startswith("EB")]
    context = [ctx("personnel", oterm_value("Hazen Lab")), ctx("personnel", oterm_value("Ji-Won Moon")), ctx("ENIGMA campaign", oterm_value("Core Pilot")),
               ctx("method", sval("Pore water ('soil moisture') was collected from each core segment by centrifugation (4,000 x g, 1 h, 4 C) through an Amicon Ultra 100K MWCO filter device. "
                                  "Anions and organic acids: Dionex ICS-5000+ with an AS11-HC column at 35 C, KOH eluent. Cations: Dionex ICS-5000+ with a CS12-A column at 35 C, "
                                  "methanesulfonic acid eluent. Sulfide: HACH Method 8131 (DR2800 spectrophotometer and HP8453 UV spectrometer)")),
               comment("Concentrations are in the pore water, linked to the sediment segment it was extracted from; volume is the pore water recovered from the segment. "
                       "Units are as reported: anions, cations and sulfide in mg/L, organic acids in uM"),
               comment("Below detection: where the sheet gives '<limit' the concentration is null, 'below detection limit' is true and the limit is in the detection-limit variable "
                       "(limits vary with the dilution of each sample); 'BD' is null with the flag true and no limit. Empty or 'N/A' cells are null with no flag: "
                       "the sheet does not say whether they were not measured or not detected"),
               comment("Groundwater rows of the sheet are attached to the pilot water sample of the nearest well collected in the same campaign (aliquot described 'Nitrate/metals'), "
                       "by well and date; the sheet does not name the sample: " + "; ".join(f"'{k}' -> {v}" for k, v in GROUNDWATER.items() if v in gw)),
               comment(f"Source: ENIGMA Google Drive, {PORE[core].parent.name}/{PORE[core].name}, sheet EB{core} (Ji-Won Moon, 2017). The sheet's cell-count column is the AODC already in "
                       "corepilot_aodc_core_soil and is not repeated here")]
    if vol_note:
        context.append(comment("Recovered volume given as text and stored as null: " + "; ".join(vol_note)))
    obj = brick(f"hazen_porewater_chemistry_corepilot_{core}", f"Hazen Lab pore-water chemistry (anions, organic acids, cations, sulfide) of the Core Pilot EB{core} core segments",
                "chemical measurement", context, [sample_dim(names, [typed("volume", "float", vol, "microliter")])], variables)
    report += [f"## {obj['name']}", "", f"- {len(names)} samples ({len(names) - len(gw)} core segments, groundwater: {gw}); {len(variables)} variables.",
               "- values per analyte: " + "; ".join(summary), f"- recovered volume: {sum(v is not None for v in vol)} values" + (f"; as text: {vol_note}" if vol_note else ""), ""]
    return obj, names


def combine_metals(known, report):
    """One brick for both cores: the isotope list, gas modes and detection limits are the same in both sheets."""
    parts = [build_metals(c, known, []) for c in ("106", "271")]
    a, b = parts[0][0], parts[1][0]
    for x, y in zip(a["dim_context"][1]["typed_values"], b["dim_context"][1]["typed_values"]):
        assert x == y, "isotope dimension differs between the cores"
    obj = json.loads(json.dumps(a))
    d0, e0 = obj["dim_context"][0], b["dim_context"][0]
    for x, y in zip(d0["typed_values"], e0["typed_values"]):
        for k in x["values"]:
            if isinstance(x["values"][k], list):
                x["values"][k] = x["values"][k] + y["values"][k]
    d0["size"] += e0["size"]
    for x, y in zip(obj["typed_values"], b["typed_values"]):
        k = next(q for q in x["values"] if q.endswith("_values"))
        x["values"][k] = x["values"][k] + y["values"][k]
    obj["name"] = "adams_total_metals_corepilot.hndarray"
    obj["description"] = "Adams Lab ICP-MS total metals (whole-sediment digest) of the Core Pilot EB106 and EB271 core segments, mean and standard deviation"
    keep = []
    for c in obj["array_context"]:
        s = c["value"].get("string_value") or ""
        if s.startswith("This is a separate total digest"):
            s = "This is a separate total digest, not the sum of the sequential extraction fractions in adams_metals_corepilot_106_v2 and adams_metals_corepilot_271_v2"
        if s.startswith("Source:"):
            s = ("Source: ENIGMA Google Drive, Campaigns_ENIGMA/2017 Field Sampling/Core Data/Metals_Adams/2018_ENIGMA_Total_Soil_Final_Charts.xlsm (saved 2018-05-15), "
                 "sheets 'EB106 Avg (mg per Kg)', 'EB106 SD (mg per Kg)', 'EB271 Avg (mg per Kg)' and 'EB271 SD (mg per Kg)'. The workbook's recovery-adjusted depths are not loaded")
        if s:
            c["value"]["string_value"] = s
        keep.append(c)
    obj["array_context"] = keep
    names = parts[0][1] + parts[1][1]
    mean = obj["typed_values"][0]["values"]["float_values"]; below = obj["typed_values"][2]["values"]["boolean_values"]
    report += [f"## {obj['name']}", "", f"- {len(names)} samples (EB106 {len(parts[0][1])}, EB271 {len(parts[1][1])}) x {obj['dim_context'][1]['size']} isotopes; "
               f"{sum(1 for v in below if v)} of {len(mean)} cells not detected.", ""]
    return obj, names


def read_porewater(core, known):
    ws = openpyxl.load_workbook(PORE[core], data_only=True).worksheets[0]
    R = [list(r) for r in ws.iter_rows(values_only=True)]
    h = next(i for i, r in enumerate(R) if "Fluoride" in r)
    hdr = R[h]
    end = next((j for j in range(2, len(hdr)) if hdr[j] and str(hdr[j]).startswith("Extraction")), len(hdr))
    col = {str(c).strip(): j for j, c in enumerate(hdr[:end]) if c}
    rows = []
    for r in R[h + 1:]:
        lab = str(r[0]).strip() if r[0] is not None else ""
        if re.fullmatch(r"EB%s-\d\d-\d\d" % core, lab):
            rows.append((lab, {a: r[col[a]] for a, _, _ in ANALYTES if a in col}, r[col["Extraction (μL)*"]]))
        elif lab in GROUNDWATER:
            rows.append((GROUNDWATER[lab], {a: r[col[a]] for a, _, _ in ANALYTES if a in col}, None))
        for j in range(max(end - 1, 2), len(r)):
            if isinstance(r[j], str) and r[j].strip() in GROUNDWATER:
                c2 = {str(c).strip(): k for k, c in enumerate(hdr) if c and k > j}
                rows.append((GROUNDWATER[r[j].strip()], {a: r[c2[a]] for a, _, _ in ANALYTES if a in c2}, None))
    rows.sort(key=lambda x: (not x[0].startswith("EB"), x[0]))
    return rows, {a for a, _, _ in ANALYTES if a in col}


def build_porewater_by_unit(known, report):
    """Two bricks over both cores, samples x molecules: ions in mg/L, organic acids in uM (units as the lab reported them)."""
    rows, measured = [], {}
    for core in ("106", "271"):
        r, cols = read_porewater(core, known)
        rows += r
        measured[core] = cols
    names = [n for n, _, _ in rows]
    assert len(set(names)) == len(names) and all(n in known for n in names), [n for n in names if n not in known]
    vol, vol_note = [], []
    for n, _, v in rows:
        vol.append(float(v) if isnum(v) else None)
        if not isnum(v) and v not in (None, ""):
            vol_note.append(f"{n}: '{v}'")
    gw = [n for n in names if not n.startswith("EB")]
    out = []
    for stem, unit, what in (("ions", "mg/L", "anions, cations and sulfide"), ("organic_acids", "uM", "organic acids")):
        an = [(a, k) for a, k, u in ANALYTES if u == unit]
        conc, limit, flag = [], [], []
        for n, cells, _ in rows:
            core = "106" if (n.startswith("EB106") or n in ("FW106-04-05-17", "FW115-24-04-05-17")) else "271"
            for a, _ in an:
                c = cells.get(a)
                if isnum(c):
                    conc.append(float(c)); limit.append(None); flag.append(False)
                elif isinstance(c, str) and c.strip().startswith("<"):
                    conc.append(None); limit.append(float(c.strip()[1:])); flag.append(True)
                elif isinstance(c, str) and c.strip().upper() == "BD":
                    conc.append(None); limit.append(None); flag.append(True)
                else:
                    conc.append(None); limit.append(None); flag.append(None)
        not271 = [k for a, k in an if a not in measured["271"]]
        context = [ctx("personnel", oterm_value("Hazen Lab")), ctx("personnel", oterm_value("Ji-Won Moon")), ctx("ENIGMA campaign", oterm_value("Core Pilot")),
                   ctx("method", sval("Pore water ('soil moisture') was collected from each core segment by centrifugation (4,000 x g, 1 h, 4 C) through an Amicon Ultra 100K MWCO filter device. "
                                      + ("Anions: Dionex ICS-5000+ with an AS11-HC column at 35 C, KOH eluent. Cations: Dionex ICS-5000+ with a CS12-A column at 35 C, methanesulfonic acid eluent. "
                                         "Sulfide: HACH Method 8131 (DR2800 spectrophotometer and HP8453 UV spectrometer)" if stem == "ions" else
                                         "Organic acids: Dionex ICS-5000+ with an AS11-HC column at 35 C, KOH eluent"))),
                   comment(f"Concentrations of {what} in the pore water, in {'mg/L' if unit == 'mg/L' else 'uM'} as the lab reported them, linked to the sediment segment the water was extracted from. "
                           "Volume is the pore water recovered from the segment. "
                           + ("The organic acids of the same samples are in hazen_porewater_organic_acids_corepilot" if stem == "ions" else "The anions, cations and sulfide of the same samples are in hazen_porewater_ions_corepilot")),
                   comment("Below detection: where the sheet gives '<limit' the concentration is null, 'below detection limit' is true and the limit is in the detection-limit variable "
                           "(limits vary with the dilution of each sample; only the EB271 sheet gives them); 'BD' is null with the flag true and no limit. Empty or 'N/A' cells are null with a null flag: "
                           "the sheets do not say whether they were not measured or not detected"),
                   comment("Groundwater rows of the sheets are attached to the Core Pilot water sample of the nearest well, collected nine days after the core (aliquot described 'Nitrate/metals'), "
                           "by well and campaign only; the sheets do not name the sample or its date: " + "; ".join(f"'{k}' -> {v}" for k, v in GROUNDWATER.items())),
                   comment("Source: ENIGMA Google Drive, Borehole 106_32717/EB106-upload.xlsx (sheet EB106, 2017-05-25) and Borehole 271_32017/EB271-HPLC-updated 170718.xlsx (sheet EB271, 2017-07-18), "
                           "by Ji-Won Moon. The sheets' cell-count column is the AODC already in corepilot_aodc_core_soil and is not repeated here")]
        if not271:
            context.append(comment("Not reported for EB271 (no column in that sheet): " + ", ".join(not271)))
        if vol_note:
            context.append(comment("Recovered volume given as text and stored as null: " + "; ".join(vol_note)))
        mol = [ctx("measurement", oterm_value("concentration"))]
        obj = brick(f"hazen_porewater_{stem}_corepilot", f"Hazen Lab pore-water {what} of the Core Pilot EB106 and EB271 core segments", "chemical measurement", context,
                    [sample_dim(names, [typed("volume", "float", vol, "microliter")]), molecule_dim([k for _, k in an])],
                    [float_var("concentration", unit, [], conc), float_var("detection limit", unit, [], limit), bool_var("below", below_ctx(), flag)])
        m = len(an)
        per = "; ".join(f"{k} {sum(1 for i in range(len(names)) if conc[i * m + j] is not None)}+{sum(1 for i in range(len(names)) if flag[i * m + j])}<" for j, (_, k) in enumerate(an))
        report += [f"## {obj['name']}", "", f"- {len(names)} samples ({len(names) - len(gw)} core segments + groundwater {gw}) x {m} molecules, {unit}.",
                   f"- values + below-limit per molecule: {per}", f"- detection limits stored: {sum(v is not None for v in limit)}; recovered volume: {sum(v is not None for v in vol)} values; as text: {vol_note}", ""]
        out.append((obj, names))
    return out


def main():
    oo.stage_validator()
    ab.load_ontology_names()
    # mercury is not in the template element list
    hg = next(k for k, v in ab.NAMES.items() if v == "mercury atom" and k.startswith("CHEBI:"))
    ab.T["element Hg"] = hg
    for k in ("helium", "sulfide", "lithium", "phosphate", "Ji-Won Moon", "Adams Lab", "Core Pilot", "statistic", "presence"):
        print(f"  term check: {k} = {ab.T[k]} {ab.NAMES[ab.T[k]]}")
    if OUT.exists():
        raise FileExistsError(OUT)
    ab.OUT = OUT
    ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT = (OUT / d for d in ("json", "process", "check", "reports"))
    for d in (ab.JSON_OUT, ab.PROCESS_OUT, ab.CHECK_OUT, ab.REPORT_OUT):
        d.mkdir(parents=True)
    known = {r["sdt_sample_name"] for r in csv.DictReader((EXPORT / "sdt_sample.tsv").open(), delimiter="\t")}
    used = {r["ddt_ndarray_name"] for r in csv.DictReader((EXPORT / "ddt_ndarray.tsv").open(), delimiter="\t")}
    report = ["# Core Pilot total metals and pore-water chemistry (2026-12-22)", ""]
    prow, files = [], []
    built = [(combine_metals(known, report), "Farris Poole <ENIGMA:0000103>", "2018-05-15", "2018-05-15")]
    for pair in build_porewater_by_unit(known, report):
        built.append((pair, "Ji-Won Moon <ENIGMA:0000097>", "2017-05-25", "2017-07-18"))
    for (obj, names), person, d0, d1 in built:
        if obj["name"] in used:
            raise ValueError(obj["name"] + " exists")
        ab.write_brick(obj)
        files.append("json/" + obj["name"].replace(".hndarray", ".json"))
        prow.append({"process": "Assay Geochemistry <PROCESS:0000005>", "person": person, "campaign": "Core Pilot <ENIGMA:0000021>", "protocol": "null",
                     "date_start": d0, "date_end": d1, "input_objects": ", ".join("Sample: " + n for n in names), "output_objects": "Generic: " + obj["name"]})
    pname = "process_assay_geochemistry_corepilot_metals_porewater_20261222.tsv"
    write_process(ab.PROCESS_OUT / pname, prow)
    (OUT / "files_to_import.txt").write_text("\n".join(files + ["process/" + pname]) + "\n")
    (OUT / "import_to_coral.py").write_text("\n".join([f"toolx.upload_brick('{Path(f).name}')" for f in files] + [f"toolx.upload_process('Assay Geochemistry', '{pname}')"]) + "\n")
    (ab.REPORT_OUT / "build_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
