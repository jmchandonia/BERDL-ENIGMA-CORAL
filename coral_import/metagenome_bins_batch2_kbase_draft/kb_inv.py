import json,re,collections,requests,sys,pickle,os
tok=[l.split("=",1)[1].strip().strip(chr(34)).strip(chr(39)) for l in open("/scratch/jmc/BERDL-ENIGMA-CORAL/.env") if l.startswith("KBASE_AUTH_TOKEN=")][0]
def ws(m,p):
    j=requests.post("https://kbase.us/services/ws",headers={"Authorization":tok},json={"method":"Workspace."+m,"version":"1.1","id":"1","params":[p]},timeout=900).json()
    if "error" in j: raise RuntimeError(j["error"].get("message","")[:300])
    return j["result"][0]
WS=[106152,106666,106693,106649,106652,106654,106655,106656,106658,106662,106663,106664,106786,106788,106789]
out={}
for w in WS:
    objs=ws("list_objects",{"ids":[w],"includeMetadata":1})
    info={f"{o[6]}/{o[0]}/{o[4]}":o for o in objs}
    byname={o[1]:o for o in objs}
    rec={"objects":[(o[0],o[1],o[2].split("-")[0].split(".")[-1],o[3][:10],o[4],o[10] or {}) for o in objs],"prov":{},"bins":{}}
    need=[o for o in objs if o[2].split("-")[0].split(".")[-1] in ("Assembly","BinnedContigs","PairedEndLibrary","SingleEndLibrary","ReadsSet","Genome","AssemblySet")]
    for i in range(0,len(need),40):
        chunk=need[i:i+40]
        res=ws("get_objects2",{"objects":[{"ref":f"{o[6]}/{o[0]}/{o[4]}"} for o in chunk],"no_data":1})["data"]
        for o,r in zip(chunk,res):
            p=r["provenance"][0] if r["provenance"] else {}
            rec["prov"][o[1]]={"service":p.get("service"),"method":p.get("method"),"ver":p.get("service_ver"),"params":(p.get("method_params") or [None])[0] if isinstance(p.get("method_params"),list) else p.get("method_params"),"inputs":p.get("resolved_ws_objects") or [],"refs":r.get("refs") or [],"desc":p.get("description")}
    for o in objs:
        if o[2].startswith("KBaseMetagenomes.BinnedContigs") and re.search(r"DASTool|HQ",o[1]):
            d=ws("get_objects2",{"objects":[{"ref":f"{o[6]}/{o[0]}/{o[4]}"}]})["data"][0]["data"]
            rec["bins"][o[1]]={"assembly_ref":d.get("assembly_ref"),"bins":[(b["bid"],b.get("n_contigs"),b.get("sum_contig_len"),b.get("gc"),b.get("cov"),sorted(b["contigs"].keys())) for b in d["bins"]]}
    out[w]=rec; print(w,len(objs),len(rec["bins"]),flush=True)
pickle.dump(out,open("kb_inv.pkl","wb"))
