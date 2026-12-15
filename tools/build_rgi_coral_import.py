#!/usr/bin/env python3
"""Build an RGI/CARD resistance-determinant record brick for CORAL."""

from __future__ import annotations

import argparse, csv, hashlib, json, os, subprocess, tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from phenotype_process_metadata import PROCESS_CAMPAIGN, PROCESS_PERSON, source_file_date, source_file_date_range

ROOT=Path(__file__).resolve().parents[1]
INVENTORY=ROOT/"phenotype_predictions/edr_annotation_version_inventory.tsv"
STATIC=ROOT/"sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv"
OUTPUT=ROOT/"coral_import/phenotype_predictions_20260924"
ARO=ROOT/"phenotype_predictions/ontology_update_20260903/sources/aro-v3.2.5.obo"
JAVA_CLASSES=Path("/h/jmc/src/java/classes"); CHECK=ROOT/"tools/java/gov/lbl/enigma/app/CheckGenericProduction.java"
JARS=[Path("/h/jmc/.m2/repository")/p for p in ("com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar","com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar","com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar","com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar","org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar")]
HEADERS=["ORF_ID","Contig","Start","Stop","Orientation","Cut_Off","Pass_Bitscore","Best_Hit_Bitscore","Best_Hit_ARO","Best_Identities","ARO","Model_type","SNPs_in_Best_Hit_ARO","Other_SNPs","Drug Class","Resistance Mechanism","AMR Gene Family","Predicted_DNA","Predicted_Protein","CARD_Protein_Sequence","Percentage Length of Reference Sequence","ID","Model_ID","Nudged","Note"]
T={
"data":("DA:0000076","Microbial Phenotype Prediction","Microbial Phenotype Prediction"),"gene":("ME:0000059","Gene","gene"),"genome_id":("ME:0000246","Genome ID","genome ID"),"comment":("ME:0000011","Comment","comment"),"contig":("ME:0000240","Contig","contig"),"start":("ME:0000242","Sequence Start","sequence start"),"stop":("ME:0000243","Sequence Stop","sequence stop"),"category":("ME:0000013","Category","category"),"aro":("ME:0000501","ARO Accession","ARO accession"),"function":("ME:0000494","Function","function"),"rgi_category":("ME:0000496","RGI Model Match Category","RGI model match category"),"description":("ME:0000202","Description","description"),"bit":("ME:0000499","Bit Score","bit score"),"identity":("ME:0000429","Sequence Identity","sequence identity"),"length_ratio":("ME:0000504","Sequence Length Ratio","sequence length ratio"),"presence":("ME:0000144","Presence","presence"),"method":("ME:0000007","Method","method"),"version":("ME:0000491","Version","version"),"link":("ME:0000203","Link","link"),"dvt":("ME:0000293","Data Variables Type","data variables type"),"context":("ME:0000001","Context","context"),"basepair":("ME:0000400","Base Pairs","base pairs"),"percent":("UO:0000187","percent","percent"),"bitunit":("UO:0000232","bit","bit")}


def term(k): ref,name,canon=T[k]; return {"term_name":name,"oterm_ref":ref,"oterm_name":canon}
def prop(k,scalar,value): return {"value_type":term(k),"value":{"scalar_type":scalar,{"string":"string_value","oterm_ref":"oterm_ref"}[scalar]:value}}
def vals(k,scalar,data,unit=None,context=None):
 f={"string":"string_values","int":"int_values","float":"float_values","boolean":"boolean_values","object_ref":"object_refs","oterm_ref":"oterm_refs"}[scalar]; payload={"scalar_type":scalar,f:data}
 if scalar in {"object_ref","oterm_ref"}: payload["string_values"]=list(data)
 out={"value_type":term(k),"values":payload}
 if unit: out["value_units"]=term(unit)
 if context: out["value_context"]=context
 return out
def read(p):
 with p.open(encoding="utf-8",newline="") as h:return list(csv.DictReader(h,delimiter="\t"))
def write(p,fields,rows):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open("w",encoding="utf-8",newline="") as h:w=csv.DictWriter(h,fieldnames=fields,delimiter="\t",lineterminator="\n");w.writeheader();w.writerows(rows)
def digest(p):
 d=hashlib.sha256()
 with p.open("rb") as h:
  for b in iter(lambda:h.read(1024*1024),b""):d.update(b)
 return d.hexdigest()
def number(raw,field,path,integer=False):
 if raw in {"","n/a","N/A"}:return None
 try:v=float(raw)
 except ValueError as e:raise AssertionError(f"Invalid {field} in {path}: {raw!r}") from e
 if integer:
  if not v.is_integer():raise AssertionError(f"Noninteger {field} in {path}: {raw!r}")
  return int(v)
 return v
def oids(path):return {line[4:].strip() for line in path.read_text().splitlines() if line.startswith("id: ")}
def checker(js,ck):
 entries=[JAVA_CLASSES,*JARS]
 with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as tmp:
  r=subprocess.run(["javac","-cp",os.pathsep.join(map(str,entries)),"-d",tmp,str(CHECK)],cwd=ROOT,capture_output=True,text=True)
  if r.returncode:raise RuntimeError(r.stdout+r.stderr)
  r=subprocess.run(["java","-Xmx4g","-cp",os.pathsep.join([tmp,*map(str,entries)]),"gov.lbl.enigma.app.CheckGenericProduction",str(js)],cwd=ROOT,capture_output=True,text=True)
 ck.parent.mkdir(parents=True,exist_ok=True);ck.write_text(r.stdout+r.stderr)
 if r.returncode:raise AssertionError(f"CheckGeneric failed: {ck}")
 return "passed"


def build(a):
 inv=read(a.inventory);genomes={r["name"]:r for r in read(a.genome_tsv)};strains={r["name"] for r in read(a.strain_tsv)};aro_ids=oids(a.aro)
 selected=sorted((r for r in inv if r.get("rgi_native_txt")=="1"),key=lambda r:r["genome_name"]); records=[];manifest=[];zero=0
 for source_row in selected:
  g,s=source_row["genome_name"],source_row["strain_name"]
  if g not in genomes or s not in strains or genomes[g].get("strain_id")!=s:raise AssertionError(f"RGI genome mismatch: {g}")
  paths=sorted(Path(source_row["annotation_version_path"]).glob("rgi/*-rgi.txt"))
  if len(paths)!=1:raise AssertionError(f"Expected one RGI native table for {g}")
  path=paths[0]
  with path.open(encoding="utf-8",newline="") as h:reader=csv.DictReader(h,delimiter="\t");rows=list(reader);fields=reader.fieldnames
  if fields!=HEADERS:raise AssertionError(f"RGI schema drift: {path}")
  if not rows:
   zero+=1;records.append({"genome_name":g,"source_record_index":None,"orf_id":None,"contig":None,"start":None,"stop":None,"orientation":None,"aro_accession":None,"best_hit":None,"model_match_category":None,"model_type":None,"drug_class":None,"resistance_mechanism":None,"amr_gene_family":None,"model_id":None,"note":None,"pass_bitscore":None,"best_hit_bitscore":None,"sequence_identity_percent":None,"reference_sequence_length_percent":None,"presence":0,"placeholder":1})
  for i,r in enumerate(rows,1):
   start=number(r["Start"],"Start",path,True);stop=number(r["Stop"],"Stop",path,True)
   if start is None or stop is None or start<0 or stop<start:raise AssertionError(f"Invalid RGI coordinates in {path}: {start},{stop}")
   aro="ARO:"+r["ARO"].strip()
   if aro not in aro_ids:raise AssertionError(f"RGI ARO absent from pinned 3.2.5: {aro}")
   identity=number(r["Best_Identities"],"Best_Identities",path);length=number(r["Percentage Length of Reference Sequence"],"Percentage Length",path)
   if identity is None or not 0<=identity<=100 or length is None or length<0:raise AssertionError(f"Invalid RGI percentage: {path}")
   records.append({"genome_name":g,"source_record_index":i,"orf_id":r["ORF_ID"],"contig":r["Contig"],"start":start,"stop":stop,"orientation":r["Orientation"],"aro_accession":aro,"best_hit":r["Best_Hit_ARO"],"model_match_category":r["Cut_Off"],"model_type":r["Model_type"],"drug_class":r["Drug Class"],"resistance_mechanism":r["Resistance Mechanism"],"amr_gene_family":r["AMR Gene Family"],"model_id":r["Model_ID"],"note":None if r["Note"] in {"","n/a"} else r["Note"],"pass_bitscore":number(r["Pass_Bitscore"],"Pass_Bitscore",path),"best_hit_bitscore":number(r["Best_Hit_Bitscore"],"Best_Hit_Bitscore",path),"sequence_identity_percent":identity,"reference_sequence_length_percent":length,"presence":1,"placeholder":0})
  manifest.append({"genome_name":g,"strain_name":s,"source_path":str(path),"source_modified_date":source_file_date(path),"file_size_bytes":path.stat().st_size,"sha256":digest(path),"source_rows":len(rows),"generation_status":"completed_with_hits" if rows else "completed_zero_hits"})
 if len(selected)!=3047:raise AssertionError(f"Unexpected RGI genomes: {len(selected)}")
 c=lambda text:[prop("comment","string",text)]; n=len(records)
 doc={"name":"rgi_card_resistance_determinants_aro_3_2_5_20260924.ndarray","description":f"RGI antimicrobial-resistance determinant calls for {len(selected):,} ENIGMA isolate genomes, including explicit zero-hit placeholders","data_type":term("data"),"array_context":[prop("dvt","oterm_ref",T["data"][0]),prop("method","string","RGI"),prop("version","string","6.0.1"),prop("link","string","https://genomics.lbl.gov/enigma-data/genome_processing/"),prop("comment","string","Generated by Resistance Gene Identifier (RGI) 6.0.1. ARO 3.2.5 is pinned because it resolves all directly emitted accessions/model IDs.")],"n_dimensions":1,
 "dim_context":[{"data_type":term("gene"),"size":n,"typed_values":[vals("genome_id","object_ref",[r["genome_name"] for r in records]),vals("comment","string",[r["orf_id"] for r in records],context=c("RGI source ORF_ID; not asserted as a CORAL Gene foreign key")),vals("contig","string",[r["contig"] for r in records]),vals("start","int",[r["start"] for r in records],"basepair",c("Native RGI 1-based inclusive coding-sequence coordinate")),vals("stop","int",[r["stop"] for r in records],"basepair",c("Native RGI 1-based inclusive coding-sequence coordinate")),vals("category","string",[r["orientation"] for r in records],context=c("RGI source Orientation")),vals("aro","oterm_ref",[r["aro_accession"] for r in records]),vals("function","string",[r["best_hit"] for r in records],context=c("RGI source Best_Hit_ARO label")),vals("rgi_category","string",[r["model_match_category"] for r in records]),vals("category","string",[r["model_type"] for r in records],context=c("RGI source Model_type")),vals("category","string",[r["drug_class"] for r in records],context=c("RGI source Drug Class")),vals("category","string",[r["resistance_mechanism"] for r in records],context=c("RGI source Resistance Mechanism")),vals("category","string",[r["amr_gene_family"] for r in records],context=c("RGI source AMR Gene Family")),vals("category","string",[r["model_id"] for r in records],context=c("RGI source Model_ID; identifier retained as string")),vals("description","string",[r["note"] for r in records],context=c("RGI source Note"))]}],
 "typed_values":[vals("bit","float",[r["pass_bitscore"] for r in records],"bitunit",c("RGI source Pass_Bitscore")),vals("bit","float",[r["best_hit_bitscore"] for r in records],"bitunit",c("RGI source Best_Hit_Bitscore")),vals("identity","float",[r["sequence_identity_percent"] for r in records],"percent"),vals("length_ratio","float",[r["reference_sequence_length_percent"] for r in records],"percent",c("RGI Percentage Length of Reference Sequence; values may exceed 100 percent when a predicted sequence is longer than its reference")),vals("presence","boolean",[r["presence"] for r in records],context=c("False only for a completed zero-hit placeholder record"))]}
 out=a.output_dir;norm=out/"normalized/rgi_resistance_determinants.tsv";mani=out/"manifests/rgi_source_manifest.tsv";schema=out/"schemas/rgi_resistance_determinants.schema.json";js=out/"json/rgi_card_resistance_determinants_aro_3_2_5_20260924.json";ck=out/"check"/f"{js.name}.check";report=out/"validation/rgi_build_report.json";protocol=out/"static/Protocol_rgi_20260924.tsv";process=out/"process/process_rgi_phenotype_prediction_20260924.tsv"
 write(norm,list(records[0]),records);write(mani,list(manifest[0]),manifest);schema.parent.mkdir(parents=True,exist_ok=True);schema.write_text(json.dumps({"brick_name":doc["name"],"data_type":{"id":"DA:0000076"},"shape":[n],"dimension":"prediction record","genome_foreign_key":"Genome.name","direct_ontology_foreign_key":"ARO accession -> sys_oterm.id / CORAL loaded ARO 3.2.5","coordinates":"native RGI 1-based inclusive coding-sequence coordinates retained exactly; start <= stop","measured_variables":["Pass_Bitscore","Best_Hit_Bitscore","Best_Identities","Percentage Length of Reference Sequence","presence"],"zero_hit_rule":"one placeholder per completed zero-hit genome"},indent=2)+"\n");js.parent.mkdir(parents=True,exist_ok=True);js.write_text(json.dumps(doc,separators=(",",":"),allow_nan=False)+"\n")
 pname="rgi-6.0.1-native-table-aro-3.2.5";write(protocol,["name","description","link"],[{"name":pname,"description":"Resistance Gene Identifier (RGI) 6.0.1 native resistance predictions with ARO 3.2.5. Exact per-genome command template from genome_processing/scripts/run_rgi.pl: `conda run --prefix /auto/sahara/namib/home/gtl/enigma-data-repository/genome_processing/local_apps/rgi/conda/rgi rgi main -i {genome_dir}/{strain}_contigs.fasta -o {genome_dir}/rgi/{strain}-rgi`. Braces denote per-genome substitutions made by the runner; no additional rgi main options are supplied. Perfect and Strict categories and native scores are preserved.","link":"https://card.mcmaster.ca/"}]);date_start,date_end=source_file_date_range(Path(r["source_path"]) for r in manifest);write(process,["process","person","campaign","protocol","date_start","date_end","input_objects","output_objects"],[{"process":"Computation <PROCESS:0000036>","person":PROCESS_PERSON,"campaign":PROCESS_CAMPAIGN,"protocol":pname,"date_start":date_start,"date_end":date_end,"input_objects":", ".join(f"Genome: {r['genome_name']}" for r in selected),"output_objects":f"Generic: {doc['name']}"}])
 checked="skipped" if a.skip_checkgeneric else checker(js,ck);result={"generated_utc":datetime.now(timezone.utc).isoformat(),"status":"built","genomes":len(selected),"source_hit_rows":sum(not r["placeholder"] for r in records),"zero_hit_genomes":zero,"brick_records":n,"model_match_categories":dict(sorted(Counter(r["model_match_category"] for r in records if not r["placeholder"]).items())),"distinct_aro_accessions":len({r["aro_accession"] for r in records if r["aro_accession"]}),"reference_sequence_length_percent_range":[min(r["reference_sequence_length_percent"] for r in records if r["reference_sequence_length_percent"] is not None),max(r["reference_sequence_length_percent"] for r in records if r["reference_sequence_length_percent"] is not None)],"checkgeneric":checked,"review_required":[]};report.parent.mkdir(parents=True,exist_ok=True);report.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");return result


def args():
 p=argparse.ArgumentParser();p.add_argument("--inventory",type=Path,default=INVENTORY);p.add_argument("--genome-tsv",type=Path,default=STATIC/"Genome.tsv");p.add_argument("--strain-tsv",type=Path,default=STATIC/"Strain.tsv");p.add_argument("--aro",type=Path,default=ARO);p.add_argument("--output-dir",type=Path,default=OUTPUT);p.add_argument("--skip-checkgeneric",action="store_true");return p.parse_args()
if __name__=="__main__":print(json.dumps(build(args()),indent=2,sort_keys=True))
