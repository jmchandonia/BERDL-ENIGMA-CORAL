#!/usr/bin/env python3
"""
map_shotgun_reads_to_indices.py

Map shotgun metagenomic reads (listed in a manifest) to every Bowtie2 index
that was created by `update_bowtie2_indices.py`.  The SAM output of Bowtie2
is streamed through `sam2psl.py` and only the final PSL files are kept.

The script is **idempotent**:
 * If a PSL file for a given (sample × index) already exists AND all input
   files are older than the PSL file, it is skipped.
 * If input files (reads or indices) have been updated, the PSL is regenerated.
 * Adding new reads or new indices triggers only the new work.

If the optional ``--sge`` flag is supplied a tiny sh script is written for
each job and submitted synchronously to SGE. Otherwise jobs run serially on
the host where the script is invoked. Outputs are atomically published only
after both Bowtie2 and sam2psl succeed.
"""

import argparse
import csv
import os                     # for os.pipe() and os.access()
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional, Tuple

from pipeline_common import pipeline_lock

# ----------------------------------------------------------------------
# Default configuration (used when the user does not supply --edr)
# ----------------------------------------------------------------------
DEFAULT_EDR = pathlib.Path(
    "/auto/sahara/namib/home/gtl/enigma-data-repository"
)

# The following globals will be (re)initialised in ``main()`` after the
# command‑line arguments are parsed.
EDR: pathlib.Path
GENOME_DIR: pathlib.Path
SHOTGUN_DIR: pathlib.Path
MANIFEST: pathlib.Path
INDEX_ROOT: pathlib.Path
BOWTIE2: pathlib.Path
SAM2PSL: pathlib.Path

# ----------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------
def _check_executables() -> None:
    """Make sure Bowtie2 exists; sam2psl will be run via the interpreter."""
    if not BOWTIE2.is_file() or not os.access(BOWTIE2, os.X_OK):
        sys.exit(f"[FATAL] Bowtie2 not found or not executable at {BOWTIE2}")
    if not SAM2PSL.is_file():
        sys.exit(f"[FATAL] sam2psl.py not found at {SAM2PSL}")


def psl_log_is_complete(log_file: pathlib.Path) -> bool:
    """Return whether Bowtie2 completed and recorded its alignment summary."""

    try:
        with log_file.open(errors="replace") as fh:
            lines = [line.strip() for line in fh if line.strip()]
    except OSError:
        return False
    return bool(
        lines
        and re.search(r"\d+(?:\.\d+)?% overall alignment rate", lines[-1], re.I)
    )


def needs_regeneration(
    out_file: pathlib.Path,
    r1: pathlib.Path,
    r2: Optional[pathlib.Path],
    index_dir: pathlib.Path,
) -> bool:
    """
    Return True if the output file needs to be (re)generated because:
    - It doesn't exist, OR
    - Any input file has a newer timestamp than the output file.
    
    Input files checked: r1, r2 (if present), and all files in index_dir.
    """
    log_file = out_file.with_suffix(".log")
    if not out_file.is_file() or not psl_log_is_complete(log_file):
        return True
    
    out_mtime = out_file.stat().st_mtime
    
    # Check read files
    if r1.stat().st_mtime > out_mtime:
        return True
    if r2 is not None and r2.stat().st_mtime > out_mtime:
        return True
    
    # Check all index files (*.bt2, genomes.txt, etc.)
    for index_file in index_dir.iterdir():
        if index_file.is_file() and index_file.stat().st_mtime > out_mtime:
            return True
    
    return False


def read_reads_manifest(
    manifest_path: pathlib.Path,
) -> Dict[str, Tuple[pathlib.Path, Optional[pathlib.Path]]]:
    """
    Parse the shotgun‑metagenomics manifest and return
    sample_id → (R1_path, R2_path or None).

    * Only rows whose *Data Type* column equals ``Reads`` are kept.
    * If the manifest contains **two rows** for the same sample – one ending
      in ``_R1.fastq.gz`` and the other ending in ``_R2.fastq.gz`` – they are
      paired and returned as (R1, R2).
    * If only a single file is present for a sample, it is returned as
      (R1, None) (single‑end mode).
    """
    # First collect **all** read file paths for each sample
    temp: Dict[str, List[pathlib.Path]] = {}
    with manifest_path.open(newline="") as f:
        tsv = csv.DictReader(f, delimiter="\t")
        for row in tsv:
            if row["Data Type"].strip() != "Reads":
                continue

            sample_id = row["Sample ID"].strip()
            rel_path = row["File Name"].strip()
            read_path = SHOTGUN_DIR / rel_path

            if not read_path.is_file():
                print(
                    f"[WARN] Read file not found for {sample_id}: {read_path}",
                    file=sys.stderr,
                )
                continue

            temp.setdefault(sample_id, []).append(read_path)

    # Now turn the list of paths into a (R1, R2) tuple per sample
    samples: Dict[str, Tuple[pathlib.Path, Optional[pathlib.Path]]] = {}
    for sample_id, paths in temp.items():
        # If there is only one file, treat it as single‑end
        if len(paths) == 1:
            samples[sample_id] = (paths[0], None)
            continue

        # Build a lookup: base name (without _R1/_R2) → (R1, R2)
        r1: Optional[pathlib.Path] = None
        r2: Optional[pathlib.Path] = None
        base_to_pair: Dict[
            str, Tuple[Optional[pathlib.Path], Optional[pathlib.Path]]
        ] = {}

        for p in paths:
            name = p.name
            if name.endswith("_R1.fastq.gz"):
                base = name[:-len("_R1.fastq.gz")]
                pair = base_to_pair.setdefault(base, (None, None))
                base_to_pair[base] = (p, pair[1])          # set R1
            elif name.endswith("_R2.fastq.gz"):
                base = name[:-len("_R2.fastq.gz")]
                pair = base_to_pair.setdefault(base, (None, None))
                base_to_pair[base] = (pair[0], p)          # set R2
            else:
                # Not following the _R1/_R2 convention – keep as a fallback
                base = name
                base_to_pair.setdefault(base, (p, None))

        # Prefer the first base that has both mates
        for base, (maybe_r1, maybe_r2) in base_to_pair.items():
            if maybe_r1 and maybe_r2:
                r1, r2 = maybe_r1, maybe_r2
                break

        # If we never found a true pair, just take the first file as R1
        if r1 is None:
            r1 = paths[0]
            r2 = None

        samples[sample_id] = (r1, r2)

    return samples


def list_indices(indices_root: pathlib.Path) -> List[pathlib.Path]:
    """
    Return a list of directories that look like Bowtie2 indices.
    A valid index directory must contain at least one *.bt2 file
    (named index.1.bt2, index.2.bt2, …) and a genomes.txt file.
    """
    idx_dirs: List[pathlib.Path] = []
    if not indices_root.is_dir():
        return idx_dirs
    small_suffixes = ("1", "2", "3", "4", "rev.1", "rev.2")
    for p in sorted(indices_root.iterdir()):
        if not p.is_dir():
            continue
        if not (p / "genomes.txt").is_file():
            continue
        small_complete = all((p / f"index.{suffix}.bt2").is_file() for suffix in small_suffixes)
        large_complete = all((p / f"index.{suffix}.bt2l").is_file() for suffix in small_suffixes)
        if small_complete or large_complete:
            idx_dirs.append(p)
    return idx_dirs


def _run_pipeline(bowtie_cmd, sam2psl_cmd, out_fh, log_fh):
    """
    Execute:  bowtie2 … | sam2psl.py …
    Returns (bowtie2_returncode, sam2psl_returncode).
    All stderr from both programs is written to ``log_fh``.
    """
    bowtie_proc = None
    sam2psl_proc = None
    try:
        bowtie_proc = subprocess.Popen(
            bowtie_cmd,
            stdout=subprocess.PIPE,
            stderr=log_fh,
        )

        sam2psl_proc = subprocess.Popen(
            sam2psl_cmd,
            stdin=bowtie_proc.stdout,
            stdout=out_fh,
            stderr=log_fh,
        )

        # Close Bowtie2 stdout in the parent so EOF is delivered to sam2psl
        bowtie_proc.stdout.close()

        rc2 = sam2psl_proc.wait()
        rc1 = bowtie_proc.wait()

        return rc1, rc2

    except Exception as e:
        log_fh.write(f"[EXCEPTION] pipeline execution failed: {e}\n".encode())
        return 1, 1
    finally:
        for proc in (sam2psl_proc, bowtie_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def build_psl(
    sample_id: str,
    r1: pathlib.Path,
    r2: Optional[pathlib.Path],
    index_dir: pathlib.Path,
    out_dir: pathlib.Path,
    bowtie_threads: int = 4,
) -> bool:
    """
    Run Bowtie2 → sam2psl for a single (sample, index) pair and write the
    resulting PSL file.  A per‑job log file records the commands and any
    stderr output.
    """
    index_name = index_dir.name
    out_psl = out_dir / f"{sample_id}_vs_{index_name}.psl"
    log_file = out_dir / f"{sample_id}_vs_{index_name}.log"

    # Check if regeneration is needed based on timestamps
    if not needs_regeneration(out_psl, r1, r2, index_dir):
        # Output file exists and is newer than all inputs – skip
        return True

    # --------------------------------------------------------------
    # Bowtie2 command line
    # --------------------------------------------------------------
    bowtie_cmd = [
        str(BOWTIE2),
        "-x",
        str(index_dir / "index"),
        "-k",
        "48",
        "--threads",
        str(bowtie_threads),
        "--fast",
    ]

    if r2 is None:
        bowtie_cmd += ["-U", str(r1)]
    else:
        bowtie_cmd += ["-1", str(r1), "-2", str(r2)]

    # --------------------------------------------------------------
    # sam2psl command line
    # --------------------------------------------------------------
    sam2psl_cmd = [
        sys.executable,
        str(SAM2PSL),
        "-i",
        "-",
        "-o",
        "-",
    ]

    # --------------------------------------------------------------
    # Run the pipeline, logging the exact commands used
    # --------------------------------------------------------------
    out_fd, out_tmp_name = tempfile.mkstemp(
        prefix=f".{out_psl.name}.", suffix=".tmp", dir=out_dir
    )
    log_fd, log_tmp_name = tempfile.mkstemp(
        prefix=f".{log_file.name}.", suffix=".tmp", dir=out_dir
    )
    out_tmp = pathlib.Path(out_tmp_name)
    log_tmp = pathlib.Path(log_tmp_name)
    try:
        with os.fdopen(out_fd, "wb") as out_fh, os.fdopen(log_fd, "wb") as log_fh:
            log_fh.write(b"[COMMANDS]\n")
            log_fh.write(f"Bowtie2:  {' '.join(bowtie_cmd)}\n".encode())
            log_fh.write(f"sam2psl:  {' '.join(sam2psl_cmd)}\n".encode())
            log_fh.write(b"\n")
            log_fh.flush()

            rc1, rc2 = _run_pipeline(bowtie_cmd, sam2psl_cmd, out_fh, log_fh)

        os.replace(log_tmp, log_file)
        if rc1 == 0 and rc2 == 0 and psl_log_is_complete(log_file):
            os.replace(out_tmp, out_psl)
            return True
    finally:
        for tmp_path in (out_tmp, log_tmp):
            try:
                tmp_path.unlink()
            except FileNotFoundError:
                pass

    print(
        f"[FAIL] pipeline failed for {sample_id} vs {index_name} (see {log_file})",
        file=sys.stderr,
    )
    return False


def _write_sge_script(
    sample_id: str,
    r1: pathlib.Path,
    r2: Optional[pathlib.Path],
    index_dir: pathlib.Path,
    out_dir: pathlib.Path,
    threads: int,
) -> pathlib.Path:
    """
    Create a tiny sh script that reproduces the work done by ``build_psl``.
    The script is written to ``out_dir`` and its path is returned.
    """
    index_name = index_dir.name
    out_psl = out_dir / f"{sample_id}_vs_{index_name}.psl"
    log_file = out_dir / f"{sample_id}_vs_{index_name}.log"
    script_path = out_dir / f"sge_{sample_id}_vs_{index_name}.sh"

    # Header required by SGE
    header = """#!/bin/bash
#$ -cwd
#$ -S /bin/bash
"""

    # Build the Bowtie2 command (as a single string for the script)
    bowtie_parts = [
        shlex.quote(str(BOWTIE2)),
        "-x",
        shlex.quote(str(index_dir / "index")),
        "-k",
        "48",
        "--threads",
        str(threads),
        "--fast",
    ]
    if r2 is None:
        bowtie_parts += ["-U", shlex.quote(str(r1))]
    else:
        bowtie_parts += ["-1", shlex.quote(str(r1)), "-2", shlex.quote(str(r2))]

    bowtie_cmd = " ".join(bowtie_parts)

    # sam2psl command
    sam2psl_cmd = (
        f"{shlex.quote(sys.executable)} {shlex.quote(str(SAM2PSL))} -i - -o -"
    )

    # Script body
    body = f"""
set -euo pipefail

tmp_psl={shlex.quote(str(out_psl))}.tmp.$$
trap 'rm -f "$tmp_psl"' EXIT HUP INT TERM

# write the command lines to the log file
echo "[HOSTNAME]" > {shlex.quote(str(log_file))}
/bin/hostname >> {shlex.quote(str(log_file))}
echo "[COMMANDS]" >> {shlex.quote(str(log_file))}
echo "Bowtie2:  {bowtie_cmd}" >> {shlex.quote(str(log_file))}
echo "sam2psl:  {sam2psl_cmd}" >> {shlex.quote(str(log_file))}
echo "" >> {shlex.quote(str(log_file))}

# run the pipeline, appending any stderr to the same log file
({bowtie_cmd} 2>> {shlex.quote(str(log_file))}) | ({sam2psl_cmd} 2>> {shlex.quote(str(log_file))}) > "$tmp_psl" 2>> {shlex.quote(str(log_file))}
mv -f "$tmp_psl" {shlex.quote(str(out_psl))}
trap - EXIT HUP INT TERM
"""

    script_path.write_text(header + body)
    script_path.chmod(0o775)          # make it executable
    return script_path


# ----------------------------------------------------------------------
# Main entry point
# ----------------------------------------------------------------------
def main() -> None:
    # ------------------------------------------------------------------
    # 1️⃣ Parse the optional ``--edr`` flag first so we can recompute
    #    all paths that depend on it.
    # ------------------------------------------------------------------
    pre_parser = argparse.ArgumentParser(add_help=False)
    pre_parser.add_argument(
        "-e",
        "--edr",
        type=pathlib.Path,
        default=DEFAULT_EDR,
        help=(
            "Root directory of the enigma data repository. "
            f"Default: {DEFAULT_EDR}"
        ),
    )
    pre_args, remaining_argv = pre_parser.parse_known_args()

    # Re‑initialise globals that depend on the repository root.
    global EDR, GENOME_DIR, SHOTGUN_DIR, MANIFEST, INDEX_ROOT, BOWTIE2, SAM2PSL
    EDR = pre_args.edr
    GENOME_DIR = EDR / "genome_processing"
    SHOTGUN_DIR = EDR / "shotgun_metagenomics"
    MANIFEST = SHOTGUN_DIR / "manifest.tsv"
    INDEX_ROOT = GENOME_DIR / "local_apps/find_environmental/indices"
    BOWTIE2 = GENOME_DIR / "local_apps/find_environmental/bin/bowtie2"
    SAM2PSL = GENOME_DIR / "local_apps/find_environmental/bin/sam2psl.py"

    # ------------------------------------------------------------------
    # 2️⃣ Full argument parser (now that defaults are known)
    # ------------------------------------------------------------------
    parser = argparse.ArgumentParser(
        description=(
            "Map shotgun metagenomic reads to all Bowtie2 indices and keep only "
            "the resulting *.psl files. Jobs are processed **serially** unless "
            "the ``--sge`` flag is given."
        )
    )
    parser.add_argument(
        "-e",
        "--edr",
        type=pathlib.Path,
        default=EDR,
        help=f"Root directory of the repository (default: {EDR})",
    )
    parser.add_argument(
        "--reads-manifest",
        default=MANIFEST,
        help="Path to the shotgun‑metagenomics manifest.tsv.",
    )
    parser.add_argument(
        "--indices-dir",
        default=INDEX_ROOT,
        help="Directory containing Bowtie2 index sub‑directories.",
    )
    parser.add_argument(
        "--out-dir",
        default=EDR / "shotgun_metagenomics" / "mapped_psl",
        help="Directory where *.psl files will be written.",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=4,
        help="Number of threads Bowtie2 should use per alignment.",
    )
    parser.add_argument(
        "--sge",
        action="store_true",
        help="If given, create a .sh file for each job and submit it to SGE with qsub.",
    )
    args = parser.parse_args(remaining_argv)

    # ------------------------------------------------------------------
    # Convert arguments to Path objects (in case the user supplied strings)
    # ------------------------------------------------------------------
    reads_manifest = pathlib.Path(args.reads_manifest)
    indices_root = pathlib.Path(args.indices_dir)
    out_dir = pathlib.Path(args.out_dir)

    try:
        with pipeline_lock(EDR):
            run_mapping(args, reads_manifest, indices_root, out_dir)
    except RuntimeError as exc:
        parser.error(str(exc))


def run_mapping(
    args: argparse.Namespace,
    reads_manifest: pathlib.Path,
    indices_root: pathlib.Path,
    out_dir: pathlib.Path,
) -> None:

    # ------------------------------------------------------------------
    # Sanity checks
    # ------------------------------------------------------------------
    _check_executables()
    out_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # 1️⃣ Load the reads manifest
    # ------------------------------------------------------------------
    sample_to_reads = read_reads_manifest(reads_manifest)
    if not sample_to_reads:
        print("[INFO] No read entries found in the manifest.", file=sys.stderr)
        return

    # ------------------------------------------------------------------
    # 2️⃣ Discover Bowtie2 indices
    # ------------------------------------------------------------------
    index_dirs = list_indices(indices_root)
    if not index_dirs:
        print("[INFO] No Bowtie2 index directories found.", file=sys.stderr)
        return

    # ------------------------------------------------------------------
    # 3️⃣ Build the list of (sample, index) jobs that need work
    # ------------------------------------------------------------------
    jobs: List[
        Tuple[str, pathlib.Path, Optional[pathlib.Path], pathlib.Path]
    ] = []
    for sample_id, (r1, r2) in sample_to_reads.items():
        for idx_dir in index_dirs:
            psl_path = out_dir / f"{sample_id}_vs_{idx_dir.name}.psl"
            if needs_regeneration(psl_path, r1, r2, idx_dir):
                jobs.append((sample_id, r1, r2, idx_dir))

    if not jobs:
        print(
            "[INFO] All samples are already mapped to all current indices.",
            file=sys.stderr,
        )
        return

    print(
        f"[INFO] Need to run {len(jobs)} mapping jobs "
        f"({len(sample_to_reads)} samples × {len(index_dirs)} indices)."
    )

    # ------------------------------------------------------------------
    # 4️⃣ Run the jobs
    # ------------------------------------------------------------------
    if args.sge:
        # ----- SGE mode -------------------------------------------------
        failures = 0
        for job_no, (sample_id, r1, r2, idx_dir) in enumerate(jobs, start=1):
            print(f"[SGE JOB {job_no}/{len(jobs)}] {sample_id} → {idx_dir.name}")

            script_path = _write_sge_script(
                sample_id,
                r1,
                r2,
                idx_dir,
                out_dir,
                args.threads,
            )
            # Submit to SGE
            try:
                subprocess.run(["qsub",
                                "-sync",
                                "y",
                                "-o",
                                "/dev/null",
                                "-e",
                                "/dev/null",
                                "-pe",
                                "serial",
                                "4",
                                "-p",
                                "4",
                                str(script_path)], check=True)
                psl_path = out_dir / f"{sample_id}_vs_{idx_dir.name}.psl"
                if not psl_path.is_file() or not psl_log_is_complete(
                    psl_path.with_suffix(".log")
                ):
                    raise RuntimeError(
                        f"SGE job completed without a valid PSL/log: {script_path.name}"
                    )
                print(f"[COMPLETED] {script_path.name}")
            except subprocess.CalledProcessError as e:
                failures += 1
                print(
                    f"[ERROR] qsub failed for {script_path.name}: {e}",
                    file=sys.stderr,
                )
            except RuntimeError as e:
                failures += 1
                print(f"[ERROR] {e}", file=sys.stderr)
    else:
        # ----- Serial mode -----------------------------------------------
        failures = 0
        for job_no, (sample_id, r1, r2, idx_dir) in enumerate(jobs, start=1):
            print(f"[JOB {job_no}/{len(jobs)}] {sample_id} → {idx_dir.name}")
            succeeded = build_psl(
                sample_id, r1, r2, idx_dir, out_dir, args.threads
            )

            if succeeded:
                print(f"[DONE] {sample_id} → {idx_dir.name}")
            else:
                failures += 1
                print(f"[FAIL] {sample_id} → {idx_dir.name}", file=sys.stderr)

    if failures:
        raise RuntimeError(f"{failures} mapping job(s) failed")
    print("[INFO] All jobs completed successfully.")


if __name__ == "__main__":
    main()
