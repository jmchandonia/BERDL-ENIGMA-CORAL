#!/usr/bin/env python3
"""Draft: provenance for the Arkin-lab metagenome reads of the 2017 core pilot (KBase narrative 48549).

CORAL holds 134 such Reads with no producing process, and the 2017 groundwater samples have no Community. This
builds, for review: a Community for each sequenced filter fraction of each groundwater aliquot, the Filter process
from its Sample, and one Shotgun Sequencing process per read set (Community -> Reads). Sediment read sets attach
to the existing Community named for their Sample.

Evidence: Lauren Lui's sheet "Arkin Metagenomics Data Description and Locations" (extraction, library preparation,
sequencing instrument and dates); the campaign's measurement list (5 L onto a 0.2 um filter with the flow-through
captured on a 0.1 um filter for the Zhou/Fields aliquot; 2 L unfiltered to the Arkin lab); the EDR table
metadata_arkin_2018.tsv for which aliquot each library came from (confirmed by the user 2026-12-15).
usage: build_metagenome_read_provenance.py [<date>]
"""
import csv, collections, re, shutil, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills/coral-data-modeling/scripts"))
import coral_build_lib as cb
csv.field_size_limit(1 << 30)
DATE = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%Y%m%d")
PKG = REPO / "coral_import" / f"metagenome_read_provenance_{DATE}"
ALIQUOT = {("FW106", "Fields"): "FW106-04-05-17-11", ("FW106", "Arkin"): "FW106-04-05-17-2",
           ("FW115-24", "Fields"): "FW115-24-04-05-17-11", ("FW115-24", "Arkin"): "FW115-24-04-05-17-2",
           ("GW271", "Fields"): "GW271-03-29-17-5", ("GW271", "Arkin"): "GW271-03-29-17-2"}
PORE = {"F01": "0.1", "F02": "0.2"}
WATER_SEQ_DATE = "2018-07-27"          # the sheet's sequencing date for every water-filter library


def main():
    exp = cb.coral_export_dir()
    load = lambda t: list(csv.DictReader((exp / f"{t}.tsv").open(), delimiter="\t"))
    reads = sorted(r["name"] for r in load("Reads") if "/48549/" in r["link"])
    samples = {s["name"]: s for s in load("Sample")}; comms = {c["name"] for c in load("Community")}
    produced = set()
    for p in load("Process"):
        produced |= set(re.findall(r"Reads\d+", p["output_objects"]))
    orphan = {r["name"] for r in load("Reads") if "/48549/" in r["link"] and r["id"] not in produced}
    assert orphan == set(reads), "some of these reads already have a producing process"
    ont = cb.Ontology(); ctype = ont.name[ont.curie("ME:0000326")]
    new_comm, filters, seq, left, rows = {}, [], [], [], []
    for n in reads:
        m = re.match(r"(FW106|FW115-24|GW271)-(\d{4}-\d{2}-\d{2})-(F0[12])-(?:R\w+-)?(Fields|Arkin)-DNA\d+\.reads$", n)
        s = re.match(r"(EB\d+-\d\d-\d\d|FWB306-\d\d)-R\w+(?:-DNA\d+)?-(\d{4}-\d{2}-\d{2})\.reads$", n)
        if m:
            well, sampled, frac, lab = m.groups(); sample = ALIQUOT[(well, lab)]; comm = f"{sample}-{frac}"
            assert sample in samples
            if comm not in new_comm:
                where = ("filtered on site; this aliquot's DNA was extracted by the Fields lab" if lab == "Fields"
                         else "shipped unfiltered and filtered at LBNL; DNA extracted by the Arkin lab")
                extra = " This fraction is what passed the 0.2 um filter of the same water and was captured on a 0.1 um filter." if frac == "F01" else ""
                new_comm[comm] = {"name": comm, "community_type": f"{ctype} <ME:0000326>", "sample": sample,
                                  "description": f"Cells of groundwater sample {sample} collected on a {PORE[frac]} um filter ({where}).{extra} Core pilot water-filter metagenomes."}
                filters.append(dict(process="Filter", person="Hazen Lab" if lab == "Fields" else "Arkin Lab", campaign="Core Pilot",
                                    protocol=f"{PORE[frac]} micron filter",
                                    # filtered on site on the sampling day; the aliquots filtered later at LBNL have no recorded date (user, 2026-12-17)
                                    date_start=samples[sample]["date"] if lab == "Fields" else "", date_end=samples[sample]["date"] if lab == "Fields" else "",
                                    input_objects=[f"Sample: {sample}"], output_objects=[f"Community: {comm}"]))
            date, prot, camp = WATER_SEQ_DATE, "lui-2018-powersoil-nextera-flex-hiseq4000", "Core Pilot"
        elif s:
            comm, date = s.groups(); assert comm in comms and comm in samples, comm
            prot = "lui-2018-powersoil-nextera-flex-hiseq2500" if date == "2018-06-05" else "lui-2018-powersoil-nextera-flex-hiseq4000"
            camp = "ENIGMA:0000016" if comm.startswith("FWB306") else "Core Pilot"
        else:
            left.append(n); continue
        seq.append(dict(process="Shotgun Sequencing", person="Arkin Lab", campaign=camp, protocol=prot, date_start=date, date_end=date,
                        input_objects=[f"Community: {comm}"], output_objects=[f"Reads: {n}"]))
        rows.append((n, comm, "new" if comm in new_comm else "existing", date, prot))
    assert not set(new_comm) & comms
    prot = [
        {"name": "lui-2018-powersoil-nextera-flex-hiseq4000", "description": "Arkin lab shotgun metagenomes of the 2017 core pilot (Lauren Lui, 2018): DNA extracted with the MoBio PowerSoil kit (sediment: about 5 g per extraction; water: from the filter), libraries prepared with Illumina Nextera Flex, sequenced 2 x 150 bp on an Illumina HiSeq 4000 at the Vincent J. Coates Genomics Sequencing Laboratory. For the water filters the extraction was done by the lab named in the read set (Fields or Arkin) and the input DNA amount is in the read set's name (DNA10, DNA50: nanograms)."},
        {"name": "lui-2018-powersoil-nextera-flex-hiseq2500", "description": "As lui-2018-powersoil-nextera-flex-hiseq4000, for the technical-replicate test run of 2018-06-05: sequenced 2 x 150 bp on an Illumina HiSeq 2500 at the Vincent J. Coates Genomics Sequencing Laboratory; the input DNA amount (9 to 200 ng) is in the read set's name."},
    ]
    if PKG.exists(): shutil.rmtree(PKG)
    pkg = cb.Package(PKG, ont)
    pkg.write_static(f"Protocol_metagenome_sequencing_{DATE}.tsv", ["name", "description"], prot)
    pkg.write_static(f"Community_core_pilot_water_filters_{DATE}.tsv", ["name", "community_type", "sample", "description"], list(new_comm.values()))
    pkg.write_process(f"process_filter_core_pilot_water_{DATE}.tsv", filters)
    pkg.write_process(f"process_shotgun_sequencing_core_pilot_{DATE}.tsv", seq)
    c = collections.Counter(r[2] for r in rows)
    readme = f"""# Provenance for the Arkin-lab core-pilot metagenome reads ({DATE}): DRAFT FOR REVIEW

CORAL has 134 Reads from KBase narrative 48549 with no producing process. This package links {len(rows)} of them
to a Community by a Shotgun Sequencing process, creating the {len(new_comm)} groundwater filter Communities that
did not exist. Nothing has been loaded.

| | Count |
| --- | --- |
| New Communities (groundwater aliquot + filter fraction) | {len(new_comm)} |
| Filter processes (Sample -> Community) | {len(filters)} |
| Shotgun Sequencing processes (Community -> Reads) | {len(seq)} ({c['new']} onto new Communities, {c['existing']} onto existing sediment Communities) |
| Protocols | {len(prot)} |
| Read sets left without provenance (controls and blanks) | {len(left)}: {', '.join(left)} |

`reads_to_community.tsv` lists every read set with its Community, date and protocol.

## Choices made (1 to 3 confirmed by the user 2026-12-17)

1. Person on the Filter processes: Hazen Lab for the aliquots filtered on site, Arkin Lab for the aliquots shipped
   unfiltered. The records do not say who filtered. The on-site Filter processes carry the sampling date; the three
   LBNL ones have no date, because when that water was filtered is not recorded.
2. Person on the sequencing processes: Arkin Lab (as the isolate sequencing processes do), not Lauren Lui.
3. The eight read sets of the 2018-06-05 technical-replicate test run are included, because the Reads are already
   in CORAL; they can be left unlinked instead.
4. FW115-24 sampling date: 2017-04-05. CORAL has eleven FW115-24 samples of that date and no sample of any well
   dated 2017-04-10, so the 4/10/2017 in most FW115-24 rows of Lauren Lui's sheet is taken as an error there (one of
   her FW115-24 rows also says 4/5); checked with the user 2026-12-17. No new samples are needed.
5. Replicate extractions of one sediment sample all attach to the one Community named for the sample.
"""
    pkg.finish(import_lines=[f"toolx.update_core('Protocol_metagenome_sequencing_{DATE}.tsv', 'Protocol')",
                             f"toolx.update_core('Community_core_pilot_water_filters_{DATE}.tsv', 'Community')",
                             f"toolx.upload_process('Filter', 'process_filter_core_pilot_water_{DATE}.tsv')",
                             f"toolx.upload_process('Shotgun Sequencing', 'process_shotgun_sequencing_core_pilot_{DATE}.tsv')"], readme=readme)
    with (PKG / "reads_to_community.tsv").open("w", newline="") as h:
        w = csv.writer(h, delimiter="\t", lineterminator="\n"); w.writerow(["reads", "community", "community_status", "sequencing_date", "protocol"]); w.writerows(rows)
    print(readme.split("`reads_to_community.tsv`")[0])
    for k, v in new_comm.items(): print("  ", k, "<-", v["sample"], samples[v["sample"]]["date"])


if __name__ == "__main__":
    main()
