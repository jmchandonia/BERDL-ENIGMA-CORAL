#!/usr/bin/env python3
"""
pslMeta_edr.py – Python port of pslMeta.pl with automatic traversal of the
ENIGMA Data Repository (EDR).

The script reproduces the exact output format of the original Perl program,
but it no longer requires the user to list individual FASTA and PSL files.
Instead it:

  * walks $EDR/genome_processing/local_apps/find_environmental/indices/
    to discover every index_*/genomes.txt,
  * for each genome finds its contig FASTA (preferring
    <isolate>_coverage_filtered_contigs.fasta, falling back to
    <isolate>_contigs.fasta),
  * scans every PSL file in $EDR/shotgun_metagenomics/mapped_psl/
    that matches the index (e.g. SAMPLE_vs_index_029.psl),
  * checks the companion .log file – the last non‑empty line must contain
    "…% overall alignment rate",
  * converts PSL target names from "GENOME|CONTIG" to "GENOME:CONTIG" (the
    format expected by the original algorithm),
  * writes a tab‑delimited file SAMPLE_vs_GENOME.tab in the genome's
    find_environmental/ directory, skipping any file that already exists.

Command‑line options
--------------------
  --edr            Path to the ENIGMA Data Repository.
                   Default: /auto/sahara/namib/home/gtl/enigma-data-repository
  --minIdentity    Minimum fractional identity (default 0.95)
  --minAlign       Minimum alignment length (matches+misMatches) (default 80)
  -v / --verbose   Print extra progress information.

The script uses only the Python standard library and works with Python 3.6+.
"""

import argparse
import os
import sys
import glob
import re
import math
from collections import defaultdict
from typing import Optional, Dict, List, Set, Tuple

from pipeline_common import atomic_open, pipeline_lock, mapping_units

# ----------------------------------------------------------------------
# Default parameters
# ----------------------------------------------------------------------
DEFAULT_EDR = "/auto/sahara/namib/home/gtl/enigma-data-repository"
DEFAULT_MIN_IDENTITY = 0.95
DEFAULT_MIN_ALIGN = 80

# ----------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------


def parse_args():
    """Parse command‑line arguments."""
    parser = argparse.ArgumentParser(
        description="Summarise PSL mappings per kilobase chunk of each scaffold "
                    "(EDR‑wide version of pslMeta.pl).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--edr",
        default=DEFAULT_EDR,
        help="Root of the ENIGMA Data Repository",
    )
    parser.add_argument(
        "--minIdentity",
        type=float,
        default=DEFAULT_MIN_IDENTITY,
        help="Minimum fractional identity to keep an alignment",
    )
    parser.add_argument(
        "--minAlign",
        type=int,
        default=DEFAULT_MIN_ALIGN,
        help="Minimum alignment length (matches+misMatches) to keep an alignment",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print extra progress information",
    )
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Regenerate every per-sample/per-genome tab file.",
    )
    # The original script required -fna and -psl; we keep them optional for
    # backward compatibility but ignore them – the EDR walk supplies everything.
    parser.add_argument("-fna", help=argparse.SUPPRESS)
    parser.add_argument("-psl", nargs="*", help=argparse.SUPPRESS)

    return parser.parse_args()


def get_isolate(genome_id):
    # type: (str) -> str
    """
    Derive the isolate name from a genome identifier.
    Example:  FW305-3-2-15-A-LB1.1  ->  FW305-3-2-15-A-LB1
    """
    return genome_id.rsplit(".", 1)[0]


def find_contig_fasta(edr_root, isolate, genome):
    # type: (str, str, str) -> Optional[str]
    """
    Return the path to the contig FASTA for a given genome.
    Preference order:
        <isolate>_coverage_filtered_contigs.fasta
        <isolate>_contigs.fasta
    If neither exists, return None.
    """
    base_dir = os.path.join(
        edr_root, "genome_processing", isolate, "assembliesAndAnnotations", genome
    )
    cand1 = os.path.join(base_dir, "{0}_coverage_filtered_contigs.fasta".format(isolate))
    cand2 = os.path.join(base_dir, "{0}_contigs.fasta".format(isolate))
    if os.path.isfile(cand1):
        return cand1
    if os.path.isfile(cand2):
        return cand2
    return None


def load_contig_lengths(fasta_path):
    # type: (str) -> Dict[str, int]
    """
    Very small FASTA parser that returns a dict {contig_id: length}.
    Only the length of each sequence is needed for the downstream calculations.
    """
    lengths = {}
    cur_id = None
    cur_len = 0
    try:
        with open(fasta_path, "r") as fh:
            for line in fh:
                line = line.rstrip("\n")
                if not line:
                    continue
                if line.startswith(">"):
                    if cur_id is not None:
                        lengths[cur_id] = cur_len
                    # Take the first whitespace‑separated token after '>'
                    cur_id = line[1:].split()[0]
                    cur_len = 0
                else:
                    cur_len += len(line.strip())
            # Add the final record
            if cur_id is not None:
                lengths[cur_id] = cur_len
    except OSError as e:
        sys.stderr.write("Error reading FASTA {0}: {1}\n".format(fasta_path, e))
        return {}
    return lengths


def find_index_dirs(edr_root):
    # type: (str) -> List[str]
    """Return a sorted list of all index_* directories under the EDR."""
    pattern = os.path.join(
        edr_root,
        "genome_processing",
        "local_apps",
        "find_environmental",
        "indices",
        "index_*",
    )
    return sorted(glob.glob(pattern))


def read_genomes_file(genomes_txt):
    # type: (str) -> List[str]
    """Read a genomes.txt file – one genome identifier per non‑empty line."""
    genomes = []
    try:
        with open(genomes_txt, "r") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    genomes.append(line)
    except OSError as e:
        sys.stderr.write("Cannot read {0}: {1}\n".format(genomes_txt, e))
    return genomes


def psl_is_complete(log_path):
    # type: (str) -> bool
    """
    Return True if the .log file ends with a line that looks like
    "0.96% overall alignment rate".  The check is case‑insensitive and
    ignores surrounding whitespace.
    """
    try:
        with open(log_path, "r") as fh:
            lines = [ln.rstrip() for ln in fh if ln.strip()]
            if not lines:
                return False
            last_line = lines[-1]
            return bool(re.search(r"\d+(\.\d+)?% overall alignment rate", last_line, re.I))
    except OSError as e:
        sys.stderr.write("Cannot read log file {0}: {1}\n".format(log_path, e))
        return False


def process_psl_file(
    psl_path,
    valid_genomes,
    genome_contig_lengths,
    min_identity,
    min_align,
    verbose=False,
):
    # type: (str, Set[str], Dict, float, int, bool) -> Tuple[Set[str], Dict]
    """
    Scan a PSL file and collect:
      * reads_set – all read identifiers that passed the filters (unique)
      * bykb – nested dict: genome → contig → kb → [n_reads, total_identity]

    The PSL target name is expected to be "GENOME|CONTIG".  It is converted
    to the "GENOME:CONTIG" format used by the original algorithm.
    """
    reads_set = set()
    # genome -> contig -> kb -> [count, sum_identity]
    bykb = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0.0])))

    with open(psl_path, "r") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.rstrip("\n")
            if not line:
                continue
            fields = line.split("\t")
            if len(fields) < 17:
                sys.stderr.write(
                    "Invalid PSL line (too few columns) in {0}:{1}\n".format(psl_path, line_no)
                )
                continue

            try:
                matches = int(fields[0])
                misMatches = int(fields[1])
                strand = fields[8]          # not used, kept for completeness
                read = fields[9]
                readSize = int(fields[10])
                readStart = int(fields[11])
                readEnd = int(fields[12])
                tName = fields[13]          # format: GENOME|CONTIG
                tSize = int(fields[14])
                tStart = int(fields[15])
                tEnd = int(fields[16])
            except ValueError:
                sys.stderr.write(
                    "Non‑numeric field in PSL line {0}:{1}\n".format(psl_path, line_no)
                )
                continue

            # Length filter
            if matches + misMatches < min_align:
                continue
            identity = matches / (matches + misMatches)
            if identity < min_identity:
                continue

            # Parse target name
            if "|" not in tName:
                # Unexpected format – skip
                continue
            genome_name, contig_name = tName.split("|", 1)
            if genome_name not in valid_genomes:
                continue

            # Verify contig exists for this genome
            if (
                genome_name not in genome_contig_lengths
                or contig_name not in genome_contig_lengths[genome_name]
            ):
                sys.stderr.write(
                    "Contig {0} of genome {1} not found in FASTA (PSL {2}:{3})\n".format(
                        contig_name, genome_name, psl_path, line_no
                    )
                )
                continue

            # Record the read (unique per file)
            reads_set.add("{0}.file{1}".format(read, psl_path))

            # Determine kilobase bin based on midpoint
            mid = (tStart + tEnd) / 2.0
            kb = int(math.floor(mid / 1000))

            # Skip if the kb would exceed the full‑length of the contig
            contig_len = genome_contig_lengths[genome_name][contig_name]
            if kb * 1000 > contig_len:
                continue

            # Accumulate statistics
            stats = bykb[genome_name][contig_name][kb]
            stats[0] += 1
            stats[1] += identity

    if verbose:
        sys.stderr.write(
            "Processed {0}: {1} reads passed filters.\n".format(psl_path, len(reads_set))
        )
    return reads_set, bykb


def write_tab_file(
    sample,
    genome,
    contig_lengths,
    bykb_genome,
    reads_set,
    out_dir,
    source_paths,
    force=False,
):
    # type: (str, str, Dict[str, int], Dict, Set[str], str) -> bool
    """
    Write the final tab‑delimited file for a single genome / sample pair.
    Returns True if the file was written, False if it already existed.
    """
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "{0}_vs_{1}.tab".format(sample, genome))
    if os.path.isfile(out_path) and not force:
        out_mtime = os.path.getmtime(out_path)
        if all(os.path.getmtime(path) <= out_mtime for path in source_paths):
            return False

    n_tot = max(len(reads_set), 1)  # avoid division by zero (original script used 1)

    with atomic_open(out_path, "w", newline="") as out_f:
        out_f.write("\t".join(["orgId", "scaffoldId", "kb", "nReads", "frac", "avgIdentity"]) + "\n")
        # Iterate over contigs in sorted order for reproducibility
        for contig in sorted(contig_lengths.keys()):
            contig_len = contig_lengths[contig]
            # Full‑kilobase windows only (ignore trailing partial kb)
            for kb in range(contig_len // 1000):
                n_reads = 0
                avg_identity = ""
                if kb in bykb_genome.get(contig, {}):
                    n_reads, tot_identity = bykb_genome[contig][kb]
                    avg_identity = tot_identity / n_reads
                frac = n_reads / n_tot
                fields = [
                    genome,
                    contig,
                    str(kb),
                    str(n_reads),
                    str(frac),
                    "" if avg_identity == "" else str(avg_identity),
                ]
                out_f.write("\t".join(fields) + "\n")
    return True


# ----------------------------------------------------------------------
# Main driver
# ----------------------------------------------------------------------
def main():
    args = parse_args()
    edr_root = os.path.abspath(args.edr)
    min_identity = args.minIdentity
    min_align = args.minAlign
    verbose = args.verbose
    force = args.force

    if not (0.0 < min_identity <= 1.0):
        sys.stderr.write("minIdentity must be greater than 0 and at most 1\n")
        sys.exit(1)
    if min_align <= 0:
        sys.stderr.write("minAlign must be greater than 0\n")
        sys.exit(1)

    if not os.path.isdir(edr_root):
        sys.stderr.write("EDR root does not exist: {0}\n".format(edr_root))
        sys.exit(1)

    index_dirs = find_index_dirs(edr_root)
    if not index_dirs:
        sys.stderr.write("No index_* directories found under {0}\n".format(edr_root))
        sys.exit(1)

    try:
        with pipeline_lock(edr_root):
            run_all_genomes(edr_root, min_identity, min_align, verbose, force, index_dirs)
    except RuntimeError as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        sys.exit(1)


def run_all_genomes(edr_root, min_identity, min_align, verbose, force, index_dirs):

    total_written = 0
    total_skipped = 0
    total_psl = 0
    total_genomes = 0

    units = mapping_units(edr_root)
    stale_psl = set()
    for index_dir in index_dirs:
        index_name = os.path.basename(index_dir)          # e.g. index_029
        genomes_txt = os.path.join(index_dir, "genomes.txt")
        if not os.path.isfile(genomes_txt):
            sys.stderr.write("Missing genomes.txt in {0}, skipping.\n".format(index_dir))
            continue

        genomes = read_genomes_file(genomes_txt)
        if not genomes:
            continue

        # ------------------------------------------------------------------
        # Load contig lengths for every genome in this index
        # ------------------------------------------------------------------
        genome_contig_lengths = {}
        genome_fasta_paths = {}
        for genome in genomes:
            isolate = get_isolate(genome)
            fasta_path = find_contig_fasta(edr_root, isolate, genome)
            if fasta_path is None:
                sys.stderr.write(
                    "WARNING: No contig FASTA found for genome {0} (isolate {1}); skipping.\n".format(
                        genome, isolate
                    )
                )
                continue
            lengths = load_contig_lengths(fasta_path)
            if not lengths:
                sys.stderr.write(
                    "WARNING: No contigs parsed from {0}; skipping genome {1}.\n".format(
                        fasta_path, genome
                    )
                )
                continue
            genome_contig_lengths[genome] = lengths
            genome_fasta_paths[genome] = fasta_path

        if not genome_contig_lengths:
            sys.stderr.write("No usable genomes for index {0}, skipping.\n".format(index_name))
            continue

        # ------------------------------------------------------------------
        # Find PSL files that belong to this index
        # ------------------------------------------------------------------
        psl_pattern = os.path.join(
            edr_root, "shotgun_metagenomics", "mapped_psl", "*_{0}.psl".format(index_name)
        )
        psl_files = sorted(glob.glob(psl_pattern))
        if not psl_files:
            sys.stderr.write("No PSL files found for index {0}\n".format(index_name))
            continue

        for psl_path in psl_files:
            sample = os.path.basename(psl_path).split("_vs_")[0]
            # "sample" here is a mapping unit (a source: see pipeline_common.mapping_units).
            # PSL files left from ids that are no longer units (before the area was
            # reorganised by source) are ignored, not deleted.
            if sample not in units:
                stale_psl.add(sample)
                continue
            total_psl += 1

            # Verify companion .log file
            log_path = os.path.splitext(psl_path)[0] + ".log"
            if not os.path.isfile(log_path):
                sys.stderr.write("Missing log file for {0}, skipping.\n".format(psl_path))
                continue
            if not psl_is_complete(log_path):
                sys.stderr.write(
                    "PSL file {0} appears incomplete (log missing alignment rate), skipping.\n".format(psl_path)
                )
                continue

            # ------------------------------------------------------------------
            # Process the PSL file
            # ------------------------------------------------------------------
            reads_set, bykb = process_psl_file(
                psl_path,
                set(genome_contig_lengths.keys()),
                genome_contig_lengths,
                min_identity,
                min_align,
                verbose=verbose,
            )

            # ------------------------------------------------------------------
            # Write a tab file for each genome (skip if already present)
            # ------------------------------------------------------------------
            for genome, contig_lengths in genome_contig_lengths.items():
                isolate = get_isolate(genome)
                out_dir = os.path.join(
                    edr_root,
                    "genome_processing",
                    isolate,
                    "assembliesAndAnnotations",
                    genome,
                    "find_environmental",
                )
                written = write_tab_file(
                    sample,
                    genome,
                    contig_lengths,
                    bykb.get(genome, {}),
                    reads_set,
                    out_dir,
                    [psl_path, log_path, genome_fasta_paths[genome], genomes_txt],
                    force=force,
                )
                if written:
                    total_written += 1
                    if verbose:
                        sys.stderr.write(
                            "Wrote {0}_vs_{1}.tab (sample {2}, genome {3})\n".format(
                                sample, genome, sample, genome
                            )
                        )
                else:
                    total_skipped += 1

        total_genomes += len(genome_contig_lengths)

    # ----------------------------------------------------------------------
    # Summary
    # ----------------------------------------------------------------------
    if stale_psl:
        sys.stderr.write("Ignored PSL files of {0} ids that are not current mapping units: {1}\n".format(len(stale_psl), ", ".join(sorted(stale_psl)[:20])))
    sys.stderr.write(
        "\n=== Summary ===\n"
        "Indices processed: {0}\n"
        "Genomes considered: {1}\n"
        "PSL files examined: {2}\n"
        "Tab files written: {3}\n"
        "Tab files skipped (already existed): {4}\n".format(
            len(index_dirs), total_genomes, total_psl, total_written, total_skipped
        )
    )


if __name__ == "__main__":
    main()
