#!/usr/bin/env python3
"""Plan (dry run only) the restructure of the EDR shotgun_metagenomics area to: one folder per sample, and beneath
it one folder per source (sample + filter fraction) where the sample has fractions.

Reads the live area read-only and writes, for review:
  sources.tsv        sample folder, source, fraction, libraries, which library the existing coverage file came from
  moves.tsv          every file: old path -> new path
  manifest_new.tsv   the manifest with File Name rewritten (no other column changes)
usage: plan_edr_metagenome_restructure.py <shotgun_metagenomics dir> <output dir>
"""
import csv, os, re, sys, collections

EDR, OUT = sys.argv[1], sys.argv[2]
SKIP = {"cleanup", "mapped_psl", "raw_sequencing_archive_files", "scripts"}
# The 12 wells of Tian et al. 2020: filtered "with 0.2-um filters"; library names carry no fraction.
TIAN12 = {"DP16D-06-17-14", "FW021-06-16-14", "FW104-67-11-14-12", "FW106-06-09-14", "FW215-06-09-14", "FW300-05-07-14-1",
          "FW301-05-07-14-1", "FW305-05-07-14-1", "FW602-26-06-10-14", "GW199-42-1-28-13", "GW715-65-2-12-13", "GW928-54-2-11-13"}


def fraction(folder, lib):
    m = re.search(r"-(F01|F02|F8|F10)(-|$)", lib)
    if m: return m.group(1), "library name"
    if "0.2-deep" in lib: return "F02", "library name (0.2-deep)"
    if "10-deep" in lib: return "F10", "library name (10-deep)"
    if folder in TIAN12: return "F02", "Tian et al. 2020 methods"
    if re.match(r"^(EB\d|FWB306)", folder): return "", "sediment: no fraction"
    raise SystemExit(f"cannot tell the fraction of {folder}/{lib}")


def main():
    folders = sorted(d for d in os.listdir(EDR) if os.path.isdir(f"{EDR}/{d}") and d not in SKIP)
    moves, sources, newpath = [], [], {}
    for d in folders:
        # A folder whose name already ends in a filter code is a CORAL Sample in its own right (the 2024 filter
        # samples): it is its own source and is left exactly as it is.
        m24 = re.fullmatch(r"(\d{8}-.+)-(F01|F8)", d)
        sample = d
        rdir = f"{d}/reads/illumina"
        files = sorted(os.listdir(f"{EDR}/{rdir}"))
        libs = sorted({re.sub(r"_R[12](\.fastq\.gz|_reads_count\.txt)$", "", f) for f in files})
        by = collections.defaultdict(list)
        for lib in libs:
            fr, why = (m24.group(2), "folder name") if m24 else fraction(d, lib)
            by[(fr, why)].append(lib)
        # which library the existing coverage file was computed from (the mapping used one pair per folder)
        mapped = ""
        log = f"{EDR}/mapped_psl/{d}_vs_index_001.log"
        if os.path.exists(log):
            mm = re.search(r"illumina/(\S+?)_R1\.fastq\.gz", open(log, errors="ignore").read())
            mapped = mm.group(1) if mm else ""
        for (fr, why), ls in sorted(by.items()):
            source = d if m24 else (f"{sample}-{fr}" if fr else sample)
            base = f"{sample}/{source}" if (fr and not m24) else sample
            sources.append((sample, d, source, fr, why, len(ls), ", ".join(ls), mapped if mapped in ls else ""))
            for f in files:
                lib = re.sub(r"_R[12](\.fastq\.gz|_reads_count\.txt)$", "", f)
                if lib in ls:
                    new = f"{base}/reads/illumina/{f}"; newpath[f"{rdir}/{f}"] = new
                    if new != f"{rdir}/{f}": moves.append((f"{rdir}/{f}", new, "reads" if f.endswith(".gz") else "read count"))
            cov = f"{d}/{d}_isolate_genomes.cov"
            if os.path.exists(f"{EDR}/{cov}") and (mapped in ls or (not mapped and len(by) == 1)):
                new = f"{base}/{source}_isolate_genomes.cov"
                if new != cov:
                    note = "coverage (from one library only; to be recomputed from all)" if len(libs) > 1 else "coverage"
                    moves.append((cov, new, note))
        other = [f for f in os.listdir(f"{EDR}/{d}") if f not in ("reads", f"{d}_isolate_genomes.cov")]
        assert not other, (d, other)
    assert len({m[1] for m in moves}) == len(moves), "two files would move to one place"
    assert not [m for m in moves if os.path.exists(f"{EDR}/{m[1]}")], "a destination already exists"
    rows = list(csv.reader(open(f"{EDR}/manifest.tsv"), delimiter="\t")); changed = 0
    for r in rows[1:]:
        if r[3] in newpath and newpath[r[3]] != r[3]:
            r[3] = newpath[r[3]]; changed += 1
        assert r[0] == r[3].split("/")[0], r
    missing = [r[3] for r in rows[1:] if not os.path.exists(f"{EDR}/{[k for k, v in newpath.items() if v == r[3]][0] if r[3] in newpath.values() else r[3]}")]
    os.makedirs(OUT, exist_ok=True)
    def w(name, header, data):
        with open(f"{OUT}/{name}", "w", newline="") as h:
            x = csv.writer(h, delimiter="\t", lineterminator="\n"); x.writerow(header); x.writerows(data)
    w("sources.tsv", ["sample_folder", "current_folder", "source", "fraction", "fraction_evidence", "n_libraries", "libraries", "library_behind_existing_coverage"], sources)
    w("moves.tsv", ["from", "to", "kind"], moves)
    with open(f"{OUT}/manifest_new.tsv", "w", newline="") as h:
        csv.writer(h, delimiter="\t", lineterminator="\n").writerows(rows)
    k = collections.Counter(m[2].split(" (")[0] for m in moves)
    print(f"{len(folders)} folders now; {len({s[0] for s in sources})} sample folders and {len(sources)} sources after")
    print(f"sources by fraction: {dict(collections.Counter(s[3] or 'none' for s in sources))}")
    print(f"files to move: {dict(k)}; files staying put: {sum(1 for o, n in newpath.items() if o == n)} reads/count files")
    print(f"manifest rows rewritten: {changed} of {len(rows) - 1}; manifest files unaccounted for: {len(missing)}")
    print("samples with more than one source:", sorted({s[0] for s in sources if sum(1 for t in sources if t[0] == s[0]) > 1}))
    print("coverage files not attributable to a source:", [d for d in folders if os.path.exists(f'{EDR}/{d}/{d}_isolate_genomes.cov') and not any(m[0] == f'{d}/{d}_isolate_genomes.cov' for m in moves) and any(s[1] == d and s[3] and s[0] != s[2] for s in sources)])


if __name__ == "__main__":
    main()
