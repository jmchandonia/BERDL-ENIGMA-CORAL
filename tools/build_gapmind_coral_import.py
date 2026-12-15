#!/usr/bin/env python3
"""Build the CORAL GapMind genome x pathway-completeness ndarray."""

from __future__ import annotations

import argparse, csv, hashlib, json, os, subprocess, tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from phenotype_process_metadata import PROCESS_CAMPAIGN, PROCESS_PERSON, source_file_date, source_file_date_range

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "phenotype_predictions/edr_annotation_version_inventory.tsv"
STATIC = ROOT / "sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv"
OUTPUT = ROOT / "coral_import/phenotype_predictions_20260924"
JAVA_CLASSES = Path("/h/jmc/src/java/classes")
CHECK_SOURCE = ROOT / "tools/java/gov/lbl/enigma/app/CheckGenericProduction.java"
JARS = [Path("/h/jmc/.m2/repository") / p for p in (
    "com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar",
    "com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar",
    "com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar",
    "com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar", "org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar")]
ALLOWED = ["all steps were found", "may have a gap", "has a gap"]
TERMS = {
    "data": ("DA:0000076", "Microbial Phenotype Prediction", "Microbial Phenotype Prediction"),
    "genome": ("ME:0000245", "Genome", "genome"), "genome_id": ("ME:0000246", "Genome ID", "genome ID"),
    "pathway": ("ME:0000493", "Pathway", "pathway"), "category": ("ME:0000013", "Category", "category"),
    "gapmind_category": ("ME:0000495", "GapMind Pathway Completeness Category", "GapMind pathway completeness category"),
    "data_variables_type": ("ME:0000293", "Data Variables Type", "data variables type"),
    "method": ("ME:0000007", "Method", "method"), "version": ("ME:0000491", "Version", "version"),
    "link": ("ME:0000203", "Link", "link"), "comment": ("ME:0000011", "Comment", "comment"),
}


def term(k):
    ref, display, canonical = TERMS[k]; return {"term_name": display, "oterm_ref": ref, "oterm_name": canonical}


def prop(k, value): return {"value_type": term(k), "value": {"scalar_type": "string", "string_value": value}}


def oterm_prop(k, value): return {"value_type": term(k), "value": {"scalar_type": "oterm_ref", "oterm_ref": value}}


def vals(k, scalar, data, context=None):
    field = {"string": "string_values", "object_ref": "object_refs"}[scalar]
    payload = {"scalar_type": scalar, field: data}
    if scalar == "object_ref": payload["string_values"] = list(data)
    out = {"value_type": term(k), "values": payload}
    if context: out["value_context"] = context
    return out


def read(path):
    with path.open(encoding="utf-8", newline="") as h: return list(csv.DictReader(h, delimiter="\t"))


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as h:
        w=csv.DictWriter(h, fieldnames=fields, delimiter="\t", lineterminator="\n"); w.writeheader(); w.writerows(rows)


def digest(path):
    d=hashlib.sha256()
    with path.open("rb") as h:
        for b in iter(lambda:h.read(1024*1024),b""): d.update(b)
    return d.hexdigest()


def check(json_path, check_path):
    entries=[JAVA_CLASSES,*JARS]
    with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as tmp:
        r=subprocess.run(["javac","-cp",os.pathsep.join(map(str,entries)),"-d",tmp,str(CHECK_SOURCE)],cwd=ROOT,capture_output=True,text=True)
        if r.returncode: raise RuntimeError(r.stdout+r.stderr)
        r=subprocess.run(["java","-Xmx4g","-cp",os.pathsep.join([tmp,*map(str,entries)]),"gov.lbl.enigma.app.CheckGenericProduction",str(json_path)],cwd=ROOT,capture_output=True,text=True)
    check_path.parent.mkdir(parents=True,exist_ok=True); check_path.write_text(r.stdout+r.stderr)
    if r.returncode: raise AssertionError(f"CheckGeneric failed: {check_path}")
    return "passed"


def build(a):
    inventory=read(a.inventory); genomes={r["name"]:r for r in read(a.genome_tsv)}; strains={r["name"] for r in read(a.strain_tsv)}
    selected=sorted((r for r in inventory if r.get("gapmind_current_summary")=="1"),key=lambda r:r["genome_name"])
    normalized=[]; manifest=[]; axis_values=set(); source_row_counts=Counter()
    for row in selected:
        g,s=row["genome_name"],row["strain_name"]
        if g not in genomes or s not in strains or genomes[g].get("strain_id")!=s: raise AssertionError(f"GapMind genome mismatch: {g}")
        candidates=sorted(Path(row["annotation_version_path"]).glob("*_gapmind_summary.tsv"))
        candidates=[p for p in candidates if "gapmind-2022-10-28" not in p.name]
        if len(candidates)!=1: raise AssertionError(f"Expected one current GapMind summary for {g}: {candidates}")
        source=candidates[0]
        # The summary is extracted from the gapView result pages; those pages
        # carry the GapMind computation date, so they define process dates.
        results=[Path(row["annotation_version_path"])/"gapmind"/name for name in ("gapview_aa_results.html","gapview_carbon_results.html")]
        if not all(r.is_file() for r in results): raise AssertionError(f"Missing GapMind result pages for {g}: {results}")
        with source.open(encoding="utf-8", newline="") as handle:
            reader=csv.DictReader(handle,delimiter="\t"); rows=list(reader); source_fields=reader.fieldnames
        if source_fields != ["Category","Compound","Pathway Summary"]: raise AssertionError(f"GapMind schema drift: {source}")
        local=[]
        for r in rows:
            state=r["Pathway Summary"]
            if state not in ALLOWED: raise AssertionError(f"Unknown GapMind state in {source}: {state!r}")
            local.append((r["Category"],r["Compound"]))
            axis_values.add((r["Category"],r["Compound"]))
            normalized.append({"genome_name":g,"category":r["Category"],"pathway":r["Compound"],"pathway_completeness_category":state})
        if len(local) != len(set(local)): raise AssertionError(f"Duplicate GapMind pathway in {source}")
        source_row_counts[len(rows)] += 1
        manifest.append({"genome_name":g,"strain_name":s,"source_path":str(source),"source_modified_date":source_file_date(source),"file_size_bytes":source.stat().st_size,"sha256":digest(source),"source_rows":len(rows),"aa_results_path":str(results[0]),"aa_results_modified_date":source_file_date(results[0]),"carbon_results_path":str(results[1]),"carbon_results_modified_date":source_file_date(results[1])})
    axis=sorted(axis_values)
    genome_axis=[r["genome_name"] for r in selected]
    if len(genome_axis)!=3047 or len(axis)!=80: raise AssertionError(f"Unexpected GapMind shape: {len(genome_axis)} x {len(axis)}")
    state_by_key={(r["genome_name"],r["category"],r["pathway"]):r["pathway_completeness_category"] for r in normalized}
    if len(state_by_key)!=len(normalized): raise AssertionError("Duplicate GapMind source cell")
    states=[state_by_key.get((g,c,p)) for g in genome_axis for c,p in axis]
    document={"name":"gapmind_genome_pathway_completeness_20260924.ndarray","description":"GapMind amino-acid biosynthesis and carbon-catabolism pathway completeness categories for 3,047 ENIGMA isolate genomes",
      "data_type":term("data"),"array_context":[oterm_prop("data_variables_type",TERMS["data"][0]),prop("method","GapMind"),prop("version","93e68cf52d7d33d956e08c9a605d15133a876e5e (2024-05-31)"),prop("link","https://genomics.lbl.gov/enigma-data/genome_processing/"),prop("comment","Generated with the GapMind code in PaperBLAST commit 93e68cf52d7d33d956e08c9a605d15133a876e5e, checked out in the EDR gapmind-2024-07-11 source tree. Exact three-state source strings are preserved without confidence conversion.")],"n_dimensions":2,
      "dim_context":[{"data_type":term("genome"),"size":len(genome_axis),"typed_values":[vals("genome_id","object_ref",genome_axis)]},{"data_type":term("pathway"),"size":len(axis),"typed_values":[vals("pathway","string",[p for c,p in axis]),vals("category","string",[c for c,p in axis],[prop("comment","Exact GapMind source Category")])]}],
      "typed_values":[vals("gapmind_category","string",states,[prop("comment","Exact GapMind source Pathway Summary")])]}
    out=a.output_dir; norm=out/"normalized/gapmind_genome_pathway.tsv"; mani=out/"manifests/gapmind_source_manifest.tsv"; schema=out/"schemas/gapmind_genome_pathway.schema.json"; js=out/"json/gapmind_genome_pathway_completeness_20260924.json"; ck=out/"check"/f"{js.name}.check"; report=out/"validation/gapmind_build_report.json"; protocol=out/"static/Protocol_gapmind_20260924.tsv"; process=out/"process/process_gapmind_phenotype_prediction_20260924.tsv"
    write(norm,list(normalized[0]),normalized); write(mani,list(manifest[0]),manifest)
    schema_doc={"brick_name":document["name"],"data_type":{"id":"DA:0000076","name":"Microbial Phenotype Prediction"},"shape":[len(genome_axis),len(axis)],"dimensions":[{"name":"genome","id":"ME:0000245","variables":[{"name":"genome ID","id":"ME:0000246","scalar_type":"object_ref","foreign_key":"Genome.name"}]},{"name":"pathway","id":"ME:0000493","variables":[{"name":"pathway","id":"ME:0000493","source":"Compound"},{"name":"category","id":"ME:0000013","source":"Category"}]}],"data_variables":[{"name":"GapMind pathway completeness category","id":"ME:0000495","scalar_type":"string","source":"Pathway Summary","allowed_values":ALLOWED}],"uniqueness":["genome_name","category","pathway"],"null_semantics":"No nulls in this dense source snapshot; a future missing call is null and is not a fourth category."}
    schema.parent.mkdir(parents=True,exist_ok=True); schema.write_text(json.dumps(schema_doc,indent=2,sort_keys=True)+"\n"); js.parent.mkdir(parents=True,exist_ok=True); js.write_text(json.dumps(document,separators=(",",":"),allow_nan=False)+"\n")
    pname="gapmind-paperblast-93e68cf-edr-summary"
    if pname in {r["name"] for r in read(a.protocol_tsv)}: raise AssertionError(f"Protocol exists: {pname}")
    write(protocol,["name","description","link"],[{"name":pname,"description":"GapMind from PaperBLAST commit 93e68cf52d7d33d956e08c9a605d15133a876e5e (commit date 2024-05-31), checked out in EDR as gapmind-2024-07-11. Exact per-genome commands from genome_processing/scripts/run_gapmind.pl, after copying {strain}_Prodigal_proteins.faa to tmp/{genome}: `cd {gapmind_root} && bin/buildorgs.pl -out tmp/{genome}/orgs -orgs 'file:tmp/{genome}/{strain}_Prodigal_proteins.faa:{genome} downloaded'`; `cd {gapmind_root} && ( cd cgi ; ./gapView.cgi 'force=1&set=aa&orgs={genome}' ) >& tmp/{genome}/gapview_aa_build.html`; `cd {gapmind_root} && ( cd cgi ; ./gapView.cgi 'set=aa&orgs={genome}' ) >& tmp/{genome}/gapview_aa_results.html`; `cd {gapmind_root} && ( cd cgi ; ./gapView.cgi 'force=1&set=carbon&orgs={genome}' ) >& tmp/{genome}/gapview_carbon_build.html`; and `cd {gapmind_root} && ( cd cgi ; ./gapView.cgi 'set=carbon&orgs={genome}' ) >& tmp/{genome}/gapview_carbon_results.html`, where {gapmind_root} is `/auto/sahara/namib/home/gtl/enigma-data-repository/genome_processing/local_apps/gapmind-2024-07-11/PaperBLAST/` and braces denote per-genome substitutions. genome_processing/scripts/summarize_gapmind.pl then extracts the exact three-state pathway-summary strings from the two result HTML files.","link":"https://github.com/morgannprice/PaperBLAST/tree/93e68cf52d7d33d956e08c9a605d15133a876e5e/gapmind"}])
    date_start,date_end=source_file_date_range(Path(p) for r in manifest for p in (r["aa_results_path"],r["carbon_results_path"]))
    write(process,["process","person","campaign","protocol","date_start","date_end","input_objects","output_objects"],[{"process":"Computation <PROCESS:0000036>","person":PROCESS_PERSON,"campaign":PROCESS_CAMPAIGN,"protocol":pname,"date_start":date_start,"date_end":date_end,"input_objects":", ".join(f"Genome: {g}" for g in genome_axis),"output_objects":f"Generic: {document['name']}"}])
    checked="skipped" if a.skip_checkgeneric else check(js,ck)
    result={"generated_utc":datetime.now(timezone.utc).isoformat(),"status":"built","genomes":len(genome_axis),"pathways":len(axis),"source_rows":len(normalized),"source_runs_by_reported_pathway_count":dict(sorted(source_row_counts.items())),"null_cells":sum(v is None for v in states),"category_counts":dict(sorted(Counter(v for v in states if v is not None).items())),"process_date_basis":"gapView result page modification dates","process_date_range":[date_start,date_end],"allowed_categories":ALLOWED,"checkgeneric":checked,"review_required":[]}
    report.parent.mkdir(parents=True,exist_ok=True); report.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n"); return result


def args():
    p=argparse.ArgumentParser(); p.add_argument("--inventory",type=Path,default=INVENTORY); p.add_argument("--genome-tsv",type=Path,default=STATIC/"Genome.tsv"); p.add_argument("--strain-tsv",type=Path,default=STATIC/"Strain.tsv"); p.add_argument("--protocol-tsv",type=Path,default=STATIC/"Protocol.tsv"); p.add_argument("--output-dir",type=Path,default=OUTPUT); p.add_argument("--skip-checkgeneric",action="store_true"); return p.parse_args()


if __name__=="__main__": print(json.dumps(build(args()),indent=2,sort_keys=True))
