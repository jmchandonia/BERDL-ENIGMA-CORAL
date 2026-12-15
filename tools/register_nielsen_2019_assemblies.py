#!/usr/bin/env python3
"""Register Torben Nielsen's 2019 metagenome assemblies and bins, and Lauren Lui's re-binning, in the EDR.

Run on dipa, in /data/edr/shotgun_metagenomics, as the manifest's Method for these rows:

    scripts/register_nielsen_2019_assemblies.py <package dir>            # dry run: says what it would do
    scripts/register_nielsen_2019_assemblies.py <package dir> --apply    # copies, then appends manifest rows

<package dir> is a copy of coral_import/metagenome_bins_batch1_<date>/ from the BERDL-ENIGMA-CORAL repository; it
supplies edr/plan.tsv (source on ipa -> destination), edr/manifest_rows.tsv and source/bins_contigs.tsv.gz.

Rules: a destination that exists is never overwritten (same size: skipped; different size: reported and left alone);
files are written under a temporary name and renamed when complete; manifest rows are appended only when every file
of the plan is in place, and only rows not already present; the manifest is copied to manifest-<yymmdd>.tsv first.
Sources are pulled from ipa over ssh (rsync per file; Lauren Lui's archive is fetched once to /tmp and read locally).
"""
import csv, collections, gzip, os, shutil, subprocess, sys, time

EDR = os.getcwd()


def run(cmd, out=None):
    if out is None:
        subprocess.run(cmd, check=True)
    else:
        with open(out, "wb") as h:
            subprocess.run(cmd, check=True, stdout=h)


SSH = ["ssh", "-o", "ControlMaster=auto", "-o", "ControlPath=/tmp/edr-reg-%r@%h-%p", "-o", "ControlPersist=600", "-o", "BatchMode=yes"]
_archives = {}


def archive(host_archive):
    """Fetch an archive from the source host once, to a temporary file here, and open it."""
    if host_archive not in _archives:
        import tarfile, tempfile
        host, path = host_archive.split(":", 1)
        tmp = tempfile.NamedTemporaryFile(prefix="edr-reg-", suffix=".tgz", dir="/tmp", delete=False).name
        run(SSH + [host, f"cat '{path}'"], out=tmp)
        _archives[host_archive] = (tmp, tarfile.open(tmp))
    return _archives[host_archive][1]


def fetch(src, dest, action):
    tmp = dest + ".part"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if "::" in src:                                   # host:archive::member
        host_archive, member = src.split("::")
        with archive(host_archive).extractfile(member) as i, open(tmp, "wb") as o:
            shutil.copyfileobj(i, o)
    elif action == "gzip":
        host, path = src.split(":", 1)
        run(SSH + [host, f"gzip -c '{path}'"], out=tmp)
    else:
        run(["rsync", "-a", "--inplace", "-e", " ".join(SSH), src, tmp])
    os.chmod(tmp, 0o644)
    os.rename(tmp, dest)


def main():
    if len(sys.argv) < 2 or not os.path.exists("manifest.tsv"):
        sys.exit(__doc__)
    pkg, apply = sys.argv[1], "--apply" in sys.argv
    plan = list(csv.DictReader(open(f"{pkg}/edr/plan.tsv"), delimiter="\t"))
    todo, skip, conflict = [], 0, []
    for r in plan:
        dest = r["destination_in_shotgun_metagenomics"]
        if os.path.exists(dest):
            same = r["action"] == "gzip" or os.path.getsize(dest) == int(r["bytes"])
            if same: skip += 1
            else: conflict.append(dest)
        else:
            todo.append(r)
    print(f"{len(plan)} files planned: {skip} already in place, {len(todo)} to copy "
          f"({sum(int(r['bytes']) for r in todo) / 1e9:.1f} GB at source), {len(conflict)} exist with a different size")
    for c in conflict[:20]: print("  DIFFERENT SIZE, left alone:", c)
    if not apply:
        for r in todo[:5]: print("  would copy", r["source"], "->", r["destination_in_shotgun_metagenomics"])
        print("dry run; nothing written. Add --apply to copy."); return
    if conflict: sys.exit("resolve the conflicts first")
    todo.sort(key=lambda r: int(r["bytes"]))           # small files first, so a problem shows up early
    for i, r in enumerate(todo, 1):
        fetch(r["source"], r["destination_in_shotgun_metagenomics"], r["action"])
        if i % 500 == 0 or int(r["bytes"]) > 5e9: print(f"  {i}/{len(todo)} {time.strftime('%H:%M:%S')} {r['destination_in_shotgun_metagenomics']}", flush=True)
    for tmp, tf in _archives.values():
        tf.close(); os.remove(tmp)
    # bins.tsv: the generated index of each bin set (bin, original label, contig, length)
    names = {(r["nielsen_set"], r["bin_set"], r["old_name"].replace(r["nielsen_set"] + "_bin_", "bin.")): r["new_name"]
             for r in csv.DictReader(open(f"{pkg}/names.tsv"), delimiter="\t") if r["object"] == "Bin"}
    sets = collections.defaultdict(list)
    for s, b, label, contig, n in csv.reader(gzip.open(f"{pkg}/source/bins_contigs.tsv.gz", "rt"), delimiter="\t"):
        if (s, b, label) in names:
            sets[names[(s, b, label)].rsplit(".bin", 1)[0]].append((names[(s, b, label)], label, contig, n))
    dirs = {os.path.dirname(os.path.dirname(r["destination_in_shotgun_metagenomics"])) for r in plan
            if "/original/" not in r["destination_in_shotgun_metagenomics"] and ".bset" in r["destination_in_shotgun_metagenomics"]}
    for d in sorted(dirs):
        bs = os.path.basename(d); out = f"{d}/{bs}.bins.tsv"
        if not os.path.exists(out):
            with open(out, "w", newline="") as h:
                w = csv.writer(h, delimiter="\t", lineterminator="\n"); w.writerow(["bin", "original_label", "contig", "length"]); w.writerows(sets[bs])
    # manifest
    missing = [r["destination_in_shotgun_metagenomics"] for r in plan if not os.path.exists(r["destination_in_shotgun_metagenomics"])]
    if missing: sys.exit(f"{len(missing)} files still missing; manifest not changed")
    have = {tuple(r) for r in csv.reader(open("manifest.tsv"), delimiter="\t")}
    rows = [r for r in list(csv.reader(open(f"{pkg}/edr/manifest_rows.tsv"), delimiter="\t"))[1:] if tuple(r) not in have]
    if rows:
        shutil.copy2("manifest.tsv", f"manifest-{time.strftime('%y%m%d')}.tsv")
        with open("manifest.tsv", "a", newline="") as h:
            csv.writer(h, delimiter="\t", lineterminator="\n").writerows(rows)
    print(f"copied {len(todo)} files; wrote {len(dirs)} bins.tsv; appended {len(rows)} manifest rows")


if __name__ == "__main__":
    main()
