#!/usr/bin/env python3
"""Shared safety helpers for the find_environmental update pipeline."""

import contextlib
import fcntl
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, Optional, TextIO, BinaryIO, Union


LOCK_ENV = "FIND_ENVIRONMENTAL_LOCK_HELD"
LOCK_NAME = ".update_isolates_to_environment_map.lock"


@contextlib.contextmanager
def pipeline_lock(edr_root: Union[str, Path]) -> Iterator[None]:
    """Hold the pipeline-wide non-blocking lock for a standalone stage.

    The shell orchestrator takes the same lock and exports ``LOCK_ENV=1`` so
    its child stages do not try to lock it again.  Direct/manual invocation of
    any Python stage still gets mutual exclusion.
    """

    if os.environ.get(LOCK_ENV) == "1":
        yield
        return

    app_dir = (
        Path(edr_root)
        / "genome_processing"
        / "local_apps"
        / "find_environmental"
    )
    if not app_dir.is_dir():
        raise RuntimeError(f"find_environmental application directory not found: {app_dir}")

    lock_path = app_dir / LOCK_NAME
    with lock_path.open("a+") as lock_fh:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(
                f"another find_environmental update is already running ({lock_path})"
            ) from exc
        try:
            lock_fh.seek(0)
            lock_fh.truncate()
            lock_fh.write(f"pid={os.getpid()}\n")
            lock_fh.flush()
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def atomic_open(
    destination: Union[str, Path],
    mode: str = "w",
    *,
    newline: Optional[str] = None,
) -> Iterator[Union[TextIO, BinaryIO]]:
    """Write a file beside its destination and publish it with ``os.replace``."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    binary = "b" in mode
    kwargs: Dict[str, Any] = {
        "mode": mode,
        "dir": str(path.parent),
        "prefix": f".{path.name}.",
        "suffix": ".tmp",
        "delete": False,
    }
    if not binary:
        kwargs["newline"] = newline

    tmp_fh = tempfile.NamedTemporaryFile(**kwargs)
    tmp_path = Path(tmp_fh.name)
    try:
        with tmp_fh as fh:
            yield fh
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def file_set_signature(
    paths: Iterable[Union[str, Path]],
    root: Union[str, Path],
    settings: Dict[str, Any],
) -> str:
    """Hash an exact input set, including names, sizes, mtimes, and settings."""

    base = Path(root)
    records = []
    for raw_path in sorted((Path(p) for p in paths), key=lambda p: str(p)):
        stat = raw_path.stat()
        try:
            name = str(raw_path.relative_to(base))
        except ValueError:
            name = str(raw_path)
        records.append((name, stat.st_size, stat.st_mtime_ns))
    payload = {"settings": settings, "inputs": records}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def load_json_state(path: Union[str, Path]) -> Dict[str, Any]:
    """Load a JSON object; a missing or invalid state file means no state."""

    state_path = Path(path)
    try:
        with state_path.open() as fh:
            value = json.load(fh)
    except (FileNotFoundError, OSError, ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def write_json_state(path: Union[str, Path], value: Dict[str, Any]) -> None:
    """Atomically write deterministic JSON state."""

    with atomic_open(path, "w", newline="") as fh:
        json.dump(value, fh, indent=2, sort_keys=True)
        fh.write("\n")


def mapping_units(edr_root: Union[str, Path]) -> Dict[str, Dict[str, Any]]:
    """Return the units the isolate-to-metagenome mapping works on, from the shotgun manifest.

    A unit is a *source*: one community that was sequenced. In the shotgun_metagenomics area a Sample that was
    split into filter fractions has one folder per source beneath it (<sample>/<source>/reads/...); a Sample that
    is its own source has none (<sample>/reads/...). The unit id is therefore the folder directly above ``reads``.

    All raw libraries of a unit are mapped together. Only raw paired files count (``*_R1.fastq.gz`` with its
    ``*_R2.fastq.gz``); processed reads kept beside them (``*_clean_paired.fastq.gz``) are ignored.

    Returns ``{unit_id: {"dir": <folder relative to shotgun_metagenomics>, "pairs": [(R1 path, R2 path), ...]}}``
    with the pairs sorted by file name.
    """
    import csv
    shotgun = Path(edr_root) / "shotgun_metagenomics"
    files: Dict[str, Dict[str, Dict[str, Path]]] = {}
    dirs: Dict[str, str] = {}
    with (shotgun / "manifest.tsv").open(newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if (row.get("Data Type") or "").strip() != "Reads":
                continue
            rel = (row.get("File Name") or "").strip()
            parts = rel.split("/")
            if "reads" not in parts:
                continue
            i = parts.index("reads")
            if i < 1:
                continue
            name = parts[-1]
            for tag in ("_R1.fastq.gz", "_R2.fastq.gz"):
                if name.endswith(tag) and (shotgun / rel).is_file():
                    unit = parts[i - 1]
                    dirs[unit] = "/".join(parts[:i])
                    files.setdefault(unit, {}).setdefault(name[: -len(tag)], {})[tag[1:3]] = shotgun / rel
    units: Dict[str, Dict[str, Any]] = {}
    for unit, libs in files.items():
        pairs = [(m["R1"], m["R2"]) for _, m in sorted(libs.items()) if "R1" in m and "R2" in m]
        if pairs:
            units[unit] = {"dir": dirs[unit], "pairs": pairs}
    return units
