# Correct read counts in place. CHANGES CORAL. Run with run_long.py after approval.
# A count is written only if the record has the expected name and the expected old count.
from coral.dataprovider import DataProvider
from coral import toolx
from coral import services
import json
services._init_services()
A = services.arango_service
PLAN = json.loads('[["Reads0002580", "DP16D-06-17-14_clean_paired.fastq.gz", 27810763, 214908690, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002581", "FW021-06-16-14_clean_paired.fastq.gz", 20449048, 204124864, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002582", "FW104-67-11-14-12_clean_paired.fastq.gz", 19558216, 183884426, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002585", "FW106-06-09-14_clean_paired.fastq.gz", 18676914, 166936798, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002583", "FW106-06-10-15-0.2-deep_clean_paired.fastq.gz", 23407680, 293006360, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002584", "FW106-06-10-15-10-deep_clean_paired.fastq.gz", 45201989, 543240450, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002586", "FW215-06-09-14_clean_paired.fastq.gz", 187919968, 187919968, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002587", "FW300-05-07-14_clean_paired.fastq.gz", 41672890, 304227536, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002590", "FW301-05-07-14_clean_paired.fastq.gz", 29419869, 186851054, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002588", "FW301-06-10-15-0.2-deep_clean_paired.fastq.gz", 47431512, 371461196, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002589", "FW301-06-10-15-10-deep_clean_paired.fastq.gz", 43237046, 340044180, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002591", "FW305-05-07-14_clean_paired.fastq.gz", 156040550, 156040550, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002592", "FW602-26-06-10-14_clean_paired.fastq.gz", 18798012, 170304858, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002593", "GW199-42-1-28-13_clean_paired.fastq.gz", 23868284, 200054972, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002594", "GW715-65-2-12-13_clean_paired.fastq.gz", 34336477, 247869838, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002595", "GW928-54-2-11-13_clean_paired.fastq.gz", 15465822, 148651396, "recounted from the EDR file (scripts/count_reads.pl, 2026-12-16)"], ["Reads0002427", "FW602-26-06-10-14", 178885738, 174103250, "sum of the R1 and R2 counts of the EDR files (2 x 87,051,625); the old value was FW305-05-07-14\'s"]]')
docs = {d["_key"]: d for d in A.find("FOR d IN SDT_Reads FILTER d._key IN @k RETURN d", {"k": [p[0] for p in PLAN]})}
bad = [(p[0], docs.get(p[0], {}).get("name"), docs.get(p[0], {}).get("read_count")) for p in PLAN if p[0] not in docs or docs[p[0]]["name"] != p[1] or str(docs[p[0]]["read_count"]) != str(p[2])]
if bad: raise RuntimeError("preflight failed, nothing written: %r" % bad[:5])
json.dump(docs, open("/home/coral/prod/data_import/data/metagenome_bins_batch1_reads_before_counts_20261216.json", "w"), indent=1, sort_keys=True)
kind = type(next(iter(docs.values()))["read_count"])
n = 0
for k, name, old, new, basis in PLAN:
    if old == new: print("unchanged", k, name, old); continue
    r = A.find("FOR d IN SDT_Reads FILTER d._key == @k AND d.name == @n AND TO_STRING(d.read_count) == @o UPDATE d WITH { read_count: @v } IN SDT_Reads RETURN NEW.read_count", {"k": k, "n": name, "o": str(old), "v": kind(new)})
    if [str(x) for x in r] != [str(new)]: raise RuntimeError("update failed at %s: %r (changed so far %d)" % (k, r, n))
    n += 1; print("corrected", k, name, old, "->", new)
print("changed", n, "of", len(PLAN))
