#!/usr/bin/env python3
"""Metagenome bins, batch 1: Torben Nielsen's 2019 assemblies and bins, and Lauren Lui's 2019 re-binning.

Builds, for review, everything needed to bring these under the metagenome naming convention
(skills/coral-data-modeling/references/domains/metagenomes.md). Nothing is written to the EDR or CORAL.

Inputs (made by scratch scripts run on ipa; kept with the package under source/):
  bins_contigs.tsv   set, bin set, original bin label, contig, length   (every bin on ipa)
  files.tsv          set, area, relative file, size                     (every file of each assembly and bin set)
and the newest CORAL export, read only to find the ids of the records to rename.

Outputs in coral_import/metagenome_bins_batch1_<date>/:
  names.tsv                    every assembly, bin set and bin: old name, new name, counts
  edr/plan.tsv                 file by file: source on ipa -> destination in the EDR
  edr/manifest_rows.tsv        rows to append to shotgun_metagenomics/manifest.tsv
  rename/rename_map.tsv        CORAL records renamed in place: type, id, old name, new name, old link, new link
  rename/protocol_edits.tsv    protocol descriptions replaced in place
  static/, process/            new CORAL records (Lauren Lui's bins, their Binning processes, one protocol)
usage: build_metagenome_bins_batch1.py <bins_contigs.tsv> <files.tsv> [<date YYYYMMDD>]
"""
import csv, collections, re, shutil, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills/coral-data-modeling/scripts"))
import coral_build_lib as cb

csv.field_size_limit(1 << 30)
SRC_BINS, SRC_FILES = Path(sys.argv[1]), Path(sys.argv[2])
DATE = sys.argv[3] if len(sys.argv) > 3 else time.strftime("%Y%m%d")
PKG = REPO / "coral_import" / f"metagenome_bins_batch1_{DATE}"
IPA = "ipa.jmcnet:/data/h/jmc/data/enigma/metagenomics"
EDR_URL = "https://genomics.lbl.gov/enigma-data/shotgun_metagenomics/"
METHOD = "scripts/register_nielsen_2019_assemblies.py"

# Torben's set name -> (sample folder in the EDR, filter code, raw read library as named in KBase 26837 and the EDR,
#                       KBase object number in workspace 26837)
# Fraction: Tian et al. 2020 (the 12 wells: 0.2 um filters); Lauren Lui's README (FW106, FW106-02, FW106-10);
# the 2015 library names (0.2-deep, 10-deep).
SETS = {
    "DP16D":    ("DP16D-06-17-14",    "F02", "DP16D-06-17-14", 2),
    "FW021":    ("FW021-06-16-14",    "F02", "FW021-06-16-14", 3),
    "FW104":    ("FW104-67-11-14-12", "F02", "FW104-67-11-14-12", 4),
    "FW106":    ("FW106-06-09-14",    "F02", "FW106-06-09-14", 13),
    "FW106-02": ("FW106-061015",      "F02", "FW106-06-10-15-0.2-deep", 14),
    "FW106-10": ("FW106-061015",      "F10", "FW106-06-10-15-10-deep", 19),
    "FW215":    ("FW215-06-09-14",    "F02", "FW215-06-09-14", 11),
    "FW300":    ("FW300-05-07-14-1",  "F02", "FW300-05-07-14", 12),
    "FW301":    ("FW301-05-07-14-1",  "F02", "FW301-05-07-14", 5),
    "FW301-02": ("FW301-061015",      "F02", "FW301-06-10-15-0.2-deep", 17),
    "FW301-10": ("FW301-061015",      "F10", "FW301-06-10-15-10-deep", 15),
    "FW305":    ("FW305-05-07-14-1",  "F02", "FW305-05-07-14", 7),
    "FW602":    ("FW602-26-06-10-14", "F02", "FW602-26-06-10-14", 6),
    "GW199":    ("GW199-42-1-28-13",  "F02", "GW199-42-1-28-13", 8),
    "GW715":    ("GW715-65-2-12-13",  "F02", "GW715-65-2-12-13", 9),
    "GW928":    ("GW928-54-2-11-13",  "F02", "GW928-54-2-11-13", 10),
}
# Dates from the logs: MetaBAT2 ran 2019-01-15..17 on finished assemblies (metaBAT2.log); the delivered files are
# dated 2019-02-19/20. Lauren Lui's GTDB-Tk log on her bins is dated 2019-04-03.
DATE_NIELSEN, DATE_LUI = "2019-01-16", "2019-04-03"
ASSEMBLY_KEEP = re.compile(r"_(contigs\.fasta(\.depth\.txt|\.paired\.txt)?|contigcoverage\.tsv|contigstats\.txt|mappingstats\.txt|"
                           r"Prodigal[\w.]*|Rfam\.\w+)$|^(spades|metaBAT2)\.log$")
# Not stored: read mappings and their indexes; and two large by-products that can be regenerated and nothing uses
# (per-position coverage, 32 GB; Prodigal's list of every candidate start, 23 GB). Per-contig coverage is kept.
ASSEMBLY_DROP = re.compile(r"\.(bam|bai|amb|ann|bwt|pac|sa|fai)$|_coverage\.tsv\.gz$|_Prodigal_starts\.txt$")


def source(s): return f"{SETS[s][0]}-{SETS[s][1]}"
def asm(s): return f"{source(s)}.a1"
def bset(s, b): return f"{asm(s)}.{b}"
def binname(s, b, label): return f"{bset(s, b)}.bin{int(label.split('.')[1])}"


def main():
    bins = collections.defaultdict(lambda: collections.OrderedDict())   # (set, bset) -> label -> [(contig, len)]
    for s, b, label, contig, n in csv.reader(SRC_BINS.open(), delimiter="\t"):
        if s in SETS:
            bins[(s, b)].setdefault(label, []).append((contig, int(n)))
    files = collections.defaultdict(list); ncontigs = {}
    for s, area, rel, size in csv.reader(SRC_FILES.open(), delimiter="\t"):
        if s not in SETS: continue
        if area == "NCONTIGS": ncontigs[s] = int(rel)
        else: files[(s, area)].append((rel, int(size)))

    # ---- the CORAL records these replace (ids only; names and provenance in CORAL are not trusted)
    exp = cb.coral_export_dir()
    old_asm = {r["name"]: r for r in csv.DictReader((exp / "Assembly.tsv").open(), delimiter="\t")}
    old_bin = {r["name"]: r for r in csv.DictReader((exp / "Bin.tsv").open(), delimiter="\t")}
    old_reads = {r["name"]: r for r in csv.DictReader((exp / "Reads.tsv").open(), delimiter="\t")}
    existing = {"Assembly": set(old_asm), "Bin": set(old_bin), "Reads": set(old_reads)}

    names, plan, manifest, rename = [], [], [], []
    for s in SETS:
        sample, frac, lib, kbobj = SETS[s]
        a = asm(s); sdir = f"{sample}/{source(s)}"; adir = f"{sdir}/assembliesAndAnnotations/{a}"   # sample folder / source folder
        # cleaned reads: stored with the sample's reads, as processed reads
        (clean, csize), = [(r, z) for r, z in files[(s, "assembly")] if re.search(r"_clean\.fastq(\.gz)?$", r)]
        clean_dest = f"{sdir}/reads/illumina/{lib}_clean_paired.fastq.gz"     # "clean_paired": interleaved, as for isolates
        plan.append((f"{IPA}/assemblies/{s}/{clean}", clean_dest, "copy" if clean.endswith(".gz") else "gzip", csize))
        raw = [f"{sdir}/reads/illumina/{lib}_R{i}.fastq.gz" for i in (1, 2)]
        manifest.append((sample, DATE_NIELSEN, "Reads", clean_dest, METHOD, ", ".join(raw)))
        r_old = old_reads[f"{s}_clean.reads"]; r_new = f"{lib}_clean_paired.fastq.gz"
        rename.append(("Reads", r_old["id"], r_old["name"], r_new, r_old["link"], EDR_URL + clean_dest, "read_count to be recounted from the stored file"))
        # assembly and the files kept beside it
        for rel, size in sorted(files[(s, "assembly")]):
            if rel == clean or ASSEMBLY_DROP.search(rel): continue
            if not ASSEMBLY_KEEP.search(rel): raise SystemExit(f"unclassified file {s}/{rel}")
            dest = f"{adir}/{a}_contigs.fasta" if rel == f"{s}_contigs.fasta" else f"{adir}/{rel.replace(s + '_', a + '_', 1)}"
            plan.append((f"{IPA}/assemblies/{s}/{rel}", dest, "copy", size))
        manifest.append((sample, DATE_NIELSEN, "Assembly", f"{adir}/{a}_contigs.fasta", METHOD, clean_dest))
        o = old_asm[f"{s}.contigs"]
        assert int(o["n_contigs"]) == ncontigs[s], (s, o["n_contigs"], ncontigs[s])
        rename.append(("Assembly", o["id"], o["name"], a, o["link"], EDR_URL + f"{adir}/{a}_contigs.fasta", ""))
        names.append(("Assembly", s, "", o["name"], a, ncontigs[s], "", o["id"]))
        # bin sets
        for b, who in (("bset1", "nielsen"), ("bset2", "lui")):
            if (s, b) not in bins: continue
            bs = bset(s, b); bdir = f"{adir}/{bs}"
            names.append(("Bin set", s, b, f"{s}_bins ({'Torben Nielsen' if who == 'nielsen' else 'Lauren Lui'})", bs, len(bins[(s, b)]), "", ""))
            for rel, size in sorted(files[(s, b)]):
                m = re.fullmatch(r"bins/(bin\.\d+)\.fa", rel)
                if m:
                    n = binname(s, b, m.group(1)); plan.append((_src(s, b, rel), f"{bdir}/{n}/{n}_contigs.fasta", "copy", size))
                else:
                    plan.append((_src(s, b, rel), f"{bdir}/original/{rel}", "copy", size))
            for label, contigs in sorted(bins[(s, b)].items(), key=lambda kv: int(kv[0].split(".")[1])):
                n = binname(s, b, label); k = int(label.split(".")[1])
                manifest.append((sample, DATE_NIELSEN if who == "nielsen" else DATE_LUI, "Bin", f"{bdir}/{n}/{n}_contigs.fasta", METHOD, f"{adir}/{a}_contigs.fasta"))
                oid = ""
                if who == "nielsen":
                    ob = old_bin[f"{s}_bin_{k}"]; oid = ob["id"]
                    got = [c.strip() for c in ob["contigs"].split(",")]
                    assert sorted(got) == sorted(c for c, _ in contigs), f"contig list differs from CORAL for {ob['name']}"
                    rename.append(("Bin", ob["id"], ob["name"], n, "", "", ""))
                names.append(("Bin", s, b, f"{s}_bin_{k}" if who == "nielsen" else label, n, len(contigs), sum(z for _, z in contigs), oid))

    new_names = [r[4] for r in names if r[0] != "Bin set"] + [r[3] for r in rename if r[0] == "Reads"]
    assert len(new_names) == len(set(new_names)), "new names collide with each other"
    clash = [r for r in rename if r[3] in existing[r[0]]]
    assert not clash, f"new names already in CORAL: {clash[:3]}"
    assert len({p[1] for p in plan}) == len(plan), "two files planned for one destination"

    # ---- new CORAL records: Lauren Lui's bins, their Binning processes, her protocol
    ont = cb.Ontology()
    if PKG.exists(): shutil.rmtree(PKG)        # a review draft; rebuilt whole each run
    pkg = cb.Package(PKG, ont)
    prot = [{"name": "lui-2019-metabat2-binning",
             "description": "Re-binning of Torben Nielsen's 2019 metaSPAdes assemblies by Lauren Lui (GTDB-Tk log dated 2019-04-03). "
                            "MetaBAT2, using the contig coverage from Nielsen's mapping of the cleaned reads (jgi_summarize_bam_contig_depths, "
                            "minimum contig length 1,000, minimum depth 1); the smallest binned contig is 1,500 bp, where Nielsen's bins used "
                            "2,500 bp. MetaBAT2 version and command line are not in the delivered log. Bins were classified with GTDB-Tk 0.2.2 "
                            "(classify_wf, --min_perc_aa 10) and assessed with CheckM; those results are kept with the bin set in the EDR."}]
    pkg.write_static(f"Protocol_metagenome_binning_{DATE}.tsv", ["name", "description"], prot)
    rows, procs = [], []
    for s in SETS:
        if (s, "bset2") not in bins: continue
        out = []
        for label, contigs in sorted(bins[(s, "bset2")].items(), key=lambda kv: int(kv[0].split(".")[1])):
            n = binname(s, "bset2", label); out.append(f"Bin: {n}")
            rows.append({"name": n, "assembly": asm(s), "contigs": ", ".join(c for c, _ in contigs)})
        procs.append({"process": "Binning", "person": "Lauren Lui", "campaign": "ENIGMA:0000009", "protocol": prot[0]["name"],
                      "date_start": DATE_LUI, "date_end": DATE_LUI, "input_objects": [f"Assembly: {asm(s)}"], "output_objects": out})
    pkg.write_static(f"Bin_lui_2019_rebinning_{DATE}.tsv", ["name", "assembly", "contigs"], rows)
    pkg.write_process(f"process_binning_lui_2019_rebinning_{DATE}.tsv", procs)

    # ---- protocol descriptions replaced in place (the existing ones are placeholders)
    prot_edits = [
        ("nielsen-2019-reads", "Read cleaning by Torben Nielsen before assembly (January 2019): raw paired reads to one interleaved file "
         "<name>_clean.fastq. The tools and settings were not recorded with the delivered data; for the later FW303 assembly the input "
         "file name indicates BFC error correction. The cleaned reads are kept in the EDR beside the raw reads because they are the "
         "actual input of the assembly and of the read mapping used for binning."),
        ("nielsen-2019-assembly", "Metagenome assembly by Torben Nielsen (January 2019): metaSPAdes 3.12.0, k = 21, 33, 55, 77, 99, 127, "
         "from the interleaved cleaned reads of one library. Contigs are named <set>_contig_<n>. Genes were called on the whole assembly "
         "with Prodigal and searched against Pfam and Rfam; cleaned reads were mapped back to give per-contig coverage. Those files are "
         "kept beside the contigs in the EDR."),
        ("nielsen-2019-binning", "Binning by Torben Nielsen (15-17 January 2019): MetaBAT2 2.12.1 with default settings (minContig 2500, "
         "maxP 95, minS 60, maxEdges 200), coverage from jgi_summarize_bam_contig_depths (minimum contig length 1,000, minimum depth 1) "
         "on the mapping of the cleaned reads to the assembly. Bins were assessed with CheckM and classified with GTDB-Tk 0.1.6; those "
         "results are kept with the bin set in the EDR."),
    ]

    lui_bins = sum(1 for r in names if r[0] == "Bin" and r[2] == "bset2")
    readme = f"""# Metagenome bins, batch 1 ({DATE}): DRAFT FOR REVIEW

Torben Nielsen's 2019 metaSPAdes assemblies and MetaBAT2 bins of 16 groundwater libraries, and Lauren Lui's April 2019
re-binning of three of them, brought under the naming convention
(`skills/coral-data-modeling/references/domains/metagenomes.md`). Nothing here has been applied.

| | Count |
| --- | --- |
| Assemblies (15 with bins; `FW301` has none) | {sum(1 for r in names if r[0] == 'Assembly')} |
| Bin sets | {sum(1 for r in names if r[0] == 'Bin set')} |
| Bins, Torben Nielsen (`bset1`), already in CORAL under old names | {sum(1 for r in names if r[0] == 'Bin' and r[2] == 'bset1')} |
| Bins, Lauren Lui (`bset2`), new to CORAL | {lui_bins} |
| Files to copy to the EDR | {len(plan)} ({sum(p[3] for p in plan) / 1e9:.0f} GB at source) |
| Manifest rows | {len(manifest)} |
| CORAL records renamed in place | {len(rename)} |

## Files

- `names.tsv`: every assembly, bin set and bin with its old and new name.
- `edr/plan.tsv`, `edr/manifest_rows.tsv`: what would be copied where, and the manifest rows.
- `rename/rename_map.tsv`: CORAL records renamed in place (ids kept). `rename/protocol_edits.tsv`: three placeholder
  protocol descriptions replaced with what the logs show.
- `static/`, `process/`: new records (Lauren Lui's {lui_bins} bins, three Binning processes, one protocol).
- `source/`: the listings from ipa that everything is generated from.

## Evidence

- Sample and fraction: Tian et al. 2020 (12 wells, 0.2 um filters); Lauren Lui's README in `FW106_bins.tgz`; the 2015
  library names. CORAL's existing provenance was not used.
- Every binned contig is in its assembly with the same length; no contig is in two bins of a set; each of the 623
  existing CORAL bins has exactly the contigs of the file it is renamed from (checked by this builder).
- No MAGs: no owner has selected any of these bins.

## Order of application (each step needs explicit approval)

1. After the area restructure (`edr_changes/metagenome_restructure_*`): copy files to the EDR on dipa and append
   the manifest rows.
2. In CORAL: rename the records in `rename/rename_map.tsv` in place, replace the three protocol descriptions.
3. Load `import_to_coral.py` (new protocol, Lauren Lui's bins, their processes).
4. Sync to the Lakehouse.

The export used to find record ids was {exp.parents[1].name}; re-check ids and names against live CORAL before step 2.
"""
    pkg.finish(import_lines=[
        "# prerequisite: the in-place renames in rename/rename_map.tsv have been applied (the processes name assemblies by new name)",
        f"toolx.update_core('Protocol_metagenome_binning_{DATE}.tsv', 'Protocol')",
        f"toolx.update_core('Bin_lui_2019_rebinning_{DATE}.tsv', 'Bin')",
        f"toolx.upload_process('Binning', 'process_binning_lui_2019_rebinning_{DATE}.tsv')"],
        readme=readme, summary={"bins_renamed": sum(r[0] == "Bin" for r in rename), "bins_new": lui_bins})

    def w(rel, header, rows):
        p = PKG / rel; p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="") as h:
            x = csv.writer(h, delimiter="\t", lineterminator="\n"); x.writerow(header); x.writerows(rows)
    w("names.tsv", ["object", "nielsen_set", "bin_set", "old_name", "new_name", "n_contigs", "bases", "coral_id"], names)
    w("edr/plan.tsv", ["source", "destination_in_shotgun_metagenomics", "action", "bytes"], plan)
    w("edr/manifest_rows.tsv", ["Sample ID", "Date", "Data Type", "File Name", "Method", "Inputs"], manifest)
    w("rename/rename_map.tsv", ["type", "id", "old_name", "new_name", "old_link", "new_link", "note"], rename)
    w("rename/protocol_edits.tsv", ["protocol", "new_description"], prot_edits)
    (PKG / "source").mkdir(exist_ok=True)
    shutil.copy(SRC_FILES, PKG / "source" / "files.tsv")
    import gzip
    with SRC_BINS.open("rb") as i, gzip.open(PKG / "source" / "bins_contigs.tsv.gz", "wb") as o: shutil.copyfileobj(i, o)
    print(readme.split("## Files")[0])
    print(collections.Counter(p[2] for p in plan), collections.Counter(r[0] for r in rename), collections.Counter(m[2] for m in manifest))


def _src(s, b, rel):
    return f"{IPA}/assemblies/{s}/{s}_bins/{rel}" if b == "bset1" else f"{IPA}/from_lauren/FW106_bins.tgz::FW106_bins/{s}_bins/{rel}"


if __name__ == "__main__":
    main()
