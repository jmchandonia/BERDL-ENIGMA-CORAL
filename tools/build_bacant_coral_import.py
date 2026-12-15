#!/usr/bin/env python3
"""Build the BacAnt confirmed/possible AMR prediction-record brick."""

from __future__ import annotations
import argparse,csv,hashlib,json,os,re,subprocess,tempfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from phenotype_process_metadata import PROCESS_CAMPAIGN, PROCESS_PERSON, source_file_date, source_file_date_range
ROOT=Path(__file__).resolve().parents[1];INVENTORY=ROOT/"phenotype_predictions/edr_annotation_version_inventory.tsv";STATIC=ROOT/"sync-coral-to-berdl/exports/phenotype-preflight-20260924/coral_export/static_tsv";OUTPUT=ROOT/"coral_import/phenotype_predictions_20260924";CATEGORY_MAP=ROOT/"phenotype_predictions/bacant_resdb_prediction_category_map.tsv";RESDB_FASTA=Path("/scratch/jmc/enigma-data-repository/genome_processing/local_apps/bacant/conda/bacant/BacAnt/ResDB/Res.fasta");JC=Path("/h/jmc/src/java/classes");CS=ROOT/"tools/java/gov/lbl/enigma/app/CheckGenericProduction.java";J=[Path("/h/jmc/.m2/repository")/p for p in ("com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar","com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar","com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar","com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar","org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar")]
FIELDS=["file","sequence","start","end","strand","gene","coverage","coverage_map","gaps","percent_coverage","percent_identity","database","accession","product_resistance"]
T={"data":("DA:0000076","Microbial Phenotype Prediction","Microbial Phenotype Prediction"),"gene":("ME:0000059","Gene","gene"),"genome":("ME:0000246","Genome ID","genome ID"),"comment":("ME:0000011","Comment","comment"),"contig":("ME:0000240","Contig","contig"),"start":("ME:0000242","Sequence Start","sequence start"),"stop":("ME:0000243","Sequence Stop","sequence stop"),"length":("ME:0000244","Sequence Length","sequence length"),"strand":("ME:0000186","Strand","strand"),"forward":("ME:0000187","Forward","forward"),"reverse":("ME:0000188","Reverse Complement","reverse complement"),"category":("ME:0000013","Category","category"),"bacant":("ME:0000497","BacAnt Antimicrobial Resistance Prediction Category","BacAnt antimicrobial resistance prediction category"),"description":("ME:0000202","Description","description"),"count":("ME:0000126","Count","count"),"identity":("ME:0000429","Sequence Identity","sequence identity"),"complete":("ME:0000498","Completeness","completeness"),"presence":("ME:0000144","Presence","presence"),"method":("ME:0000007","Method","method"),"database":("ME:0000435","Database","database"),"version":("ME:0000491","Version","version"),"link":("ME:0000203","Link","link"),"dvt":("ME:0000293","Data Variables Type","data variables type"),"bp":("ME:0000400","Base Pairs","base pairs"),"percent":("UO:0000187","percent","percent"),"countunit":("UO:0000189","count unit","count unit")}
def term(k):a,b,c=T[k];return {"term_name":b,"oterm_ref":a,"oterm_name":c}
def prop(k,s,v):return {"value_type":term(k),"value":{"scalar_type":s,{"string":"string_value","oterm_ref":"oterm_ref"}[s]:v}}
def vals(k,s,d,u=None,c=None):
 f={"string":"string_values","int":"int_values","float":"float_values","boolean":"boolean_values","object_ref":"object_refs"}[s];p={"scalar_type":s,f:d};p.update({"string_values":list(d)} if s=="object_ref" else {});o={"value_type":term(k),"values":p};o.update({"value_units":term(u)} if u else {});o.update({"value_context":c} if c else {});return o
def oterm_vals(k,refs,source_labels,c=None):
 o={"value_type":term(k),"values":{"scalar_type":"oterm_ref","oterm_refs":refs,"string_values":source_labels}};o.update({"value_context":c} if c else {});return o
def read(p):
 with p.open(encoding="utf-8",newline="") as h:return list(csv.DictReader(h,delimiter="\t"))
def write(p,f,r):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open("w",encoding="utf-8",newline="") as h:w=csv.DictWriter(h,fieldnames=f,delimiter="\t",lineterminator="\n");w.writeheader();w.writerows(r)
def digest(p):
 d=hashlib.sha256()
 with p.open("rb") as h:
  for b in iter(lambda:h.read(1048576),b""):d.update(b)
 return d.hexdigest()
def read_resdb_headers(p):
 headers={}
 with p.open(encoding="utf-8",errors="strict") as h:
  for line in h:
   if not line.startswith(">"):continue
   parts=line[1:].rstrip("\r\n").split("~~~",3)
   if len(parts)!=4:raise AssertionError(f"Malformed BacAnt ResDB FASTA header: {line!r}")
   database,gene,accession,label=parts
   if database!="ncbi":raise AssertionError(f"Unexpected BacAnt ResDB header database: {database!r}")
   key=(gene,accession)
   if key in headers and headers[key]!=label:raise AssertionError(f"Conflicting BacAnt ResDB headers for {key}")
   headers[key]=label
 return headers
def read_category_map(p):
 rows=read(p);expected={"source_category","prediction_category","normalization_note"}
 if not rows or set(rows[0])!=expected:raise AssertionError(f"Unexpected BacAnt category-map schema: {p}")
 if len({r["source_category"] for r in rows})!=len(rows):raise AssertionError("Duplicate BacAnt source category")
 if len({r["prediction_category"] for r in rows})!=len(rows):raise AssertionError("Duplicate normalized BacAnt prediction category")
 if any(r["source_category"]!=r["source_category"].upper() or r["prediction_category"]!=r["prediction_category"].lower() for r in rows):raise AssertionError("BacAnt category-map case normalization is inconsistent")
 return sorted(rows,key=lambda r:len(r["source_category"]),reverse=True)
def recover_category(label,source_token,crosswalk):
 if label.startswith(" "):
  if source_token:raise AssertionError(f"BacAnt emitted category {source_token!r} for an uncategorized ResDB header {label!r}")
  return None,None,label.strip()
 matches=[r for r in crosswalk if label==r["source_category"] or label.startswith(r["source_category"]+" ")]
 if not matches:raise AssertionError(f"No reviewed BacAnt category mapping for ResDB header {label!r}")
 source=matches[0]["source_category"]
 if source_token!=source.split()[0]:raise AssertionError(f"BacAnt truncated category {source_token!r} does not match recovered category {source!r}")
 return source,matches[0]["prediction_category"],label[len(source):].strip()
def parse(p):
 lines=p.read_text(encoding="utf-8",errors="strict").splitlines()
 if not lines or re.split(r"\s+",lines[0].strip())!=["#FILE","SEQUENCE","START","END","STRAND","GENE","COVERAGE","COVERAGE_MAP","GAPS","%COVERAGE","%IDENTITY","DATABASE","ACCESSION","PRODUCT","RESISTANCE"]:raise AssertionError(f"BacAnt schema drift: {p}")
 out=[]
 for line in lines[1:]:
  if not line.strip():continue
  parts=re.split(r"\s+",line.strip(),maxsplit=13)
  if len(parts)==13:parts.append("")
  if len(parts)!=14:raise AssertionError(f"Malformed BacAnt row in {p}: {line!r}")
  out.append(dict(zip(FIELDS,parts)))
 return out
def check(js,ck):
 e=[JC,*J]
 with tempfile.TemporaryDirectory(prefix="checkgeneric-production-") as t:
  r=subprocess.run(["javac","-cp",os.pathsep.join(map(str,e)),"-d",t,str(CS)],cwd=ROOT,capture_output=True,text=True)
  if r.returncode:raise RuntimeError(r.stdout+r.stderr)
  r=subprocess.run(["java","-Xmx4g","-cp",os.pathsep.join([t,*map(str,e)]),"gov.lbl.enigma.app.CheckGenericProduction",str(js)],cwd=ROOT,capture_output=True,text=True)
 ck.parent.mkdir(parents=True,exist_ok=True);ck.write_text(r.stdout+r.stderr)
 if r.returncode:raise AssertionError(f"CheckGeneric failed: {ck}")
 return "passed"
def build(a):
 inv=read(a.inventory);gs={r["name"]:r for r in read(a.genome_tsv)};ss={r["name"] for r in read(a.strain_tsv)};sel=sorted((r for r in inv if r.get("bacant_predictions")=="1"),key=lambda r:r["genome_name"]);records=[];manifest=[];zero=0;resdb_headers=read_resdb_headers(a.resdb_fasta);category_map=read_category_map(a.category_map);reference_mappings={}
 for sr in sel:
  g,s=sr["genome_name"],sr["strain_name"]
  if g not in gs or s not in ss or gs[g].get("strain_id")!=s:raise AssertionError(f"BacAnt genome mismatch: {g}")
  paths=[Path(sr["annotation_version_path"])/"bacant/AMR.tsv",Path(sr["annotation_version_path"])/"bacant/AMR.possible.tsv"]
  if not all(p.is_file() for p in paths):raise AssertionError(f"Incomplete BacAnt AMR source: {g}")
  total=0
  for p,call in zip(paths,["confirmed","possible"]):
   rows=parse(p);total+=len(rows);manifest.append({"genome_name":g,"strain_name":s,"call_category":call,"source_path":str(p),"source_modified_date":source_file_date(p),"file_size_bytes":p.stat().st_size,"sha256":digest(p),"source_rows":len(rows)})
   for i,r in enumerate(rows,1):
    start,end=int(r["start"]),int(r["end"]);gaps=int(r["gaps"]);pc=float(r["percent_coverage"]);pi=float(r["percent_identity"])
    if start<0 or end<start or gaps<0 or not 0<=pc<=100 or not 0<=pi<=100:raise AssertionError(f"Invalid BacAnt numeric value: {p}")
    coverage_match=re.fullmatch(r"(\d+)-(\d+)/(\d+)",r["coverage"])
    if coverage_match is None:raise AssertionError(f"Malformed BacAnt COVERAGE in {p}: {r['coverage']!r}")
    reference_start,reference_stop,reference_length=map(int,coverage_match.groups())
    if not 1<=reference_start<=reference_stop<=reference_length:raise AssertionError(f"Invalid BacAnt reference interval in {p}: {r['coverage']!r}")
    if r["coverage_map"]!=".":raise AssertionError(f"Unexpected populated BacAnt COVERAGE_MAP in {p}: {r['coverage_map']!r}")
    if r["database"]!="ResDB":raise AssertionError(f"Unexpected BacAnt source DATABASE in {p}: {r['database']!r}")
    strand_ref={"plus":T["forward"][0],"minus":T["reverse"][0]}.get(r["strand"])
    if strand_ref is None:raise AssertionError(f"Unexpected BacAnt STRAND in {p}: {r['strand']!r}")
    key=(r["gene"],r["accession"])
    if key not in resdb_headers:raise AssertionError(f"BacAnt result does not resolve to installed ResDB FASTA: {key}")
    source_category,prediction_category,product_description=recover_category(resdb_headers[key],r["product_resistance"],category_map)
    reference_mappings[key]={"gene":r["gene"],"accession":r["accession"],"resdb_header_label":resdb_headers[key],"recovered_source_category":source_category,"prediction_category":prediction_category,"resdb_product_description":product_description}
    records.append({"genome_name":g,"call_category":call,"source_file":p.name,"source_record_index":i,"contig":r["sequence"],"start":start,"stop":end,"strand":r["strand"],"strand_ref":strand_ref,"gene":r["gene"],"coverage":r["coverage"],"reference_start":reference_start,"reference_stop":reference_stop,"reference_length":reference_length,"database":r["database"],"accession":r["accession"],"prediction_category":prediction_category,"gaps":gaps,"percent_coverage":pc,"percent_identity":pi,"presence":1,"placeholder":0})
  if total==0:
   zero+=1;records.append({"genome_name":g,"call_category":None,"source_file":None,"source_record_index":None,"contig":None,"start":None,"stop":None,"strand":None,"strand_ref":None,"gene":None,"coverage":None,"reference_start":None,"reference_stop":None,"reference_length":None,"database":"ResDB","accession":None,"prediction_category":None,"gaps":None,"percent_coverage":None,"percent_identity":None,"presence":0,"placeholder":1})
 if len(sel)!=3047:raise AssertionError(f"Unexpected BacAnt genome count: {len(sel)}")
 c=lambda x:[prop("comment","string",x)]
 n=len(records)
 doc={
  "name":"bacant_amr_predictions_20260924.ndarray",
  "description":f"BacAnt confirmed and possible ResDB sequence matches with resistance, stress-response, and virulence annotations for {len(sel):,} ENIGMA isolate genomes, including explicit zero-hit placeholders",
  "data_type":term("data"),
  "array_context":[
   prop("dvt","oterm_ref",T["data"][0]),
   prop("method","string","BacAnt"),
   prop("version","string","3.4.0"),
   prop("database","string","ResDB"),
   prop("link","string","https://genomics.lbl.gov/enigma-data/genome_processing/"),
   prop("comment","string","Generated by BacAnt 3.4.0 from AMR.tsv and AMR.possible.tsv. Despite the source filenames, ResDB includes antimicrobial-resistance, stress-response, and virulence references. Confirmed and possible calls remain distinct, and mobile-element tables are excluded."),
  ],
  "n_dimensions":1,
  "dim_context":[{
   "data_type":term("gene"),
   "size":n,
   "typed_values":[
    vals("genome","object_ref",[r["genome_name"] for r in records]),
    vals("bacant","string",[r["call_category"] for r in records]),
    vals("contig","string",[r["contig"] for r in records]),
    vals("start","int",[r["start"] for r in records],"bp",c("BacAnt query-genome interval; source START coordinate")),
    vals("stop","int",[r["stop"] for r in records],"bp",c("BacAnt query-genome interval; source END coordinate")),
    oterm_vals("strand",[r["strand_ref"] for r in records],[r["strand"] for r in records],c("BacAnt source STRAND mapped from plus/minus")),
    vals("description","string",[r["gene"] for r in records],c=c("BacAnt ResDB reference gene name; not asserted as a CORAL Gene foreign key")),
    vals("description","string",[r["accession"] for r in records],c=c("BacAnt ResDB reference nucleotide accession; retained as a source string and not asserted as an ARO term")),
    vals("category","string",[r["prediction_category"] for r in records],c=c("Predicted phenotype category associated with the BacAnt ResDB sequence match. For antimicrobial, biocide, and metal entries, the value normally names the compound or compound class to which resistance is predicted; efflux names a resistance mechanism; and intimin labels name the predicted virulence subtype. Labels were recovered from full ResDB FASTA headers, lowercased, expanded where the BacAnt BLAST parser had truncated words at whitespace, and corrected for reviewed spelling errors. Null means the ResDB header supplied no category.")),
    vals("start","int",[r["reference_start"] for r in records],"bp",c("Inclusive alignment start on the BacAnt ResDB reference sequence; parsed from source COVERAGE")),
    vals("stop","int",[r["reference_stop"] for r in records],"bp",c("Inclusive alignment stop on the BacAnt ResDB reference sequence; parsed from source COVERAGE")),
    vals("length","int",[r["reference_length"] for r in records],"bp",c("Length of the BacAnt ResDB reference sequence; parsed from source COVERAGE")),
   ],
  }],
  "typed_values":[
   vals("count","int",[r["gaps"] for r in records],"countunit",c("BacAnt source GAPS")),
   vals("complete","float",[r["percent_coverage"] for r in records],"percent",c("BacAnt source %COVERAGE")),
   vals("identity","float",[r["percent_identity"] for r in records],"percent"),
   vals("presence","boolean",[r["presence"] for r in records],c=c("False only for a completed zero-hit placeholder record")),
  ],
 }
 out=a.output_dir;norm=out/"normalized/bacant_amr_predictions.tsv";mani=out/"manifests/bacant_source_manifest.tsv";schema=out/"schemas/bacant_amr_predictions.schema.json";js=out/"json/bacant_amr_predictions_20260924.json";ck=out/"check"/f"{js.name}.check";report=out/"validation/bacant_build_report.json";protocol=out/"static/Protocol_bacant_20260924.tsv";process=out/"process/process_bacant_phenotype_prediction_20260924.tsv";category_mapping_output=out/"mappings/bacant_resdb_prediction_category_map.tsv";reference_mapping_output=out/"mappings/bacant_resdb_reference_category_recovery.tsv";write(norm,list(records[0]),records);write(mani,list(manifest[0]),manifest);write(category_mapping_output,["source_category","prediction_category","normalization_note"],category_map);reference_mapping_rows=[reference_mappings[k] for k in sorted(reference_mappings)];write(reference_mapping_output,list(reference_mapping_rows[0]),reference_mapping_rows);schema.parent.mkdir(parents=True,exist_ok=True);schema.write_text(json.dumps({"brick_name":doc["name"],"data_type":{"id":"DA:0000076","name":"Microbial Phenotype Prediction"},"shape":[n],"dimension":"BacAnt resistance, stress-response, or virulence prediction record","genome_foreign_key":"Genome.name","query_coordinates":"source START/END retained as nonnegative start<=end base-pair coordinates","reference_coordinates":"source COVERAGE split into inclusive ResDB reference-sequence start, stop, and total length","strand_mapping":{"plus":"forward <ME:0000187>","minus":"reverse complement <ME:0000188>"},"array_database":"ResDB","prediction_category":"full ResDB category recovered by exact reference gene/accession lookup against the installed Res.fasta; normalized to lowercase, intimin subtypes expanded, and reviewed source spelling errors corrected","category_mapping":"mappings/bacant_resdb_prediction_category_map.tsv","category_recovery_audit":"mappings/bacant_resdb_reference_category_recovery.tsv","dropped_source_fields":{"COVERAGE_MAP":"all values are the dot sentinel"},"data_variables":["gaps count","percent coverage","percent identity","presence"],"zero_hit_rule":"one placeholder per completed genome with no confirmed or possible AMR-table rows","excluded":"transposon, replicon, and integron outputs"},indent=2)+"\n");js.parent.mkdir(parents=True,exist_ok=True);js.write_text(json.dumps(doc,separators=(",",":"),allow_nan=False)+"\n");pn="bacant-3.4.0-edr-amr-tables";write(protocol,["name","description","link"],[{"name":pn,"description":"BacAnt 3.4.0 AMR.tsv and AMR.possible.tsv capture only. Exact per-genome command template from genome_processing/scripts/run_bacant.pl: `conda run --prefix /auto/sahara/namib/home/gtl/enigma-data-repository/genome_processing//local_apps/bacant/conda/bacant bacant -n {genome_dir}/{strain}_contigs.fasta -o {genome_dir}/bacant/`. Braces denote per-genome substitutions made by the runner. Confirmed and possible calls remain distinct; mobile-element tables are excluded. The import repairs BacAnt's whitespace-truncated PRODUCT RESISTANCE field by joining each result's reference gene and accession to the exact installed ResDB FASTA header; the reviewed category crosswalk is shipped with the import package.","link":"https://github.com/xthua/bacant"}]);date_start,date_end=source_file_date_range(Path(r["source_path"]) for r in manifest);write(process,["process","person","campaign","protocol","date_start","date_end","input_objects","output_objects"],[{"process":"Computation <PROCESS:0000036>","person":PROCESS_PERSON,"campaign":PROCESS_CAMPAIGN,"protocol":pn,"date_start":date_start,"date_end":date_end,"input_objects":", ".join(f"Genome: {r['genome_name']}" for r in sel),"output_objects":f"Generic: {doc['name']}"}]);checked="skipped" if a.skip_checkgeneric else check(js,ck);prediction_categories=[r["prediction_category"] for r in records if r["prediction_category"] is not None];result={"generated_utc":datetime.now(timezone.utc).isoformat(),"status":"built","genomes":len(sel),"source_hit_rows":sum(not r["placeholder"] for r in records),"zero_hit_genomes":zero,"brick_records":n,"call_categories":dict(sorted(Counter(r["call_category"] for r in records if not r["placeholder"]).items())),"databases":dict(sorted(Counter(r["database"] for r in records if not r["placeholder"]).items())),"coverage_map_non_null_rows":0,"coverage_rows_parsed":sum(not r["placeholder"] for r in records),"resdb_fasta_path":str(a.resdb_fasta),"resdb_fasta_sha256":digest(a.resdb_fasta),"resdb_reference_pairs_used":len(reference_mapping_rows),"resdb_reference_pairs_unresolved":0,"reviewed_source_categories":len(category_map),"category_normalization":"full ResDB category recovery followed by reviewed human-readable normalization","populated_prediction_category_rows":len(prediction_categories),"null_source_category_hit_rows":sum(not r["placeholder"] and r["prediction_category"] is None for r in records),"distinct_prediction_categories":len(set(prediction_categories)),"corrected_prediction_category_counts":{label:prediction_categories.count(label) for label in ["fusidic acid","gentamicin/tobramycin","intimin type alpha","intimin type kappa","intimin type theta","quaternary ammonium","unknown beta-lactam"]},"checkgeneric":checked,"review_required":[]};report.parent.mkdir(parents=True,exist_ok=True);report.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");return result
def args():
 p=argparse.ArgumentParser();p.add_argument("--inventory",type=Path,default=INVENTORY);p.add_argument("--genome-tsv",type=Path,default=STATIC/"Genome.tsv");p.add_argument("--strain-tsv",type=Path,default=STATIC/"Strain.tsv");p.add_argument("--resdb-fasta",type=Path,default=RESDB_FASTA);p.add_argument("--category-map",type=Path,default=CATEGORY_MAP);p.add_argument("--output-dir",type=Path,default=OUTPUT);p.add_argument("--skip-checkgeneric",action="store_true");return p.parse_args()
if __name__=="__main__":print(json.dumps(build(args()),indent=2,sort_keys=True))
