#!/usr/bin/env python3
"""Fetch Dylan Chivian's 2022 KBase metagenome objects into a staging copy of the EDR layout.

    register_chivian_2022_kbase.py <package dir> <staging dir> [--only <workspace id>] [--skip-reads]

<package dir> is coral_import/metagenome_bins_batch2_kbase_<date>/ (edr/plan.tsv, static/Bin_*.tsv, names.tsv).
Files are written under <staging dir> at their destination paths in shotgun_metagenomics; a second step copies the
staging tree to the EDR (never overwriting) and appends the manifest rows. The KBase token is read from the
repository .env (KBASE_AUTH_TOKEN) and is not written anywhere.

Per kind of plan row:
  reads      the library's interleaved fastq.gz from the KBase blob store; size and MD5 checked
  assembly   the assembly FASTA; contig count checked against the object
  bins       one FASTA per DAS Tool bin, cut from the staged assembly using the bin's contig list (package Bin table);
             every contig must be in the assembly and in one bin only; writes <bin set>.bins.tsv
  MAG        the bin extracted in KBase as an assembly; must have exactly the sequences of the bin it was promoted from
  genome     GFF3, protein FASTA and gene FASTA written from the KBase genome object (RAST)
A file already staged is skipped. Everything is written to <name>.part and renamed when complete and checked.
"""
import csv, hashlib, json, os, re, sys, time, collections
from pathlib import Path
import requests

csv.field_size_limit(1 << 30)
REPO = Path(__file__).resolve().parents[1]
ENV = Path(os.environ.get("KBASE_ENV_FILE", REPO / ".env"))
TOK = [l.split("=", 1)[1].strip().strip('"').strip("'") for l in ENV.read_text().splitlines() if l.startswith("KBASE_AUTH_TOKEN=")][0]
KB = "https://kbase.us/services"


def rpc(service, method, params):
    j = requests.post(f"{KB}/{service}", headers={"Authorization": TOK}, json={"method": method, "version": "1.1", "id": "1", "params": [params]}, timeout=1800).json()
    if "error" in j: raise RuntimeError(str(j["error"].get("message", j["error"]))[:300])
    return j["result"][0]


def obj(ref, included=None):
    spec = {"ref": ref}
    if included: spec["included"] = included
    return rpc("ws", "Workspace.get_objects2", {"objects": [spec]})["data"][0]["data"]


def blob(node, dest, size=None, md5=None):
    tmp = str(dest) + ".part"; h = hashlib.md5(); n = 0
    with requests.get(f"{KB}/shock-api/node/{node}?download", headers={"Authorization": "OAuth " + TOK}, stream=True, timeout=3600) as r:
        r.raise_for_status()
        with open(tmp, "wb") as o:
            for chunk in r.iter_content(1 << 22):
                o.write(chunk); h.update(chunk); n += len(chunk)
    if size is not None and n != size: raise RuntimeError(f"{dest}: got {n} bytes, expected {size}")
    if md5 and h.hexdigest() != md5: raise RuntimeError(f"{dest}: MD5 {h.hexdigest()} differs from KBase's {md5}")
    os.rename(tmp, dest)


def fasta(path):
    name, seq = None, []
    with open(path) as h:
        for line in h:
            if line.startswith(">"):
                if name is not None: yield name, "".join(seq)
                name, seq = line[1:].split()[0], []
            else: seq.append(line.strip())
    if name is not None: yield name, "".join(seq)


def write_fasta(path, records):
    tmp = str(path) + ".part"
    with open(tmp, "w") as o:
        for n, s in records:
            o.write(f">{n}\n"); o.writelines(s[i:i + 60] + "\n" for i in range(0, len(s), 60))
    os.rename(tmp, path)


def genome_files(ref, gff, mag):
    g = obj(ref); stem = str(gff)[:-len(".gff")]
    feats = {f["id"]: f for f in g["features"]}; cds = {c["parent_gene"]: c for c in g.get("cdss", [])}
    rows, prot, genes = [], [], []
    for i, f in enumerate(sorted(g["features"], key=lambda f: (f["location"][0][0], f["location"][0][1] if f["location"][0][2] == "+" else f["location"][0][1] - f["location"][0][3] + 1)), 1):
        gid = f"{mag}_{i:05d}"; c = cds.get(f["id"], {})
        func = "; ".join(x for x in (f.get("functions") or c.get("functions") or []) if x) or "hypothetical protein"
        for contig, start, strand, length in f["location"]:
            lo, hi = (start, start + length - 1) if strand == "+" else (start - length + 1, start)
            rows.append((contig, "RAST", "CDS", lo, hi, ".", strand, "0", f"ID={gid};product={func.replace(';', '%3B').replace('=', '%3D')};kbase_id={f['id']}"))
        if f.get("protein_translation"): prot.append((f"{gid} {func}", f["protein_translation"]))
        if f.get("dna_sequence"): genes.append((f"{gid} {func}", f["dna_sequence"]))
    for f in g.get("non_coding_features", []):
        for contig, start, strand, length in f["location"]:
            lo, hi = (start, start + length - 1) if strand == "+" else (start - length + 1, start)
            rows.append((contig, "RAST", f.get("type", "misc_feature"), lo, hi, ".", strand, ".", f"kbase_id={f['id']}" + (";product=" + "; ".join(f["functions"]).replace(";", "%3B") if f.get("functions") else "")))
    write_fasta(stem + "_proteins.faa", prot); write_fasta(stem + "_genes.fna", genes)
    tmp = str(gff) + ".part"
    with open(tmp, "w") as o:
        o.write(f"##gff-version 3\n# written from KBase genome object {ref} ({g.get('id')}); taxonomy assigned in KBase: {g.get('taxonomy', '')}\n")
        csv.writer(o, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, quotechar=None, escapechar="\\").writerows(rows)
    os.rename(tmp, gff)
    return len(g["features"]), len(prot)


def main():
    if len(sys.argv) < 3: sys.exit(__doc__)
    pkg, stage = Path(sys.argv[1]), Path(sys.argv[2])
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    skip_reads = "--skip-reads" in sys.argv
    plan = list(csv.DictReader((pkg / "edr/plan.tsv").open(), delimiter="\t"))
    bins = collections.defaultdict(list)
    for f in (pkg / "static").glob("Bin_*.tsv"):
        for r in csv.DictReader(f.open(), delimiter="\t"): bins[r["assembly"]].append((r["name"], r["contigs"].split(", ")))
    orig = {r["new_name"]: r["kbase_name"] for r in csv.DictReader((pkg / "names.tsv").open(), delimiter="\t") if r["object"] == "Bin"}
    done = collections.Counter(); problems = []
    for r in plan:
        ref = r["from"].replace("KBase: ", ""); what = r["what"].split(" ")[0]; dest = stage / r["destination_in_shotgun_metagenomics"]
        if only and not ref.startswith(only + "/"): continue
        try:
            if what == "reads":
                if skip_reads or dest.exists(): done["reads skipped" if skip_reads else "already staged"] += 1; continue
                d = obj(ref, ["lib1", "interleaved", "lib2"]); assert d.get("interleaved") and "lib2" not in d, "not one interleaved file"
                dest.parent.mkdir(parents=True, exist_ok=True)
                blob(d["lib1"]["file"]["id"], dest, d["lib1"].get("size"), d["lib1"]["file"].get("remote_md5")); done["reads"] += 1
                print(time.strftime("%H:%M:%S"), "reads", dest.name, flush=True)
            elif what == "assembly":
                if dest.exists(): done["already staged"] += 1; continue
                d = obj(ref, ["fasta_handle_ref", "num_contigs"]); h = rpc("handle_service", "AbstractHandle.hids_to_handles", [d["fasta_handle_ref"]])[0]
                dest.parent.mkdir(parents=True, exist_ok=True); blob(h["id"], dest)
                n = sum(1 for _ in fasta(dest)); assert n == d["num_contigs"], f"{n} contigs, KBase says {d['num_contigs']}"
                done["assembly"] += 1
            elif what == "bin":
                bdir = dest; an = bdir.name.rsplit(".bset", 1)[0]; index = bdir / f"{bdir.name}.bins.tsv"
                if index.exists(): done["already staged"] += 1; continue
                seqs = dict(fasta(bdir.parent / f"{an}_contigs.fasta")); seen = collections.Counter(); rows = []
                for bn, contigs in bins[an]:
                    missing = [c for c in contigs if c not in seqs]; assert not missing, f"{bn}: {len(missing)} contigs not in the assembly"
                    (bdir / bn).mkdir(parents=True, exist_ok=True); write_fasta(bdir / bn / f"{bn}_contigs.fasta", [(c, seqs[c]) for c in contigs])
                    for c in contigs: seen[c] += 1; rows.append((bn, orig[bn], c, len(seqs[c])))
                assert not [c for c, k in seen.items() if k > 1], "a contig is in two bins"
                with index.open("w", newline="") as o:
                    w = csv.writer(o, delimiter="\t", lineterminator="\n"); w.writerow(["bin", "original_label", "contig", "length"]); w.writerows(rows)
                done["bin sets"] += 1; done["bins"] += len(bins[an])
            elif what == "MAG":
                if dest.exists(): done["already staged"] += 1; continue
                d = obj(ref, ["fasta_handle_ref"]); h = rpc("handle_service", "AbstractHandle.hids_to_handles", [d["fasta_handle_ref"]])[0]
                dest.parent.mkdir(parents=True, exist_ok=True); tmp = Path(str(dest) + ".kbase"); blob(h["id"], tmp)
                mag = dict(fasta(tmp))
                brow = [x for x in csv.DictReader((pkg / "edr/manifest_rows.tsv").open(), delimiter="\t") if x["File Name"] == r["destination_in_shotgun_metagenomics"]][0]
                binfile = stage / brow["Inputs"].split(",")[0]
                assert mag == dict(fasta(binfile)), "KBase's extracted bin differs from the DAS Tool bin"
                os.rename(tmp, dest); done["MAGs"] += 1
            elif what == "genome":
                if dest.exists(): done["already staged"] += 1; continue
                nf, np_ = genome_files(ref, dest, dest.name[:-len("_RAST.gff")]); done["genomes"] += 1
        except Exception as e:
            problems.append((r["destination_in_shotgun_metagenomics"], str(e)[:200])); print("PROBLEM", r["destination_in_shotgun_metagenomics"], str(e)[:200], flush=True)
    print(dict(done)); print(f"{len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
