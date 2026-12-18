#!/usr/bin/env python3
"""Quality and taxonomy of metagenome bins and MAGs (CheckM2 and GTDB-Tk), run by run_all_mg.pl.

Works from the Bin and Genome rows of the shotgun manifest. Each tool is run once per *bin set*, over all its
bins together (GTDB-Tk reloads its reference data on every run, so one run per bin would be far slower):

    <bin set>/checkm2/quality_report.tsv            CheckM2 output folder
    <bin set>/gtdbtk-2.7.2/gtdbtk.*.summary.tsv     GTDB-Tk output folder
    <bin set>/<bin set>.quality.tsv                 one row per bin: completeness, contamination, N50, classification

A MAG has the same contigs as the bin it was promoted from, so it is not run again: the bin with the the same
contigs (same source, same contig names and lengths) is found and its values are written beside the MAG, in the format of the
isolate area:

    <MAG folder>/<mag>_checkm2_summary.tsv          Completeness / Contamination / N50
    <MAG folder>/<mag>_gtdbtk-2.7.2_summary.tsv     the bin's GTDB-Tk summary row, under the MAG's name

A tool writes into a temporary folder that is renamed when it finishes, so an interrupted run is redone.
Python 3.6 compatible (niya).   run_bin_quality_mg.py [--dry-run] [--only <bin set name>] [--threads 10]
"""
import argparse, csv, glob, hashlib, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
AREA = os.path.dirname(HERE)
APPS = os.path.join(os.path.dirname(AREA), "genome_processing", "local_apps")
GTDBTK = "gtdbtk-2.7.2"

ap = argparse.ArgumentParser()
ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--only", action="append", default=[])
ap.add_argument("--threads", type=int, default=10)
args = ap.parse_args()


def say(msg):
    print(msg); sys.stdout.flush()


def run_tool(script, out_dir):
    """Run a bash script that writes into out_dir + '.tmp'; rename on success."""
    tmp = out_dir + ".tmp"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    r = subprocess.call(["bash", "-c", script.replace("@OUT@", tmp)])
    if r != 0:
        say("  FAILED (exit %d); left %s" % (r, tmp)); return False
    os.rename(tmp, out_dir); return True


def contig_signature(path):
    """Identity of a set of contigs whatever their order or line wrapping: md5 over sorted 'id length' pairs."""
    sizes, cur = {}, None
    with open(path) as fh:
        for line in fh:
            if line.startswith(">"):
                cur = line[1:].split()[0]; sizes[cur] = 0
            elif cur is not None:
                sizes[cur] += len(line.strip())
    return hashlib.md5("\n".join("%s %d" % kv for kv in sorted(sizes.items())).encode()).hexdigest()


def read_tsv(path):
    with open(path) as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


# ---------------------------------------------------------------- manifest
sets, mags = {}, {}
with open(os.path.join(AREA, "manifest.tsv")) as fh:
    for row in csv.DictReader(fh, delimiter="\t"):
        f = row["File Name"]
        if row["Data Type"] == "Bin" and f.endswith("_contigs.fasta"):
            sets.setdefault(os.path.dirname(os.path.dirname(f)), []).append(f)
        elif row["Data Type"] == "Genome":
            d = os.path.dirname(f)
            if ".mag" in os.path.basename(d):
                mags[d] = None
if args.only:
    sets = {d: v for d, v in sets.items() if os.path.basename(d) in args.only}
say("%d bin sets, %d bins, %d MAGs in the manifest" % (len(sets), sum(len(v) for v in sets.values()), len(mags)))

# ---------------------------------------------------------------- the two tools, per bin set
todo = 0
for d in sorted(sets):
    name = os.path.basename(d); full = os.path.join(AREA, d)
    bins = sorted(os.path.join(AREA, f) for f in sets[d] if os.path.isfile(os.path.join(AREA, f)))
    if len(bins) != len(sets[d]):
        say("%s: %d of %d bin files missing; skipped" % (name, len(sets[d]) - len(bins), len(sets[d]))); continue
    need_c = not os.path.isfile(os.path.join(full, "checkm2", "quality_report.tsv"))
    need_g = not os.path.isdir(os.path.join(full, GTDBTK))
    if not (need_c or need_g):
        continue
    todo += 1
    say("%s: %d bins%s%s" % (name, len(bins), "; CheckM2" if need_c else "", "; GTDB-Tk" if need_g else ""))
    if args.dry_run:
        continue
    lst = os.path.join(full, "." + name + ".bin_files.txt")
    with open(lst, "w") as fh:
        for b in bins:
            fh.write("%s\t%s\n" % (b, os.path.basename(b)[:-len("_contigs.fasta")]))
    if need_c:
        run_tool("conda run --prefix {a}/checkm2/conda/checkm2 checkm2 predict -i $(cut -f1 {l} | tr '\\n' ' ') -o @OUT@ "
                 "--database_path {a}/checkm2/database/CheckM2_database/uniref100.KO.1.dmnd --threads {t} > /dev/null 2>&1"
                 .format(a=APPS, l=lst, t=args.threads), os.path.join(full, "checkm2"))
    if need_g:
        run_tool('eval "$(conda shell.bash hook)"; conda activate {a}/{g}/conda/{g}; '
                 "export GTDBTK_DATA_PATH={a}/{g}/conda/{g}/share/gtdbtk-{v}/db; "
                 "gtdbtk classify_wf --batchfile {l} --out_dir @OUT@ --cpus {t} > /dev/null 2>&1"
                 .format(a=APPS, g="gtdb-tk-2.7.2", v="2.7.2", l=lst, t=args.threads), os.path.join(full, GTDBTK))
    os.remove(lst)
if args.dry_run:
    say("%d bin sets need a run" % todo); sys.exit(0)

# ---------------------------------------------------------------- per-bin-set table
COLS = ["bin", "completeness", "contamination", "contig_N50", "genome_size", "GC_content", "gtdb_classification",
        "gtdb_closest_reference", "gtdb_closest_ani", "gtdb_classification_method"]
by_bin = {}
done_sets = set()
for d in sorted(sets):
    name = os.path.basename(d); full = os.path.join(AREA, d)
    qr = os.path.join(full, "checkm2", "quality_report.tsv"); gdir = os.path.join(full, GTDBTK)
    if not (os.path.isfile(qr) and os.path.isdir(gdir)):
        continue
    gt, gt_header = {}, None
    for f in sorted(glob.glob(os.path.join(gdir, "gtdbtk.*.summary.tsv"))):
        for r in read_tsv(f):
            gt[r["user_genome"]] = r; gt_header = gt_header or list(r.keys())
    done_sets.add(name)
    rows = []
    for r in read_tsv(qr):
        b = r["Name"][:-len("_contigs")] if r["Name"].endswith("_contigs") else r["Name"]
        g = gt.get(b, {})
        rows.append([b, r.get("Completeness", ""), r.get("Contamination", ""), r.get("Contig_N50", ""),
                     r.get("Genome_Size", ""), r.get("GC_Content", ""), g.get("classification", "Unclassified"),
                     g.get("closest_genome_reference", ""), g.get("closest_genome_ani", ""), g.get("classification_method", "")])
        by_bin[b] = (rows[-1], g, gt_header, os.path.join(AREA, d, b, b + "_contigs.fasta"))
    rows.sort(key=lambda r: int(r[0].rsplit(".bin", 1)[1]) if r[0].rsplit(".bin", 1)[-1].isdigit() else 0)
    out = os.path.join(full, name + ".quality.tsv")
    text = "\t".join(COLS) + "\n" + "".join("\t".join(r) + "\n" for r in rows)
    if not os.path.isfile(out) or open(out).read() != text:
        with open(out, "w") as fh:
            fh.write(text)
        say("wrote %s (%d bins)" % (os.path.basename(out), len(rows)))

# ---------------------------------------------------------------- MAGs: values of the bin with identical contigs
bin_md5 = {}
for d in sorted(mags):
    full = os.path.join(AREA, d); mag = os.path.basename(d).rsplit(".", 1)[0]
    contigs = os.path.join(full, mag + "_contigs.fasta")
    s1 = os.path.join(full, mag + "_checkm2_summary.tsv"); s2 = os.path.join(full, mag + "_" + GTDBTK + "_summary.tsv")
    if (os.path.isfile(s1) and os.path.isfile(s2)) or not os.path.isfile(contigs):
        continue
    source = mag.rsplit(".mag", 1)[0]
    cands = [b for b in by_bin if b.startswith(source + ".a")]
    if not cands:
        continue
    want = contig_signature(contigs); hit = None
    for b in cands:
        if b not in bin_md5:
            bin_md5[b] = contig_signature(by_bin[b][3])
        if bin_md5[b] == want:
            hit = b; break
    if not hit:
        # say so only when every bin set of the source has results; until then the bin may just not be done yet
        if all(os.path.basename(s) in done_sets for s in sets if os.path.basename(s).startswith(source + ".a")):
            say("%s: no bin with the same contigs in any bin set of %s" % (mag, source))
        continue
    row, g, header, _ = by_bin[hit]
    with open(s1, "w") as fh:
        fh.write("Completeness\t%s\nContamination\t%s\nN50\t%s\nBin\t%s\n" % (row[1], row[2], row[3], hit))
    with open(s2, "w") as fh:
        if g:
            g = dict(g); g["user_genome"] = mag
            fh.write("\t".join(header) + "\n" + "\t".join(g.get(k, "") for k in header) + "\n")
        else:
            fh.write("user_genome\tclassification\n%s\tUnclassified\n" % mag)
    say("%s: summaries written from %s" % (mag, hit))
say("done")
