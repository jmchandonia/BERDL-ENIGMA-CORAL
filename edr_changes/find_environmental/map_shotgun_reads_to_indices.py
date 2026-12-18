#!/usr/bin/env python3
"""
map_shotgun_reads_to_indices.py

Map shotgun metagenomic reads (listed in a manifest) to every Bowtie2 index
that was created by `update_bowtie2_indices.py`.

The unit of mapping is a *source* (see ``pipeline_common.mapping_units``): the
folder directly above ``reads`` in the shotgun area, i.e. a sample, or one
filter fraction of a sample. All raw libraries of a source are mapped together
in one Bowtie2 run, and the output is named ``<source>_vs_<index>.psl``. A PSL
made from a different set of read files than the source has now is redone.  The SAM output of Bowtie2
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

from pipeline_common import pipeline_lock, mapping_units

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
    pairs: List[Tuple[pathlib.Path, pathlib.Path]],
    index_dir: pathlib.Path,
) -> bool:
    """
    Return True if the output file needs to be (re)generated because:
    - it doesn't exist or its log is incomplete, OR
    - it was made from a different set of read files than ``pairs``, OR
    - any input file has a newer timestamp than the output file.
    """
    log_file = out_file.with_suffix(".log")
    if not out_file.is_file() or not psl_log_is_complete(log_file):
        return True
    if reads_in_log(log_file) != {p.name for pair in pairs for p in pair}:
        return True
    out_mtime = out_file.stat().st_mtime
    for pair in pairs:
        for p in pair:
            if p.stat().st_mtime > out_mtime:
                return True
    for index_file in index_dir.iterdir():
        if index_file.is_file() and index_file.stat().st_mtime > out_mtime:
            return True
    return False


def reads_in_log(log_file: pathlib.Path) -> set:
    """File names of the reads on the Bowtie2 command line recorded in a job log."""
    try:
        with log_file.open(errors="replace") as fh:
            for line in fh:
                if line.startswith("Bowtie2:"):
                    return {pathlib.Path(x).name for x in re.findall(r"[^\s,]+\.fastq\.gz", line)}
    except OSError:
        pass
    return set()


def bowtie_read_args(pairs: List[Tuple[pathlib.Path, pathlib.Path]]) -> List[str]:
    """Bowtie2 arguments for all libraries of one source (comma-separated lists)."""
    return ["-1", ",".join(str(a) for a, _ in pairs), "-2", ",".join(str(b) for _, b in pairs)]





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
    pairs: List[Tuple[pathlib.Path, pathlib.Path]],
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
    if not needs_regeneration(out_psl, pairs, index_dir):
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

    bowtie_cmd += bowtie_read_args(pairs)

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
    pairs: List[Tuple[pathlib.Path, pathlib.Path]],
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
    bowtie_parts += [shlex.quote(x) for x in bowtie_read_args(pairs)]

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
        "--dry-run",
        action="store_true",
        help="List the mapping jobs that are needed, per source, and stop.",
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        help="Map only this source (may be given several times).",
    )
    parser.add_argument(
        "--sge-parallel",
        type=int,
        default=1,
        help="With --sge: how many jobs to have submitted at once (each waits for its own job).",
    )
    parser.add_argument(
        "--sge-keep-free",
        type=int,
        default=None,
        help="With --sge: submit a job only while the cluster would still have at least this many "
             "slots open afterwards. Hosts that a queued job has asked for by name are left alone.",
    )
    parser.add_argument(
        "--sge-priority",
        default="4",
        help="With --sge: value for qsub -p.",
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
    units = mapping_units(EDR)
    if args.only:
        units = {u: v for u, v in units.items() if u in set(args.only)}
    if not units:
        print("[INFO] No raw paired reads found in the manifest.", file=sys.stderr)
        return

    index_dirs = list_indices(indices_root)
    if not index_dirs:
        print("[INFO] No Bowtie2 index directories found.", file=sys.stderr)
        return

    # ------------------------------------------------------------------
    # Build the list of (source, index) jobs that need work
    # ------------------------------------------------------------------
    jobs = []
    per_unit: Dict[str, int] = {}
    for unit, info in sorted(units.items()):
        for idx_dir in index_dirs:
            psl_path = out_dir / f"{unit}_vs_{idx_dir.name}.psl"
            if needs_regeneration(psl_path, info["pairs"], idx_dir):
                jobs.append((unit, info["pairs"], idx_dir))
                per_unit[unit] = per_unit.get(unit, 0) + 1
    print(
        f"[INFO] {len(units)} sources x {len(index_dirs)} indices; "
        f"{len(jobs)} mapping jobs needed for {len(per_unit)} sources."
    )
    if args.dry_run:
        for unit, n in sorted(per_unit.items()):
            print(f"  {unit}\t{n} jobs\t{len(units[unit]['pairs'])} libraries")
        return
    if not jobs:
        return

    import threading, time
    gate = threading.Lock()

    def usable_queues() -> Dict[str, int]:
        """Open slots per queue instance, leaving out hosts that a queued job has asked for by name
        (such a job needs its host to empty out, and new jobs landing there would keep it waiting)."""
        def out(cmd):
            return subprocess.run(cmd, stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        wanted = set(re.findall(r"hostname=(\S+)", out(["qstat", "-u", "*", "-s", "p", "-r"])))
        free = {}
        for l in out(["qstat", "-f"]).splitlines():
            f = l.split()
            if len(f) >= 3 and "@" in f[0] and re.fullmatch(r"\d+/\d+/\d+", f[2]):
                if f[0].split("@", 1)[1] in wanted or (len(f) > 5 and re.search(r"[dDEuaAsS]", f[5])):
                    continue
                resv, used, tot = map(int, f[2].split("/"))
                free[f[0]] = tot - used - resv
        return free

    def queued_slots() -> int:
        """Slots this run's own queued jobs (named sge_*) will take when scheduled."""
        mine = subprocess.run(["qstat", "-s", "p"], stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        return sum(int(l.split()[-1]) if l.split()[-1].isdigit() else 1
                   for l in mine.splitlines()[2:] if " qw " in l and " sge_" in l)

    def wait_for_room() -> List[str]:
        """Hold the gate until one more job leaves --sge-keep-free slots open; return qsub queue arguments."""
        if args.sge_keep_free is None:
            return []
        with gate:
            while True:
                try:
                    free = usable_queues()
                    if free and sum(free.values()) - queued_slots() - args.threads >= args.sge_keep_free:
                        break
                except Exception:
                    pass
                time.sleep(60)
            time.sleep(20)          # let the scheduler place the job just submitted before the next check
            return ["-q", ",".join(sorted(free))]

    def run_sge(job_no, job):
        unit, pairs, idx_dir = job
        script_path = _write_sge_script(unit, pairs, idx_dir, out_dir, args.threads)
        queue_args = wait_for_room()
        try:
            subprocess.run(["qsub", "-sync", "y", "-o", "/dev/null", "-e", "/dev/null"] + queue_args + [
                            "-pe", "serial", str(args.threads), "-p", str(args.sge_priority), str(script_path)],
                           check=True, stdout=subprocess.DEVNULL)
            psl_path = out_dir / f"{unit}_vs_{idx_dir.name}.psl"
            if not psl_path.is_file() or not psl_log_is_complete(psl_path.with_suffix(".log")):
                raise RuntimeError(f"SGE job completed without a valid PSL/log: {script_path.name}")
            print(f"[COMPLETED {job_no}/{len(jobs)}] {script_path.name}", flush=True)
            return True
        except (subprocess.CalledProcessError, RuntimeError) as e:
            print(f"[ERROR] {script_path.name}: {e}", file=sys.stderr, flush=True)
            return False

    if args.sge:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=max(1, args.sge_parallel)) as pool:
            results = list(pool.map(lambda x: run_sge(*x), enumerate(jobs, start=1)))
        failures = results.count(False)
    else:
        failures = 0
        for job_no, (unit, pairs, idx_dir) in enumerate(jobs, start=1):
            print(f"[JOB {job_no}/{len(jobs)}] {unit} -> {idx_dir.name}", flush=True)
            if not build_psl(unit, pairs, idx_dir, out_dir, args.threads):
                failures += 1
                print(f"[FAIL] {unit} -> {idx_dir.name}", file=sys.stderr)
    if failures:
        raise RuntimeError(f"{failures} mapping job(s) failed")
    print("[INFO] All jobs completed successfully.")


if __name__ == "__main__":
    main()
