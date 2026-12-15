import pickle,re,collections,csv,os
D=pickle.load(open("kb_inv.pkl","rb"))
E="/mnt/net/dipa.jmcnet/data/edr/shotgun_metagenomics"
lib2path={}
for r in csv.DictReader(open(E+"/manifest.tsv"),delimiter="\t"):
    m=re.match(r"(.*)_R1\.fastq\.gz$",os.path.basename(r["File Name"]))
    if m: lib2path[m.group(1)]=r["File Name"].split("/reads/")[0]
def edrlib(kb):
    n=re.sub(r"\.reads$","",kb)
    for c in (n, n.replace("-R1-","-Rep1-").replace("-R2-","-Rep2-"), re.sub(r"-R([A-Z0-9]+)-",r"-Rep\1-",n), re.sub(r"-R([A-Z0-9]+)-(\d{4})",r"-Rep\1-\2",n)):
        if c in lib2path: return c
    return None
rows=[]; unmatched=set(); trim=collections.Counter(); tot=collections.Counter()
for w,r in D.items():
    byid={f"{w}/{o[0]}/{o[4]}":o for o in r["objects"]}; P=r["prov"]
    def raws(name,seen=None):
        seen=seen or set()
        if name in seen: return set()
        seen.add(name); p=P.get(name,{})
        ins=[byid[i][1] for i in p.get("inputs",[]) if i in byid and byid[i][2] in("PairedEndLibrary","SingleEndLibrary","ReadsSet")]
        if not ins: return {name}
        s=set()
        for i in ins: s|=raws(i,seen)
        return s
    for o in r["objects"]:
        if o[2]=="Assembly" and P.get(o[1],{}).get("method")=="run_metaSPAdes":
            rl=sorted(raws(o[1])); folders=set(); 
            for x in rl:
                e=edrlib(x)
                if e: folders.add(lib2path[e])
                else: unmatched.add((w,x))
            das=[n for n,b in r["bins"].items() if "DASTool" in n and byid.get(b["assembly_ref"],(0,""))[1]==o[1]]
            hq=[n for n,b in r["bins"].items() if "HQ" in n and byid.get(b["assembly_ref"],(0,""))[1]==o[1]]
            nd=len(r["bins"][das[0]]["bins"]) if das else 0; nh=len(r["bins"][hq[0]]["bins"]) if hq else 0
            # trimmed paired inputs of the assembly and of the binners
            used=set(byid[i][1] for i in P[o[1]]["inputs"] if i in byid)
            for n,b in r["bins"].items(): pass
            for q in r["objects"]:
                if q[2]=="BinnedContigs" and any(byid.get(i,(0,""))[1]==o[1] for i in P.get(q[1],{}).get("inputs",[])):
                    used|={byid[i][1] for i in P[q[1]]["inputs"] if i in byid and "trim" in byid[i][1]}
            rows.append([w,o[1],o[3],o[5].get("N Contigs"),o[5].get("Size"),rl,sorted(folders),nd,nh,sorted(used),das[:1],hq[:1]])
# source naming
def src(folders):
    fs=sorted(folders)
    if len(fs)==1: return fs[0].split("/")[-1], fs[0]
    samples={f.split("/")[0] for f in fs}
    if len(samples)==1: s=samples.pop(); return s, s
    return "POOL?"+"+".join(sorted(samples)), "?"
bysrc=collections.defaultdict(list)
for x in rows: x.append(src(x[6])); bysrc[x[-1][0]].append(x)
out=[]
for s,L in sorted(bysrc.items()):
    L.sort(key=lambda x:(x[2],x[1])); mag=0
    for i,x in enumerate(L,1):
        out.append((s,f"{s}.a{i}",x[-1][1],x[0],x[1],x[2],x[3],x[4],len(x[5]),x[7],x[8],f"mag{mag+1}..mag{mag+x[8]}" if x[8] else "",len(x[9])))
        mag+=x[8]; tot["asm"]+=1; tot["das"]+=x[7]; tot["hq"]+=x[8]; tot["bp"]+=int(x[4] or 0); tot["trimsets"]+=len(x[9])
w=csv.writer(open("kb_plan.tsv","w"),delimiter="\t",lineterminator="\n"); w.writerow("source assembly edr_folder kbase_ws kbase_object date n_contigs bases n_raw_libraries das_tool_bins hq_bins mags n_trimmed_read_sets_used".split()); w.writerows(out)
print(dict(tot)); print("unmatched KBase raw libraries:",len(unmatched),sorted(unmatched)[:12])
for o in out: print(o[1].ljust(30),str(o[3]),o[4][:62].ljust(62),o[5],str(o[6]).rjust(6),"das",str(o[9]).rjust(3),"hq",str(o[10]).rjust(2),o[11])
