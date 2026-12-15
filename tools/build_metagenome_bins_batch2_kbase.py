#!/usr/bin/env python3
"""Metagenome bins, batch 2: Dylan Chivian's 2022 KBase "MG Assembly" narratives (15 narratives).

Per narrative KBase records: raw reads -> (merge) -> Trimmomatic -> metaSPAdes -> MaxBin2/MetaBAT2/CONCOCT -> DAS Tool
-> CheckM filter (the "HQ" set) -> HQ bins extracted as assemblies -> RAST genomes. Imported here, by the user's
decision: the trimmed paired read sets that fed an assembly or a binner, the assemblies, the DAS Tool bin sets, and
the HQ bins as MAGs (Promote Bin: contigs unchanged) with their RAST genomes. Not imported: the three input bin
sets, unpaired trimming leftovers, merged-but-untrimmed libraries.

Input: the inventory pickle written by kb_inv.py (object lists, provenance, DAS Tool and HQ bin membership) and the
EDR manifest (to place each library). Nothing is downloaded or written outside the package.
Output in coral_import/metagenome_bins_batch2_kbase_<date>/: names.tsv, edr/plan.tsv, edr/manifest_rows.tsv,
static/, process/, source/.
usage: build_metagenome_bins_batch2_kbase.py <kb_inv.pkl> <shotgun_metagenomics dir> [<date>]
"""
import csv, collections, gzip, os, pickle, re, shutil, sys, time, json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills/coral-data-modeling/scripts"))
import coral_build_lib as cb

csv.field_size_limit(1 << 30)
INV, EDR = Path(sys.argv[1]), sys.argv[2]
DATE = sys.argv[3] if len(sys.argv) > 3 else time.strftime("%Y%m%d")
PKG = REPO / "coral_import" / f"metagenome_bins_batch2_kbase_{DATE}"
URL = "https://genomics.lbl.gov/enigma-data/shotgun_metagenomics/"
METHOD = "scripts/register_chivian_2022_kbase.py"
PERSON, CAMPAIGN = "Dylan Chivian", "Core Pilot"
READS, SETS = ("PairedEndLibrary", "SingleEndLibrary", "ReadsSet"), {}


def main():
    D = pickle.load(INV.open("rb"))
    lib2dir = {}
    for r in csv.DictReader(open(f"{EDR}/manifest.tsv"), delimiter="\t"):
        m = re.match(r"(.*)_R1\.fastq\.gz$", os.path.basename(r["File Name"]))
        if m: lib2dir[m.group(1)] = r["File Name"].split("/reads/")[0]

    def edrlib(kb):
        n = re.sub(r"\.reads$", "", kb)
        for c in (n, n.replace("-R1-", "-Rep1-").replace("-R2-", "-Rep2-"), re.sub(r"-R([A-Z0-9]+)-(\d{4})", r"-Rep\1-\2", n)):
            if c in lib2dir: return c
        raise SystemExit(f"KBase library {kb} has no read file in the EDR")

    def place(raw):                       # (source name, EDR folder) for a set of raw KBase libraries
        dirs = sorted({lib2dir[edrlib(x)] for x in raw})
        if len(dirs) == 1: return dirs[0].split("/")[-1], dirs[0]
        samples = {d.split("/")[0] for d in dirs}
        assert len(samples) == 1, f"libraries from several samples pooled: {dirs}"     # none in this batch
        s = samples.pop(); return s, s                                                # fractions of one sample pooled

    asms, trimmed = [], {}
    for w, r in D.items():
        byid = {f"{w}/{o[0]}/{o[4]}": o for o in r["objects"]}; P = r["prov"]; byname = {o[1]: o for o in r["objects"]}
        ref = lambda o: f"{w}/{o[0]}/{o[4]}"

        def inputs(name, types=READS):
            return [byid[i][1] for i in P.get(name, {}).get("inputs", []) if i in byid and byid[i][2] in types]

        def raws(name, seen=None):
            seen = seen if seen is not None else set()
            if name in seen: return set()
            seen.add(name); ins = inputs(name)
            return {name} if not ins else set().union(*(raws(i, seen) for i in ins))

        def use_trimmed(name):
            if name in trimmed: return
            o = byname[name]; p = P[name]; raw = sorted(raws(name)); src, folder = place(raw)
            base = re.sub(r"-trim\.reads(_paired)?$", "", name)
            assert base != name and o[2] == "PairedEndLibrary", name
            trimmed[name] = dict(ws=w, ref=ref(o), date=o[3], raw=raw, folder=folder, method=p["method"], ver=p["ver"], params=p["params"],
                                 direct=inputs(name), file=f"{folder}/reads/illumina/{base}_clean_paired.fastq.gz",
                                 coral=f"{base}_clean_paired.fastq.gz", read_count=int(o[5].get("read_count") or 0))
            for i in inputs(name):
                if re.search(r"-trim\.reads(_paired)?$", i): use_trimmed(i)

        for o in r["objects"]:
            if o[2] != "Assembly" or P.get(o[1], {}).get("method") != "run_metaSPAdes": continue
            raw = sorted(raws(o[1])); src, folder = place(raw)
            tin = inputs(o[1]); assert len(tin) == 1, (o[1], tin)
            use_trimmed(tin[0])
            binners = [q for q in r["objects"] if q[2] == "BinnedContigs" and o[1] in inputs(q[1], ("Assembly",))]
            cov = sorted({i for q in binners if not re.search("DASTool|HQ", q[1]) for i in inputs(q[1]) if re.search(r"-trim\.reads(_paired)?$", i)})
            for c in cov: use_trimmed(c)
            das = [q for q in binners if "DASTool" in q[1]]; assert len(das) == 1, (o[1], [q[1] for q in binners])
            hq = [n for n, b in r["bins"].items() if "HQ" in n and b["assembly_ref"] == ref(o)]; assert len(hq) <= 1
            libdate = min(re.findall(r"\d{4}-\d{2}(?:-\d{2})?", " ".join(raw)))
            asms.append(dict(ws=w, obj=o, ref=ref(o), src=src, folder=folder, raw=raw, tin=tin[0], cov=cov, das=das[0], dasref=ref(das[0]),
                             bins=r["bins"][das[0][1]]["bins"], hq=r["bins"][hq[0]]["bins"] if hq else [], hqname=hq[0] if hq else "",
                             hqref=ref(byname[hq[0]]) if hq else "", key=(libdate, raw), P=P, byname=byname, rec=r))

    # ---- names: assemblies numbered per source by library date then library names; MAGs per source in that order
    by = collections.defaultdict(list)
    for a in asms: by[a["src"]].append(a)
    names, plan, manifest = [], [], []
    S = collections.defaultdict(list)          # CORAL static rows by type
    procs = collections.defaultdict(list)
    binnum = lambda bid: int(re.search(r"(\d+)", bid).group(1))
    for name, t in sorted(trimmed.items()):
        raw_files = [f"{lib2dir[edrlib(x)]}/reads/illumina/{edrlib(x)}_R{i}.fastq.gz" for x in t["raw"] for i in (1, 2)]
        ins = raw_files if t["method"] == "runTrimmomatic" else [trimmed[i]["file"] for i in t["direct"]]
        plan.append((f"KBase: {t['ref']}", "reads (interleaved fastq.gz)", t["file"]))
        manifest.append((t["folder"].split("/")[0], t["date"], "Reads", t["file"], METHOD, ", ".join(ins) + f"; KBase: {t['ref']}"))
        names.append(("Reads (trimmed)", t["folder"].split("/")[-1], name, t["coral"], t["read_count"], "", t["ref"]))
        S["Reads"].append({"name": t["coral"], "read_count": t["read_count"], "read_type": "ME:0000113", "sequencing_technology": "ME:0000117", "link": URL + t["file"]})
        coral_in = [f"Reads: {x}" for x in t["raw"]] if t["method"] == "runTrimmomatic" else [f"Reads: {trimmed[i]['coral']}" for i in t["direct"]]
        procs["Reads Processing"].append(dict(process="Reads Processing", person=PERSON, campaign=CAMPAIGN,
                                              protocol="chivian-2022-trimmomatic" if t["method"] == "runTrimmomatic" else "chivian-2022-merge-reads",
                                              date_start=t["date"], date_end=t["date"], input_objects=coral_in, output_objects=[f"Reads: {t['coral']}"]))
    for src in sorted(by):
        mag = 0
        for n, a in enumerate(sorted(by[src], key=lambda a: a["key"]), 1):
            o = a["obj"]; an = f"{src}.a{n}"; adir = f"{a['folder']}/assembliesAndAnnotations/{an}"; sample = a["folder"].split("/")[0]
            contigs = f"{adir}/{an}_contigs.fasta"; nc = int(o[5]["N Contigs"])
            plan.append((f"KBase: {a['ref']}", "assembly FASTA", contigs))
            manifest.append((sample, o[3], "Assembly", contigs, METHOD, f"{trimmed[a['tin']]['file']}; KBase: {a['ref']}"))
            names.append(("Assembly", src, o[1], an, nc, o[5].get("Size"), a["ref"]))
            S["Assembly"].append({"name": an, "n_contigs": nc, "link": URL + contigs})
            procs["Metagenome Assembly"].append(dict(process="Metagenome Assembly", person=PERSON, campaign=CAMPAIGN, protocol="chivian-2022-metaspades",
                                                     date_start=o[3], date_end=o[3], input_objects=[f"Reads: {trimmed[a['tin']]['coral']}"], output_objects=[f"Assembly: {an}"]))
            bs = f"{an}.bset1"; bdir = f"{adir}/{bs}"; outs = []
            names.append(("Bin set (DAS Tool)", src, a["das"][1], bs, len(a["bins"]), "", a["dasref"]))
            plan.append((f"KBase: {a['dasref']}", "bin membership (one FASTA per bin, cut from the assembly)", bdir + "/"))
            bins = {binnum(b[0]): b for b in a["bins"]}; assert len(bins) == len(a["bins"])
            for k in sorted(bins):
                b = bins[k]; bn = f"{bs}.bin{k}"; f = f"{bdir}/{bn}/{bn}_contigs.fasta"
                manifest.append((sample, a["das"][3], "Bin", f, METHOD, f"{contigs}; KBase: {a['dasref']} {b[0]}"))
                names.append(("Bin", src, b[0], bn, len(b[5]), b[2], a["dasref"]))
                S["Bin"].append({"name": bn, "assembly": an, "contigs": ", ".join(b[5])}); outs.append(f"Bin: {bn}")
            procs["Binning"].append(dict(process="Binning", person=PERSON, campaign=CAMPAIGN, protocol="chivian-2022-das-tool-binning",
                                         date_start=a["das"][3], date_end=a["das"][3], input_objects=[f"Assembly: {an}"] + [f"Reads: {trimmed[c]['coral']}" for c in a["cov"]], output_objects=outs))
            for h in sorted(a["hq"], key=lambda h: binnum(h[0])):
                k = binnum(h[0]); assert bins[k][5] == h[5], "HQ bin differs from the DAS Tool bin"
                mag += 1; mn = f"{src}.mag{mag}"; mdir = f"{a['folder']}/assembliesAndAnnotations/{mn}.1"; bn = f"{bs}.bin{k}"
                prefix = re.sub(r"_(CheckM_)?HQ_bins\.BinnedContigs$", "", a["hqname"])
                ext = [q for q in a["rec"]["objects"] if q[2] == "Assembly" and re.match(r"Bin\.0*%d\.fasta\." % k, q[1]) and prefix in q[1]]
                gen = [q for q in a["rec"]["objects"] if q[2] == "Genome" and re.match(r"Bin\.0*%d\.fasta\." % k, q[1]) and prefix in q[1]]
                hqdate = a["byname"][a["hqname"]][3]; mf = f"{mdir}/{mn}_contigs.fasta"
                plan.append((f"KBase: {a['ws']}/{ext[0][0]}/{ext[0][4]}" if ext else f"copy of {bdir}/{bn}/{bn}_contigs.fasta", "MAG contigs", mf))
                manifest.append((sample, hqdate, "Assembly", mf, METHOD, f"{bdir}/{bn}/{bn}_contigs.fasta, promoted; KBase: {a['hqref']} {h[0]}"))
                names.append(("MAG", src, h[0] + " of " + a["hqname"], mn, len(h[5]), h[2], a["hqref"]))
                S["Assembly"].append({"name": mn, "n_contigs": len(h[5]), "link": URL + mf})
                procs["Promote Bin"].append(dict(process="Promote Bin", person=PERSON, campaign=CAMPAIGN, protocol="chivian-2022-checkm-hq-promotion",
                                                 date_start=hqdate, date_end=hqdate, input_objects=[f"Bin: {bn}"], output_objects=[f"Assembly: {mn}"]))
                if len(gen) == 1:
                    g = gen[0]; gf = f"{mdir}/{mn}_RAST.gff"; gref = f"{a['ws']}/{g[0]}/{g[4]}"
                    plan.append((f"KBase: {gref}", "genome (GFF, proteins and genes written from the KBase genome object)", gf))
                    manifest.append((sample, g[3], "Genome", gf, METHOD, f"{mf}; KBase: {gref}"))
                    names.append(("MAG genome", src, g[1], f"{mn}.1", g[5].get("Number contigs"), g[5].get("Number of CDS"), gref))
                    S["Genome"].append({"name": f"{mn}.1", "n_contigs": int(g[5]["Number contigs"]), "n_features": int(g[5].get("Number of CDS") or 0), "link": URL + gf})
                    procs["Genome Annotation"].append(dict(process="Genome Annotation", person=PERSON, campaign=CAMPAIGN, protocol="chivian-2022-rast-annotation",
                                                           date_start=g[3], date_end=g[3], input_objects=[f"Assembly: {mn}"], output_objects=[f"Genome: {mn}.1"]))
                else:
                    names.append(("MAG genome", src, f"{len(gen)} RAST genomes found", "(none registered)", "", "", ""))

    # ---- protocols from the parameters KBase recorded (all runs of an app are checked to share them)
    def params(method, keys):
        seen = collections.Counter()
        for r in D.values():
            for n, p in r["prov"].items():
                if p.get("method") == method and isinstance(p.get("params"), dict):
                    seen[(p.get("service"), (p.get("ver") or "")[:8], json.dumps({k: p["params"].get(k) for k in keys}, sort_keys=True))] += 1
        return "; ".join(f"{s} {v} {j} (x{c})" for (s, v, j), c in seen.most_common())
    prot = [
        {"name": "chivian-2022-trimmomatic", "description": "Read trimming in KBase by Dylan Chivian (December 2021 - January 2022), app Trimmomatic. Where several libraries of one community were to be assembled together they were first merged (KButil_Merge_MultipleReadsLibs_to_OneLibrary). Only the paired output is kept; unpaired leftovers are in the KBase narrative. Recorded runs: " + params("runTrimmomatic", ["read_type", "quality_encoding", "adapter_clip", "sliding_window_size", "sliding_window_min_quality", "leading_min_quality", "trailing_min_quality", "crop_length", "head_crop_length", "min_length"])},
        {"name": "chivian-2022-merge-reads", "description": "Merging of already-trimmed paired read libraries into one library in KBase by Dylan Chivian, app kb_ReadsUtilities KButil_Merge_MultipleReadsLibs_to_OneLibrary, to assemble several libraries together."},
        {"name": "chivian-2022-metaspades", "description": "Metagenome assembly in KBase by Dylan Chivian, app metaSPAdes, from one trimmed paired library; contigs shorter than the minimum length were discarded. Recorded runs: " + params("run_metaSPAdes", ["dna_source", "kmer_sizes", "min_contig_length", "skip_error_correction"])},
        {"name": "chivian-2022-das-tool-binning", "description": "Binning in KBase by Dylan Chivian: the assembly was binned with MaxBin2, MetaBAT2 and CONCOCT, using coverage from the trimmed read libraries named as inputs, and the three bin sets were combined with DAS Tool. Only the DAS Tool bin set is registered; the three input sets remain in the KBase narrative. Recorded runs: DAS Tool " + params("run_kb_das_tool", ["search_engine", "score_threshold", "duplicate_penalty", "megabin_penalty"]) + ". MaxBin2 " + params("run_max_bin", ["prob_threshold", "markerset", "min_contig_length"]) + ". MetaBAT2 " + params("run_metabat", ["min_contig_length"]) + ". CONCOCT " + params("run_kb_concoct", ["min_contig_length", "contig_split_size", "kmer_size", "no_total_coverage"])},
        {"name": "chivian-2022-checkm-hq-promotion", "description": "Selection of high-quality bins as metagenome-assembled genomes in KBase by Dylan Chivian: CheckM (lineage workflow with filter) on the DAS Tool bin set, keeping bins that pass the thresholds; the selected bins were extracted as assemblies with their contigs unchanged. Recorded runs: " + params("run_checkM_lineage_wf_withFilter", ["completeness_perc", "contamination_perc", "reduced_tree"])},
        {"name": "chivian-2022-rast-annotation", "description": "Annotation of the extracted high-quality bins in KBase by Dylan Chivian with RAST (genome objects named <bin>.Assembly.RAST), with annotation ontology events added afterwards."},
    ]

    # ---- checks against CORAL, then the package
    ont = cb.Ontology()
    have = {t: cb.coral_names(t) for t in ("Reads", "Assembly", "Bin", "Genome", "Protocol")}
    for t in ("Reads", "Assembly", "Bin", "Genome"):
        new = [r["name"] for r in S[t]]; assert len(new) == len(set(new)), f"duplicate new {t} names"
        clash = set(new) & have[t]; assert not clash, f"{t} names already in CORAL: {sorted(clash)[:3]}"
    missing = {x for t in trimmed.values() for x in t["raw"]} - have["Reads"]; assert not missing, f"raw Reads not in CORAL: {sorted(missing)[:3]}"
    assert not {p["name"] for p in prot} & have["Protocol"]
    assert len({p[2] for p in plan}) == len(plan)
    for r in S["Reads"]:
        for k in ("read_type", "sequencing_technology"): r[k] = f"{ont.name[r[k]]} <{r[k]}>"
    if PKG.exists(): shutil.rmtree(PKG)
    pkg = cb.Package(PKG, ont)
    pkg.write_static(f"Protocol_chivian_2022_kbase_{DATE}.tsv", ["name", "description"], prot)
    pkg.write_static(f"Reads_chivian_2022_trimmed_{DATE}.tsv", ["name", "read_count", "read_type", "sequencing_technology", "link"], S["Reads"])
    pkg.write_static(f"Assembly_chivian_2022_kbase_{DATE}.tsv", ["name", "n_contigs", "link"], S["Assembly"])
    pkg.write_static(f"Bin_chivian_2022_das_tool_{DATE}.tsv", ["name", "assembly", "contigs"], S["Bin"])
    pkg.write_static(f"Genome_chivian_2022_mags_{DATE}.tsv", ["name", "n_contigs", "n_features", "link"], S["Genome"])
    lines = ["# prerequisites: PROCESS:0000055 Promote Bin installed (done 2026-12-15); the files are in the EDR",
             f"toolx.update_core('Protocol_chivian_2022_kbase_{DATE}.tsv', 'Protocol')", f"toolx.update_core('Reads_chivian_2022_trimmed_{DATE}.tsv', 'Reads')",
             f"toolx.update_core('Assembly_chivian_2022_kbase_{DATE}.tsv', 'Assembly')", f"toolx.update_core('Bin_chivian_2022_das_tool_{DATE}.tsv', 'Bin')",
             f"toolx.update_core('Genome_chivian_2022_mags_{DATE}.tsv', 'Genome')"]
    for ptype in ("Reads Processing", "Metagenome Assembly", "Binning", "Promote Bin", "Genome Annotation"):
        fn = f"process_{ptype.lower().replace(' ', '_')}_chivian_2022_{DATE}.tsv"; pkg.write_process(fn, procs[ptype]); lines.append(f"toolx.upload_process('{ptype}', '{fn}')")
    c = collections.Counter(n[0] for n in names)
    readme = f"""# Metagenome bins, batch 2 ({DATE}): Dylan Chivian's 2022 KBase narratives. DRAFT FOR REVIEW

Fifteen KBase "MG Assembly" narratives (GW271, FW106 and FW115-24 groundwater of 2017; twelve EB106 sediment
segments). Nothing here has been downloaded or applied.

| | Count |
| --- | --- |
| Trimmed paired read sets (inputs to an assembly or a binner) | {c['Reads (trimmed)']} |
| Assemblies (metaSPAdes, contigs >= 2,000 bp) | {c['Assembly']} on {len(by)} sources |
| DAS Tool bin sets / bins | {c['Bin set (DAS Tool)']} / {c['Bin']} |
| MAGs (CheckM "HQ" bins, promoted unchanged) | {c['MAG']} |
| MAG genomes (RAST) | {len(S['Genome'])} |
| Processes | {sum(len(v) for v in procs.values())} ({', '.join(f'{len(v)} {k}' for k, v in procs.items())}) |
| Manifest rows | {len(manifest)} |

- `names.tsv`: every object with its KBase name and reference and its new name.
- `edr/plan.tsv`: what is fetched from KBase and where it goes; `edr/manifest_rows.tsv`: the manifest rows.
- `static/`, `process/`, `import_to_coral.py`: the CORAL records. Person: {PERSON}; campaign: {CAMPAIGN}.
- Assemblies of one source are numbered by library date, then library name. MAGs are numbered per source in
  assembly then bin order. Each HQ bin was checked to have exactly the contigs of the DAS Tool bin it came from.
- The raw read libraries are existing CORAL Reads (same names as in KBase); they still lack Community and
  sequencing provenance, which is a separate package.
"""
    pkg.finish(import_lines=lines, readme=readme, summary=dict(c))

    def w(rel, header, rows):
        p = PKG / rel; p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="") as h:
            x = csv.writer(h, delimiter="\t", lineterminator="\n"); x.writerow(header); x.writerows(rows)
    w("names.tsv", ["object", "source", "kbase_name", "new_name", "n_contigs_or_reads", "bases_or_cds", "kbase_ref"], names)
    w("edr/plan.tsv", ["from", "what", "destination_in_shotgun_metagenomics"], plan)
    w("edr/manifest_rows.tsv", ["Sample ID", "Date", "Data Type", "File Name", "Method", "Inputs"], manifest)
    (PKG / "source").mkdir(exist_ok=True)
    with INV.open("rb") as i, gzip.open(PKG / "source" / "kb_inv.pkl.gz", "wb") as o: shutil.copyfileobj(i, o)
    print(readme.split("- `names.tsv`")[0])
    for n in names:
        if n[0] in ("Assembly",): print("  ", n[3].ljust(30), n[2][:70])
    print("MAGs without exactly one RAST genome:", sum(1 for n in names if n[3] == "(none registered)"))


if __name__ == "__main__":
    main()
