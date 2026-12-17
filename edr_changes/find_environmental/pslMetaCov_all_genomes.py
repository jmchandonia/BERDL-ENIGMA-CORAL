#!/usr/bin/env python3
"""
pslMetaCov_edr.py – Summarise the *.tab* files produced by pslMeta_edr.py.

For every genome that has one or more `SAMPLE_vs_GENOME.tab` files the script
creates a single **environmental‑samples** summary file:

    $EDR/genome_processing/<ISOLATE>/assembliesAndAnnotations/<GENOME>/
        <ISOLATE>_environmental_samples.cov

The file now contains **one line per sample** (instead of a single line that
lists all samples).  The columns are

    sampleId   kb   nMapped   avgMapped   fCovered   covMedian   cov80   avgIdentity

The same statistics as the original `pslMetaCov.pl` are computed, including the
exact Perl‑style median implementation.

Exact input-set signatures make incremental runs sensitive to added, removed,
renamed, or modified tab files. The `--force` (`-f`) flag rebuilds all outputs.

If a genome has **no samples that meet the `‑minCov` threshold**, a `.cov`
file is still written – it contains only the header line.

Typical usage
-------------
    python pslMetaCov_edr.py \
        --edr /auto/sahara/namib/home/gtl/enigma-data-repository \
        -minCov 0.5          # optional, default 0.5
        -v                   # optional, verbose progress output
        -f                    # optional, force recomputation
"""

import argparse
import csv
import glob                     # needed for file discovery
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

from pipeline_common import (
    mapping_units,
    atomic_open,
    file_set_signature,
    load_json_state,
    pipeline_lock,
    write_json_state,
)


STATE_VERSION = 2

# ----------------------------------------------------------------------
# Helper utilities
# ----------------------------------------------------------------------


def die(msg: str) -> None:
    """Print an error message to STDERR and exit."""
    sys.stderr.write(msg + "\n")
    sys.exit(1)


def parse_args() -> argparse.Namespace:
    """Parse command‑line arguments."""
    parser = argparse.ArgumentParser(
        description="Summarise all pslMeta_edr tab files per genome (one line per sample).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--edr",
        default="/auto/sahara/namib/home/gtl/enigma-data-repository",
        help="Root of the ENIGMA Data Repository",
    )
    parser.add_argument(
        "-minCov",
        type=float,
        default=0.5,
        help="Only report samples with at least this fraction of non‑zero coverage "
             "(must be between 0 and 1).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print progress information to STDERR",
    )
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Regenerate all .cov files even if they are newer than the tab files.",
    )
    return parser.parse_args()


def validate_min_cov(min_cov: float) -> None:
    """Make sure the supplied minCov is in (0,1)."""
    if not (0.0 < min_cov < 1.0):
        die("Invalid minimum coverage (must be between 0 and 1)")


def find_all_tab_files(edr_root: Path) -> List[Path]:
    """
    Return a list of every *.tab* file created by pslMeta_edr.py.
    The files live under:
        $EDR/genome_processing/*/assembliesAndAnnotations/*/find_environmental/
    """
    pattern = (
        edr_root
        / "genome_processing"
        / "*"
        / "assembliesAndAnnotations"
        / "*"
        / "find_environmental"
        / "*_vs_*.tab"
    )
    # `glob.glob` works with a string pattern; we convert the Path to str.
    return sorted([Path(p) for p in glob.glob(str(pattern))])


def split_tab_filename(tab_path: Path) -> Tuple[str, str]:
    """
    From a filename like   SAMPLE_vs_GENOME.tab
    return (sample_id, genome_id).

    The genome part may contain periods (e.g. FW305-3-2-15-A-LB1.1).
    """
    name = tab_path.name
    if not name.endswith(".tab"):
        die(f"Unexpected tab file name: {name}")

    stem = name[:-4]                     # strip ".tab"
    parts = stem.split("_vs_", 1)
    if len(parts) != 2:
        die(f"Cannot parse sample/genome from tab file name: {name}")
    sample_id, genome_id = parts
    return sample_id, genome_id


def isolate_from_genome(genome_id: str) -> str:
    """
    Strip the version suffix (the part after the last dot) from a genome ID.
    Example:  FW305-3-2-15-A-LB1.1  ->  FW305-3-2-15-A-LB1
    """
    return genome_id.rsplit(".", 1)[0]


def cov80_trimmed_average(sorted_vals: List[int]) -> float:
    """
    Compute the “TAD80” average: average of the middle 80 % of the values,
    i.e. after discarding the lowest 10 % and the highest 10 % (rounded
    as the original Perl script does).
    """
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    i1 = int(n * 0.1 + 0.5)                     # round to nearest int
    i2 = min(int(n * 0.8 + 0.5), n - 1)         # inclusive upper bound
    trimmed = sorted_vals[i1 : i2 + 1]          # slice is exclusive, so +1
    return sum(trimmed) / len(trimmed) if trimmed else 0.0


def perl_style_median(sorted_vals: List[int]) -> float:
    """
    Re‑implement the median calculation used by the original Perl script,
    which (unintentionally) averages the two *upper* middle values for an
    even number of elements and treats an out‑of‑range index as 0.
    """
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n % 2 == 0:  # even – use the two upper middle values
        idx1 = n // 2
        idx2 = idx1 + 1
        v1 = sorted_vals[idx1] if idx1 < n else 0
        v2 = sorted_vals[idx2] if idx2 < n else 0
        return (v1 + v2) / 2.0
    else:           # odd – the exact middle value
        return sorted_vals[n // 2]


def read_tab_file(tab_path: Path) -> Tuple[List[Tuple[str, int, float]], int]:
    """
    Parse a single *.tab* file (output of pslMeta_edr.py).

    Returns:
        - a list of tuples (kb_key, n_reads, avg_identity)
          where kb_key is a string “scaffoldId:kb” (unique per kb bin)
        - the number of kb rows read (used for sanity checks)
    """
    rows = []
    with tab_path.open("r", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        try:
            header = next(reader)
        except StopIteration:
            die(f"{tab_path} is empty")

        expected = ["orgId", "scaffoldId", "kb", "nReads", "frac", "avgIdentity"]
        if len(header) < len(expected):
            die(f"{tab_path}: not enough columns in header")
        for i, col in enumerate(expected):
            if header[i] != col:
                die(
                    f"{tab_path}: unexpected column {i+1}: expected {col} "
                    f"but got {header[i]}"
                )

        for line_no, row in enumerate(reader, start=2):
            if len(row) < 6:
                die(f"{tab_path}:{line_no}: not enough columns")
            org_id, scaffold_id, kb_str, n_reads_str, _frac, avg_id_str = row[:6]

            # nReads is always an integer (may be 0)
            try:
                n_reads = int(n_reads_str)
            except ValueError:
                die(f"{tab_path}:{line_no}: invalid nReads '{n_reads_str}'")

            # avgIdentity may be empty when nReads == 0
            if avg_id_str == "":
                avg_id = None
            else:
                try:
                    avg_id = float(avg_id_str)
                except ValueError:
                    die(
                        f"{tab_path}:{line_no}: invalid avgIdentity "
                        f"'{avg_id_str}'"
                    )

            # Consistency checks (exactly the same as the original script)
            if n_reads == 0 and avg_id is not None:
                die(
                    f"{tab_path}:{line_no}: avgIdentity present "
                    f"but nReads == 0"
                )
            if n_reads > 0 and (avg_id is None or not (avg_id > 0)):
                die(
                    f"{tab_path}:{line_no}: nReads > 0 but avgIdentity "
                    f"is missing or not > 0"
                )

            kb_key = f"{scaffold_id}:{kb_str}"
            rows.append((kb_key, n_reads, avg_id))
    return rows, len(rows)


def process_single_tab(tab_path: Path, sample_id: str) -> Tuple[
    str, int, int, float, float, float, float, float
]:
    """
    Compute the statistics for a **single** sample (one tab file).

    Returns a tuple:
        (sample_id, n_kb, total_reads, avg_mapped,
         f_covered, cov_median, cov80, avg_identity)
    """
    rows, n_kb = read_tab_file(tab_path)

    total_reads = sum(n_reads for _, n_reads, _ in rows)

    if n_kb == 0 or total_reads == 0:
        # No reads at all – everything stays zero
        f_covered = 0.0
        cov_median = 0.0
        cov80 = 0.0
        avg_identity = 0.0
        avg_mapped = 0.0
    else:
        reads_per_kb = [n_reads for _, n_reads, _ in rows]
        f_covered = sum(1 for v in reads_per_kb if v > 0) / n_kb
        reads_sorted = sorted(reads_per_kb)
        cov_median = perl_style_median(reads_sorted)
        cov80 = cov80_trimmed_average(reads_sorted)

        # Weighted average identity across all reads
        sum_weighted_id = sum(
            n_reads * avg_id
            for _, n_reads, avg_id in rows
            if n_reads > 0 and avg_id is not None
        )
        avg_identity = sum_weighted_id / total_reads if total_reads > 0 else 0.0
        avg_mapped = total_reads / n_kb

    return (
        sample_id,
        n_kb,
        total_reads,
        avg_mapped,
        f_covered,
        cov_median,
        cov80,
        avg_identity,
    )


def write_cov_file_multi(
    out_path: Path,
    rows: List[Tuple[str, int, int, float, float, float, float, float]],
) -> None:
    """
    Write a *.cov* file that contains one line per sample.

    `rows` is a list of tuples as returned by `process_single_tab`.
    If `rows` is empty, only the header line is written.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with atomic_open(out_path, "w", newline="") as out_f:
        writer = csv.writer(out_f, delimiter="\t")
        writer.writerow(
            [
                "sampleId",
                "kb",
                "nMapped",
                "avgMapped",
                "fCovered",
                "covMedian",
                "cov80",
                "avgIdentity",
            ]
        )
        for (
            sample_id,
            n_kb,
            total_reads,
            avg_mapped,
            f_covered,
            cov_median,
            cov80,
            avg_identity,
        ) in rows:
            writer.writerow(
                [
                    sample_id,
                    n_kb,
                    total_reads,
                    f"{avg_mapped:.6f}",
                    f"{f_covered:.6f}",
                    f"{cov_median:.6f}",
                    f"{cov80:.6f}",
                    f"{avg_identity:.6f}",
                ]
            )


# ----------------------------------------------------------------------
# Main driver
# ----------------------------------------------------------------------
def main() -> None:
    args = parse_args()
    edr_root = Path(args.edr).resolve()
    min_cov = args.minCov
    verbose = args.verbose
    force = args.force

    validate_min_cov(min_cov)

    if not edr_root.is_dir():
        die(f"EDR root does not exist or is not a directory: {edr_root}")

    try:
        with pipeline_lock(edr_root):
            run_summary(edr_root, min_cov, verbose, force)
    except RuntimeError as exc:
        die(f"ERROR: {exc}")


def run_summary(edr_root: Path, min_cov: float, verbose: bool, force: bool) -> None:

    # ------------------------------------------------------------------
    # Discover every *.tab* file produced by pslMeta_edr.py
    # ------------------------------------------------------------------
    tab_files = find_all_tab_files(edr_root)
    if not tab_files:
        die("No *.tab* files found under the EDR repository.")
    discovery_signature = file_set_signature(
        tab_files, edr_root, {"kind": "all-tabs", "version": STATE_VERSION}
    )

    state_path = (
        edr_root
        / "genome_processing"
        / "local_apps"
        / "find_environmental"
        / ".state"
        / "pslMetaCov_all_genomes.json"
    )
    old_state = load_json_state(state_path)
    old_entries = (
        old_state.get("entries", {})
        if old_state.get("version") == STATE_VERSION
        else {}
    )
    if not isinstance(old_entries, dict):
        old_entries = {}
    new_entries: Dict[str, str] = {}

    # Group tab files by genome
    units = mapping_units(edr_root)
    genome_to_tabs: Dict[str, List[Path]] = defaultdict(list)
    for tab_path in tab_files:
        sample_id, genome_id = split_tab_filename(tab_path)
        if sample_id not in units:      # ids that are no longer mapping units are ignored
            continue
        genome_to_tabs[genome_id].append(tab_path)

    total_genomes = len(genome_to_tabs)
    written = 0               # number of .cov files written (including empty)
    skipped = 0               # skipped because up‑to‑date
    empty_written = 0         # .cov files that contain only the header
    filtered_samples = 0      # samples dropped by minCov

    sys.stderr.write(f"Found {total_genomes} genomes with tab files.\n")

    for genome_id, tab_paths in genome_to_tabs.items():
        isolate = isolate_from_genome(genome_id)

        # Destination .cov file
        cov_path = (
            edr_root
            / "genome_processing"
            / isolate
            / "assembliesAndAnnotations"
            / genome_id
            / f"{isolate}_environmental_samples.cov"
        )

        # ------------------------------------------------------------------
        # Decide whether we need to recompute this genome
        # ------------------------------------------------------------------
        input_signature = file_set_signature(
            tab_paths,
            edr_root,
            {
                "kind": "genome-summary",
                "version": STATE_VERSION,
                "min_cov": min_cov,
            },
        )
        if not force and cov_path.is_file():
            if old_entries.get(genome_id) == input_signature:
                # Up‑to‑date – skip entirely
                new_entries[genome_id] = input_signature
                skipped += 1
                if verbose:
                    sys.stderr.write(
                        f"Skipping {genome_id}: existing .cov is up‑to‑date.\n"
                    )
                continue

        # ------------------------------------------------------------------
        # Process each sample (tab file) belonging to this genome
        # ------------------------------------------------------------------
        sample_rows: List[Tuple[str, int, int, float, float, float, float, float]] = []
        for tab_path in tab_paths:
            sample_id, _ = split_tab_filename(tab_path)  # sample_id already known
            stats = process_single_tab(tab_path, sample_id)
            # stats[4] is f_covered
            if stats[4] >= min_cov:
                sample_rows.append(stats)
            else:
                filtered_samples += 1
                if verbose:
                    sys.stderr.write(
                        f"  Sample {sample_id} of genome {genome_id} filtered out "
                        f"(fCovered={stats[4]:.4f} < {min_cov})\n"
                    )

        # ------------------------------------------------------------------
        # Write the .cov file (always write, even if sample_rows is empty)
        # ------------------------------------------------------------------
        write_cov_file_multi(cov_path, sample_rows)
        new_entries[genome_id] = input_signature
        written += 1
        if not sample_rows:
            empty_written += 1
            if verbose:
                sys.stderr.write(
                    f"  Wrote empty .cov (header only) for genome {genome_id}\n"
                )
        else:
            if verbose:
                sys.stderr.write(
                    f"  Wrote {cov_path} ({len(sample_rows)} samples)\n"
                )

    final_tab_files = find_all_tab_files(edr_root)
    final_discovery_signature = file_set_signature(
        final_tab_files, edr_root, {"kind": "all-tabs", "version": STATE_VERSION}
    )
    if final_discovery_signature != discovery_signature:
        die("Tab inputs changed while summaries were being generated; rerun the stage.")

    write_json_state(
        state_path,
        {"version": STATE_VERSION, "entries": new_entries},
    )

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    sys.stderr.write(
        f"\n=== Summary ===\n"
        f"Genomes examined: {total_genomes}\n"
        f".cov files written: {written}\n"
        f"  (including {empty_written} empty files with header only)\n"
        f".cov files skipped (up‑to‑date): {skipped}\n"
        f"Samples filtered out by minCov ({min_cov}): {filtered_samples}\n"
    )


if __name__ == "__main__":
    main()
