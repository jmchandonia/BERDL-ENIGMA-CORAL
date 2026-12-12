#!/usr/bin/env python3
"""Helpers for building a CORAL import package (bricks, static TSVs, process TSVs).

Import this from a builder script in the project's `tools/` directory:

    import sys; sys.path.insert(0, "<repo>/skills/coral-data-modeling/scripts")
    import coral_build_lib as cb

    ont = cb.Ontology()                                   # installed ontologies; or cb.Ontology("/path/to/staged")
    pkg = cb.Package("coral_import/my_topic_20270101", ont)   # refuses to overwrite an existing package
    brick = cb.brick(ont, "lab_measurement_topic_2027", "One-sentence description that stands alone.",
                     "DA:0000005",                        # data type, by CURIE or exact name
                     array_context=[cb.ctx(ont, "ENIGMA Campaign", cb.term_value(ont, "ENIGMA:0000166")),
                                    cb.comment(ont, "Source: ...")],
                     dims=[cb.dim(ont, "environmental sample", [cb.object_refs(ont, "environmental sample ID", names)])],
                     variables=[cb.values(ont, "concentration", "float", numbers, unit="micromolar",
                                          context=[cb.ctx(ont, "molecule from list", cb.term_value(ont, "CHEBI:17632"))])])
    pkg.write_brick(brick)                                # shape check + CORAL validator; raises on failure
    pkg.write_process("process_assay_topic_20270101.tsv", [dict(process="Assay Geochemistry", person="...", ...)])
    pkg.finish(import_lines=[...], readme="...")

Every term is given by CURIE or by its exact current name; the label written to the JSON is always read from the
ontology files, so it cannot be stale. See references/brick-format.md for what the JSON means.
"""
from __future__ import annotations

import shutil
import csv
import glob
import hashlib
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parents[3]


def _setting(key: str, default: str = "") -> str:
    """A setting from the environment, else from the .env file of the repository this skill lives in."""
    if os.environ.get(key):
        return os.environ[key]
    env = REPO / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return default


DEFAULT_ONTOLOGIES = _setting("CORAL_ONTOLOGIES", "/home/coral/prod/data_import/ontologies")


def typedef_fields(type_name: str) -> list[dict]:
    """The typedef's field definitions for a static type (the file named by CORAL_TYPEDEF)."""
    path = _setting("CORAL_TYPEDEF")
    if not path:
        raise RuntimeError("CORAL_TYPEDEF is not set (environment or repository .env)")
    for group in json.load(open(path)).values():
        for td in group if isinstance(group, list) else []:
            if isinstance(td, dict) and td.get("name") == type_name:
                return td["fields"]
    raise KeyError(f"no static type {type_name!r} in {path}")


def coral_export_dir() -> Path:
    """The static TSV directory of the newest CORAL export (CORAL_EXPORT, else the latest sync run in the repository)."""
    if _setting("CORAL_EXPORT"):
        return Path(_setting("CORAL_EXPORT"))
    runs = sorted((REPO / "sync-coral-to-berdl" / "exports").glob("sync-*/coral_export/static_tsv"))
    if not runs:
        raise RuntimeError("no CORAL export found; set CORAL_EXPORT to a directory of <Type>.tsv files")
    return runs[-1]


def coral_names(type_name: str, column: str | None = None) -> set[str]:
    """Unique names of a static type in the newest CORAL export, to check links and new names against.

    `type_name` as in the typedef (Strain, Sample, Protocol ...). The name column is found from the typedef (its
    unique-key field); pass `column` to override. For bricks use type_name "ddt_ndarray", column "ddt_ndarray_name".
    The export is only as current as the last sync: say so in the package README, and re-check before loading."""
    csv.field_size_limit(1 << 30)
    if type_name == "ddt_ndarray":
        path = coral_export_dir().parents[1] / "berdl_upload" / "data" / "ddt_ndarray.tsv"
        with path.open(newline="") as h:
            return {row[column or "ddt_ndarray_name"] for row in csv.DictReader(h, delimiter="\t")}
    path = coral_export_dir() / f"{type_name}.tsv"
    if not path.exists():
        hits = [p for p in coral_export_dir().glob("*.tsv") if p.stem.lower() == type_name.lower()]
        if not hits:
            raise FileNotFoundError(f"{path} (available: {sorted(p.stem for p in coral_export_dir().glob('*.tsv'))[:40]})")
        path = hits[0]
    with path.open(newline="") as h:
        r = csv.DictReader(h, delimiter="\t")
        if column is None:
            upk = [f["name"] for f in typedef_fields(type_name) if f.get("UPK")]
            column = next((c for c in r.fieldnames if upk and c.lower().endswith(upk[0].lower())), None)
            if column is None:
                raise KeyError(f"cannot find the name column of {type_name} in {r.fieldnames}; pass column=")
        return {row[column] for row in r if row.get(column)}
SKIP_FILES = {"generics_demo.obo", "chebi_stub_module.obo", "uo_stub_module.obo"}
PREFERRED_PREFIXES = ("ME", "DA", "ENIGMA", "PROCESS", "UO")   # used to resolve a name that several ontologies share
PROCESS_COLUMNS = ["process", "person", "campaign", "protocol", "date_start", "date_end", "input_objects", "output_objects"]


class Ontology:
    """Term names from a directory of .obo files (the installed directory, or a staged copy)."""

    def __init__(self, directory: str | os.PathLike | None = None):
        self.directory = Path(directory or DEFAULT_ONTOLOGIES)
        self.name: dict[str, str] = {}
        self.by_name: dict[str, list[str]] = {}
        for path in sorted(glob.glob(str(self.directory / "*.obo"))):
            if os.path.basename(path) in SKIP_FILES:
                continue
            cur = None
            with open(path, errors="ignore") as h:
                for line in h:
                    if line.startswith("id: "):
                        cur = line[4:].strip()
                    elif cur and line.startswith("name: "):
                        if cur not in self.name:
                            self.name[cur] = line[6:].strip()
                            self.by_name.setdefault(self.name[cur], []).append(cur)
                        cur = None
        if not self.name:
            raise SystemExit(f"no ontology terms found in {self.directory}")

    def curie(self, key: str) -> str:
        """Resolve a CURIE or an exact term name to a CURIE. Ambiguous names must be given as CURIEs."""
        if key in self.name:
            return key
        ids = self.by_name.get(key, [])
        if len(ids) == 1:
            return ids[0]
        if len(ids) > 1:      # the project's own ontologies win over terms bundled in imported ones
            own = [i for i in ids if i.split(":")[0] in PREFERRED_PREFIXES]
            if len(own) == 1:
                return own[0]
        if not ids:
            raise KeyError(f"no ontology term named or identified {key!r} in {self.directory} (try scripts/find_term.py)")
        raise KeyError(f"term name {key!r} is ambiguous ({', '.join(ids)}); give the CURIE")

    def term(self, key: str) -> dict:
        c = self.curie(key)
        return {"term_name": self.name[c], "oterm_ref": c, "oterm_name": self.name[c]}


# ---- scalar values used in context --------------------------------------------------------------------------------

def text_value(text: str) -> dict:
    return {"scalar_type": "string", "string_value": text}


def term_value(ont: Ontology, key: str) -> dict:
    c = ont.curie(key)
    return {"scalar_type": "oterm_ref", "oterm_ref": c, "string_value": ont.name[c]}


def number_value(number: float) -> dict:
    return {"scalar_type": "float", "float_value": float(number)}


def ctx(ont: Ontology, microtype: str, value: dict, unit: str | None = None) -> dict:
    """One context contexton: microtype + scalar value (+ unit for numbers)."""
    out = {"value_type": ont.term(microtype), "value": value}
    if unit:
        out["value_units"] = ont.term(unit)
    return out


def comment(ont: Ontology, text: str) -> dict:
    return ctx(ont, "comment", text_value(text))


# ---- arrays of values (dimension variables and data variables) -----------------------------------------------------

_KEYS = {"float": "float_values", "int": "int_values", "string": "string_values", "boolean": "boolean_values"}


def values(ont: Ontology, microtype: str, scalar: str, data: list, unit: str | None = None, context: list | None = None) -> dict:
    """A typed array: numbers need a unit; booleans are stored as 1/0; missing values are None (JSON null)."""
    if scalar not in _KEYS:
        raise ValueError(f"scalar type {scalar!r}; use float, int, string or boolean (or object_refs / term_refs)")
    if scalar in ("float", "int") and not unit:
        raise ValueError(f"{microtype}: numeric values need a unit term")
    if scalar == "float":
        data = [None if v is None else float(v) for v in data]
    elif scalar == "int":
        data = [None if v is None else int(v) for v in data]
    elif scalar == "boolean":
        data = [None if v is None else (1 if v else 0) for v in data]
    out = {"value_type": ont.term(microtype), "values": {"scalar_type": scalar, _KEYS[scalar]: list(data)}}
    if unit:
        out["value_units"] = ont.term(unit)
    if context:
        out["value_context"] = context
    return out


def object_refs(ont: Ontology, microtype: str, names: list, context: list | None = None) -> dict:
    """Links to static objects by unique name (mirrored into string_values, as CORAL requires)."""
    out = {"value_type": ont.term(microtype), "values": {"scalar_type": "object_ref", "object_refs": list(names), "string_values": list(names)}}
    if context:
        out["value_context"] = context
    return out


def term_refs(ont: Ontology, microtype: str, keys: list, labels: list | None = None, context: list | None = None) -> dict:
    """Links to ontology terms. `labels` are the source's own labels; default is each term's name."""
    curies = [None if k is None else ont.curie(k) for k in keys]
    shown = list(labels) if labels is not None else [None if c is None else ont.name[c] for c in curies]
    out = {"value_type": ont.term(microtype), "values": {"scalar_type": "oterm_ref", "oterm_refs": curies, "string_values": shown}}
    if context:
        out["value_context"] = context
    return out


def dim(ont: Ontology, dimension_type: str, typed_values: list) -> dict:
    sizes = {_length(tv["values"]) for tv in typed_values}
    if len(sizes) != 1:
        raise ValueError(f"dimension {dimension_type}: variables have different lengths {sorted(sizes)}")
    return {"data_type": ont.term(dimension_type), "size": sizes.pop(), "typed_values": typed_values}


def brick(ont: Ontology, name: str, description: str, data_type: str, array_context: list, dims: list, variables: list) -> dict:
    """Assemble a brick. `name` has no suffix: `.hndarray` is added for several data variables, `.ndarray` for one.

    Values of each data variable are flattened in row-major order: the last dimension varies fastest."""
    if not variables:
        raise ValueError("a brick needs at least one data variable")
    marker = {"value_type": ont.term("data variables type"), "value": term_value(ont, data_type)}
    several = len(variables) > 1
    obj = {"name": f"{name}.{'hndarray' if several else 'ndarray'}", "description": description, "data_type": ont.term(data_type),
           "array_context": ([marker] if several else []) + list(array_context), "n_dimensions": len(dims), "dim_context": dims,
           "typed_values": variables}
    check_shape(obj)
    return obj


def _length(v: dict) -> int:
    for k in ("float_values", "int_values", "string_values", "boolean_values", "object_refs", "oterm_refs"):
        if k in v:
            return len(v[k])
    raise ValueError(f"no value list in {list(v)}")


def check_shape(obj: dict) -> None:
    n = 1
    for d in obj["dim_context"]:
        n *= d["size"]
        for tv in d["typed_values"]:
            if _length(tv["values"]) != d["size"]:
                raise ValueError(f"{obj['name']}: dimension variable {tv['value_type']['term_name']} has {_length(tv['values'])} values, dimension size is {d['size']}")
    for v in obj["typed_values"]:
        if _length(v["values"]) != n:
            raise ValueError(f"{obj['name']}: data variable {v['value_type']['term_name']} has {_length(v['values'])} values, shape needs {n}")


def validate(json_path: Path, ont: Ontology, check_dir: Path | None = None) -> tuple[bool, str]:
    """Run CORAL's validator (scripts/check_generic.sh) against the ontology directory `ont` was loaded from."""
    env = dict(os.environ)
    if check_dir:
        env["CHECK_DIR"] = str(check_dir)
    proc = subprocess.run([str(HERE / "check_generic.sh"), "--ontologies", str(ont.directory), str(json_path)], capture_output=True, text=True, env=env)
    return proc.returncode == 0, proc.stdout + proc.stderr


class Package:
    """An import package directory: json/, static/, process/, check/, reports/, README.md, files_to_import.txt, import_to_coral.py."""

    MARK = ".unfinished_build"

    def __init__(self, directory: str | os.PathLike, ont: Ontology):
        """A directory left by a build that did not reach finish() is replaced; a finished package is never overwritten."""
        self.dir = Path(directory)
        if self.dir.exists():
            if not (self.dir / self.MARK).exists():
                raise FileExistsError(f"refusing to overwrite {self.dir}: it is a finished package. Use a new dated name, or remove it yourself.")
            shutil.rmtree(self.dir)
        self.ont = ont
        for sub in ("json", "static", "process", "check", "reports"):
            (self.dir / sub).mkdir(parents=True)
        (self.dir / self.MARK).write_text("build in progress or failed; removed by finish()\n")
        self.files: list[str] = []

    def write_brick(self, obj: dict) -> Path:
        check_shape(obj)
        path = self.dir / "json" / (obj["name"].rsplit(".", 1)[0] + ".json")
        path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
        ok, out = validate(path, self.ont, self.dir / "check")
        if not ok:
            raise RuntimeError(f"validator rejected {path.name}:\n{out[-2000:]}")
        self.files.append(f"json/{path.name}")
        return path

    def write_static(self, filename: str, header: list[str], rows: list[dict]) -> Path:
        """A static-object TSV named <Type>_<what>_<date>.tsv. `header` must be typedef field names for that type.

        Checked against the typedef: no undeclared column, every required field present and filled (the primary key
        is omitted for additions, because CORAL assigns it)."""
        fields = {f["name"]: f for f in typedef_fields(filename.split("_")[0])}
        extra = [c for c in header if c not in fields]
        if extra:
            raise ValueError(f"{filename}: columns not in the typedef: {extra}; allowed: {sorted(fields)}")
        need = [n for n, f in fields.items() if f.get("required") and not f.get("PK")]
        missing = [n for n in need if n not in header]
        if missing:
            raise ValueError(f"{filename}: required fields missing: {missing}")
        for i, r in enumerate(rows):
            empty = [n for n in need if r.get(n) in (None, "")]
            if empty:
                raise ValueError(f"{filename} row {i + 1}: required values empty: {empty}")
        path = self.dir / "static" / filename
        with path.open("w", newline="") as h:
            w = csv.DictWriter(h, fieldnames=header, delimiter="\t", lineterminator="\n")
            w.writeheader(); w.writerows(rows)
        self.files.append(f"static/{filename}")
        return path

    def write_process(self, filename: str, rows: list[dict]) -> Path:
        """A process TSV. Keys: process, person, campaign, protocol, date_start, date_end, input_objects, output_objects.

        process/person/campaign are term names or CURIEs and are written as `Label <CURIE>`; input_objects and
        output_objects are lists of `Type: unique name` strings (bricks are `Generic: <name with suffix>`)."""
        path = self.dir / "process" / filename
        with path.open("w", newline="") as h:
            w = csv.DictWriter(h, fieldnames=PROCESS_COLUMNS, delimiter="\t", lineterminator="\n")
            w.writeheader()
            for r in rows:
                row = dict(r)
                for k in ("process", "person", "campaign"):
                    c = self.ont.curie(row[k]); row[k] = f"{self.ont.name[c]} <{c}>"
                for k in ("input_objects", "output_objects"):
                    if not isinstance(row[k], str):
                        row[k] = ", ".join(row[k])
                for k in ("protocol", "date_start", "date_end"):
                    row.setdefault(k, "")
                w.writerow(row)
        self.files.append(f"process/{filename}")
        return path

    def finish(self, import_lines: list[str], readme: str, summary: dict | None = None) -> None:
        """Write files_to_import.txt, import_to_coral.py (one `toolx.` call per line, in load order), README.md, reports/build_summary.json."""
        order = {"static": 0, "json": 1, "process": 2}
        self.files.sort(key=lambda f: order[f.split("/")[0]])
        (self.dir / self.MARK).unlink(missing_ok=True)
        (self.dir / "files_to_import.txt").write_text("\n".join(self.files) + "\n")
        (self.dir / "import_to_coral.py").write_text("\n".join(import_lines) + "\n")
        (self.dir / "README.md").write_text(readme.rstrip("\n") + "\n")
        hashes = {f: hashlib.sha256((self.dir / f).read_bytes()).hexdigest() for f in self.files}
        (self.dir / "reports" / "build_summary.json").write_text(json.dumps({**(summary or {}), "ontologies": str(self.ont.directory), "hashes": hashes}, indent=1) + "\n")
