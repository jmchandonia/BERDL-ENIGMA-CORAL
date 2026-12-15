"""Shared provenance metadata for CORAL phenotype-prediction processes."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


PROCESS_PERSON = "John-Marc Chandonia <ENIGMA:0000057>"
PROCESS_CAMPAIGN = "Environmental Atlas <ENIGMA:0000167>"


def source_file_date(path: Path) -> str:
    """Return the source file modification date as an ISO date in UTC."""
    if not path.is_file():
        raise FileNotFoundError(path)
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).date().isoformat()


def source_file_date_range(paths: Iterable[Path]) -> tuple[str, str]:
    """Return the inclusive UTC modification-date range for source files."""
    dates = [source_file_date(path) for path in dict.fromkeys(Path(path) for path in paths)]
    if not dates:
        raise ValueError("cannot derive a process date range without source files")
    return min(dates), max(dates)
