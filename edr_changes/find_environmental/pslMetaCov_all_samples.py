#!/usr/bin/env python3
"""
pslMetaCov_edr.py – summarise the *.tab* files produced by pslMeta_edr.py.

For every metagenomic sample the script creates a single ``*.cov`` file that
contains one line for each genome that maps to that sample.  The file is
written to

    $EDR/shotgun_metagenomics/<sample>/[<source>/]<source>_isolate_genomes.cov

(the folder that holds the source's reads; a source is a sample, or one filter
fraction of a sample: see pipeline_common.mapping_units)

The first column of the output is **genomeId** (the original genome
identifier).  The remaining columns are identical to the output of the
original ``pslMetaCov.pl``:

    genomeId   kb   nMapped   avgMapped   fCovered   covMedian   cov80   avgIdentity

Features
--------
* ``-minCov`` (default 0.5) – only genomes whose fraction of covered kb is
  ≥ this value are written.
* Exact input-set signatures detect added, removed, renamed, or modified tabs.
* ``-f``/``--force`` – recompute every ``*.cov`` file.
* Verbose mode (``-v``) prints progress, skips and empty‑file creation.
* If a sample has **no** genome that passes the ``‑minCov`` filter, a file
  containing only the header line is still written.

Usage
-----
    python pslMetaCov_edr.py \\
        --edr /path/to/EDR                 # root of the ENIGMA Data Repository\n\
        -minCov 0.5                        # optional, default 0.5\n\
        -v                                 # optional, verbose\n\
        -f                                 # optional, force regeneration
"""

import argparse
import csv
import glob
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
# Default values
# ----------------------------------------------------------------------
DEFAULT_EDR = "/auto/sahara/namib/home/gtl/enigma-data-repository"
DEFAULT_MIN_COV = 0.5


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
        description=(
            "Summarise pslMeta_edr *.tab files – one .cov file per sample "
            "(all matching genomes are listed)."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--edr",
        default=DEFAULT_EDR,
        help="Root of the ENIGMA Data Repository",
    )
    parser.add_argument(
        "-minCov",
        "--minCov",
        dest="minCov",
        type=float,
        default=DEFAULT_MIN_COV,
        help="Only keep genomes with at least this fraction of non‑zero coverage "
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
        help="Regenerate all .cov files even if they are newer than the .tab files.",
    )
    # The original script accepted these options; they are ignored here but
    # kept for compatibility.
    parser.add_argument("-kb", help=argparse.SUPPRESS)
    parser.add_argument("-minIdentity", help=argparse.SUPPRESS)
    parser.add_argument("-minAlign", help=argparse.SUPPRESS)

    return parser.parse_args()


def validate_min_cov(min_cov: float) -> None:
    """Ensure the supplied minCov is in the interval (0, 1)."""
    if not (0.0 < min_cov < 1.0):
        die("Invalid minimum coverage (must be between 0 and 1)")


def find_all_tab_files(edr_root: Path) -> List[Path]:
    """
    Return a sorted list of every ``*.tab`` file created by pslMeta_edr.py.
    Files live under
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
    return sorted([Path(p) for p in glob.glob(str(pattern))])


def split_tab_filename(tab_path: Path) -> Tuple[str, str]:
    """
    From a filename ``SAMPLE_vs_GENOME.tab`` return ``(sample_id, genome_id)``.
    The genome part may contain periods (e.g. ``FW305-3-2-15-A-LB1.1``).
    """
    name = tab_path.name
    if not name.endswith(".tab"):
        die(f"Unexpected tab file name: {name}")

    stem = name[:-4]                # strip ".tab"
    parts = stem.split("_vs_", 1)
    if len(parts) != 2:
        die(f"Cannot parse sample/genome from tab file name: {name}")
    return parts[0], parts[1]


def perl_style_median(sorted_vals: List[int]) -> float:
    """
    Median implementation used by the original Perl script.
    For an even number of elements it averages the *upper* two middle values.
    """
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n % 2 == 0:
        idx1 = n // 2
        idx2 = idx1 + 1
        v1 = sorted_vals[idx1] if idx1 < n else 0
        v2 = sorted_vals[idx2] if idx2 < n else 0
        return (v1 + v2) / 2.0
    else:
        return sorted_vals[n // 2]


def cov80_trimmed_average(sorted_vals: List[int]) -> float:
    """
    “TAD80” – average of the middle 80 % of the values
    (discard the lowest 10 % and the highest 10 %, rounding as the Perl
    script did).
    """
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    i1 = int(n * 0.1 + 0.5)                     # round to nearest int
    i2 = min(int(n * 0.8 + 0.5), n - 1)         # inclusive upper bound
    trimmed = sorted_vals[i1 : i2 + 1]          # slice is exclusive, so +1
    return sum(trimmed) / len(trimmed) if trimmed else 0.0


def read_tab_file(tab_path: Path) -> Tuple[int, int, float, float, float, float, float]:
    """
    Parse a ``*.tab`` file (output of pslMeta_edr.py) and return the
    aggregated statistics for the single sample‑genome pair it represents:

        n_kb, total_reads, avg_mapped, f_covered,
        cov_median, cov80, avg_identity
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
                die(f"{tab_path}: unexpected column {i+1}: expected {col}")

        for line_no, row in enumerate(reader, start=2):
            if len(row) < 6:
                die(f"{tab_path}:{line_no}: not enough columns")
            n_reads_str = row[3]
            avg_id_str = row[5]

            try:
                n_reads = int(n_reads_str)
            except ValueError:
                die(f"{tab_path}:{line_no}: invalid nReads '{n_reads_str}'")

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

            # Consistency checks – exactly as in the Perl version
            if n_reads == 0 and avg_id is not None:
                die(f"{tab_path}:{line_no}: avgIdentity present but nReads == 0")
            if n_reads > 0 and (avg_id is None or not (avg_id > 0)):
                die(
                    f"{tab_path}:{line_no}: nReads > 0 but avgIdentity "
                    f"is missing or not > 0"
                )
            rows.append((n_reads, avg_id))

    # --------------------------------------------------------------
    # Compute aggregates
    # --------------------------------------------------------------
    n_kb = len(rows)                     # number of kb windows for this genome
    total_reads = sum(n_reads for n_reads, _ in rows)

    if n_kb == 0 or total_reads == 0:
        # No reads → everything stays zero
        f_covered = 0.0
        cov_median = 0.0
        cov80 = 0.0
        avg_identity = 0.0
        avg_mapped = 0.0
    else:
        reads_per_kb = [n_reads for n_reads, _ in rows]
        f_covered = sum(1 for v in reads_per_kb if v > 0) / n_kb
        cov_median = perl_style_median(sorted(reads_per_kb))
        cov80 = cov80_trimmed_average(sorted(reads_per_kb))
        sum_weighted_id = sum(
            n_reads * avg_id
            for n_reads, avg_id in rows
            if n_reads > 0 and avg_id is not None
        )
        avg_identity = sum_weighted_id / total_reads if total_reads > 0 else 0.0
        avg_mapped = total_reads / n_kb

    return (
        n_kb,
        total_reads,
        avg_mapped,
        f_covered,
        cov_median,
        cov80,
        avg_identity,
    )


def write_cov_file(
    out_path: Path,
    rows: List[Tuple[str, int, int, float, float, float, float, float]],
) -> None:
    """
    Write a ``*.cov`` file that contains one line per genome.

    ``rows`` is a list of tuples:

        (genome_id, n_kb, total_reads, avg_mapped,
         f_covered, cov_median, cov80, avg_identity)

    If ``rows`` is empty only the header line is written.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with atomic_open(out_path, "w", newline="") as out_f:
        writer = csv.writer(out_f, delimiter="\t")
        writer.writerow(
            [
                "genomeId",
                "kb",
                "nMapped",
                "avgMapped",
                "fCovered",
                "covMedian",
                "cov80",
                "avgIdentity",
            ]
        )
        # Sort by genomeId for deterministic output
        for (
            genome_id,
            n_kb,
            total_reads,
            avg_mapped,
            f_covered,
            cov_median,
            cov80,
            avg_identity,
        ) in sorted(rows, key=lambda r: r[0]):
            writer.writerow(
                [
                    genome_id,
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
    # Find every *.tab* file produced by pslMeta_edr.py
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
        / "pslMetaCov_all_samples.json"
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

    # ------------------------------------------------------------------
    # Group tab files by sample (ignore isolate)
    # ------------------------------------------------------------------
    sample_to_tabs: Dict[str, List[Path]] = defaultdict(list)

    # A "sample" here is a mapping unit (a source: see pipeline_common.mapping_units).
    # Tab files of ids that are no longer units are ignored.
    units = mapping_units(edr_root)
    stale = set()
    for tab_path in tab_files:
        sample_id, _genome_id = split_tab_filename(tab_path)
        if sample_id not in units:
            stale.add(sample_id)
            continue
        sample_to_tabs[sample_id].append(tab_path)
    if stale:
        sys.stderr.write(f"Ignored tab files of {len(stale)} ids that are not current mapping units: {', '.join(sorted(stale)[:20])}\n")

    total_samples = len(sample_to_tabs)
    written = 0               # .cov files written (including empty)
    skipped = 0               # up‑to‑date files that were not regenerated
    empty_written = 0         # header‑only files
    filtered_genomes = 0      # genomes discarded by the minCov filter

    sys.stderr.write(f"Found {total_samples} distinct samples.\n")

    # ------------------------------------------------------------------
    # Process each sample
    # ------------------------------------------------------------------
    for sample_id, tab_paths in sample_to_tabs.items():
        # Destination file: $EDR/shotgun_metagenomics/<sampleId>/<sampleId>_isolate_genomes.cov
        cov_path = (
            edr_root
            / "shotgun_metagenomics"
            / units[sample_id]["dir"]
            / f"{sample_id}_isolate_genomes.cov"
        )

        # --------------------------------------------------------------
        # Skip regeneration if the output is newer than all input tabs
        # --------------------------------------------------------------
        input_signature = file_set_signature(
            tab_paths,
            edr_root,
            {
                "kind": "sample-summary",
                "version": STATE_VERSION,
                "min_cov": min_cov,
            },
        )
        if not force and cov_path.is_file():
            if old_entries.get(sample_id) == input_signature:
                new_entries[sample_id] = input_signature
                skipped += 1
                if verbose:
                    sys.stderr.write(
                        f"Skipping {sample_id}: existing .cov is up‑to‑date.\n"
                    )
                continue

        # --------------------------------------------------------------
        # Compute statistics for each genome that maps to this sample
        # --------------------------------------------------------------
        rows: List[
            Tuple[str, int, int, float, float, float, float, float]
        ] = []   # (genomeId, kb, nMapped, avgMapped, fCovered, covMedian, cov80, avgIdentity)

        for tab_path in tab_paths:
            # genome_id is encoded in the filename
            _sample, genome_id = split_tab_filename(tab_path)

            (
                n_kb,
                total_reads,
                avg_mapped,
                f_covered,
                cov_median,
                cov80,
                avg_identity,
            ) = read_tab_file(tab_path)

            if f_covered >= min_cov:
                rows.append(
                    (
                        genome_id,
                        n_kb,
                        total_reads,
                        avg_mapped,
                        f_covered,
                        cov_median,
                        cov80,
                        avg_identity,
                    )
                )
            else:
                filtered_genomes += 1
                if verbose:
                    sys.stderr.write(
                        f"  Genome {genome_id} of sample {sample_id} filtered out "
                        f"(fCovered={f_covered:.4f} < {min_cov})\n"
                    )

        # --------------------------------------------------------------
        # Write the .cov file (header‑only if no rows survived)
        # --------------------------------------------------------------
        write_cov_file(cov_path, rows)
        new_entries[sample_id] = input_signature
        written += 1
        if not rows:
            empty_written += 1
            if verbose:
                sys.stderr.write(
                    f"  Wrote empty .cov (header only) for sample {sample_id}\n"
                )
        else:
            if verbose:
                sys.stderr.write(
                    f"  Wrote {cov_path} ({len(rows)} genomes)\n"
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

    # ----------------------------------------------------------------------
    # Summary
    # ----------------------------------------------------------------------
    sys.stderr.write(
        f"\n=== Summary ===\n"
        f"Samples examined: {total_samples}\n"
        f".cov files written: {written}\n"
        f"  (including {empty_written} empty files with header only)\n"
        f".cov files skipped (up‑to‑date): {skipped}\n"
        f"Genomes filtered out by minCov ({min_cov}): {filtered_genomes}\n"
    )


if __name__ == "__main__":
    main()
