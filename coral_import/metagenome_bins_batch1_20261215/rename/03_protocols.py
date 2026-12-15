# Replace three placeholder protocol descriptions in place. CHANGES CORAL. Run with run_long.py after approval.
# A description is written only if the record still holds its placeholder text.
from coral.dataprovider import DataProvider
from coral import toolx
from coral import services
import json
services._init_services()
A = services.arango_service
EDITS = json.loads('{"nielsen-2019-reads": "Read cleaning by Torben Nielsen before assembly (January 2019): raw paired reads to one interleaved file <name>_clean.fastq. The tools and settings were not recorded with the delivered data; for the later FW303 assembly the input file name indicates BFC error correction. The cleaned reads are kept in the EDR beside the raw reads because they are the actual input of the assembly and of the read mapping used for binning.", "nielsen-2019-assembly": "Metagenome assembly by Torben Nielsen (January 2019): metaSPAdes 3.12.0, k = 21, 33, 55, 77, 99, 127, from the interleaved cleaned reads of one library. Contigs are named <set>_contig_<n>. Genes were called on the whole assembly with Prodigal and searched against Pfam and Rfam; cleaned reads were mapped back to give per-contig coverage. Those files are kept beside the contigs in the EDR.", "nielsen-2019-binning": "Binning by Torben Nielsen (15-17 January 2019): MetaBAT2 2.12.1 with default settings (minContig 2500, maxP 95, minS 60, maxEdges 200), coverage from jgi_summarize_bam_contig_depths (minimum contig length 1,000, minimum depth 1) on the mapping of the cleaned reads to the assembly. Bins were assessed with CheckM and classified with GTDB-Tk 0.1.6; those results are kept with the bin set in the EDR."}')
before = A.find("FOR p IN SDT_Protocol FILTER p.name IN @n RETURN p", {"n": list(EDITS)})
bad = [p["name"] for p in before if not (p.get("description") or "").startswith("This is a placeholder")]
if len(before) != len(EDITS) or bad: raise RuntimeError("preflight failed: found %d of %d, not placeholders: %r" % (len(before), len(EDITS), bad))
json.dump(before, open("/home/coral/prod/data_import/data/metagenome_bins_batch1_protocols_before_20261215.json", "w"), indent=1, sort_keys=True)
for name, new in EDITS.items():
    r = A.find("FOR p IN SDT_Protocol FILTER p.name == @n AND STARTS_WITH(p.description, 'This is a placeholder') UPDATE p WITH { description: @d } IN SDT_Protocol RETURN NEW.name", {"n": name, "d": new})
    if r != [name]: raise RuntimeError("update failed at " + name)
    print("updated", name)
for p in A.find("FOR p IN SDT_Protocol FILTER p.name IN @n SORT p.name RETURN [p.id, p.name, p.description]", {"n": list(EDITS)}): print(p[0], p[1], "|", p[2][:90])
