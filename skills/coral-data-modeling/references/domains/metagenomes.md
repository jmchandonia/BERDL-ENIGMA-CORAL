# Metagenome Assemblies, Bins and MAGs: Naming and Modelling Convention

Agreed by John-Marc Chandonia with Lauren Lui and Alexey Kazakov (2026-12-09)
and refined with John-Marc on 2026-12-11. This file is the convention. What has
been done so far, how existing data map onto it, and what is still open are in
the repository at `docs/metagenome_modeling_status.md`.

## 1. Object chain

```
Location -> Sample -> Community -> Reads -> Reads        already modelled; unchanged
                                              |
                                           Assembly      = contigs
                                              |
                                             Bin         = one or more of that assembly's contigs
                                              |  refine bin / promote bin
                                           Assembly      = "MAG"
                                              |
                                            Genome       = assembly with gene calls
```

- Location through Reads (raw reads, then processed reads) already exist in
  the EDR and keep their names and layout.
- An **assembly** is a set of contigs. It is made from reads, or from other
  assemblies (for example Flye's subassembly mode merging two assemblies).
- A **bin** is a subset of one assembly's contigs.
- A **MAG** is an assembly made from a bin, by one of two processes:
  - **Refine Bin**: assumed to change the contigs (reassembly, circularising,
    trimming, removing contamination);
  - **Promote Bin**: the bin's contigs are taken unchanged.
- **Not every bin is a MAG.** Promotion is a deliberate decision by the person
  responsible for the bin set that a bin is good enough. Low-quality or short
  bins are never promoted and are not called MAGs in ENIGMA, even though some
  outside conventions call every bin a MAG. An owner's quality tag is such a
  decision: bins they marked high quality (HQ) are MAGs, bins marked medium
  quality (MQ) are not. Where no decision is recorded, nothing is promoted
  until the owner is asked.
- In CORAL an assembly plus gene calls is a **genome**. A MAG with gene calls
  is a genome, versioned like isolate genomes.
- Gene calls on a whole metagenome assembly are kept as files beside the
  assembly; they are not registered as a genome.
## 2. Names

| Object | Name | Example |
| --- | --- | --- |
| Assembly | `<source>.a<n>` | `FW106-06-09-14-F02.a1` |
| Bin set | `<source>.a<n>.bset<m>` | `FW106-06-09-14-F02.a1.bset1` |
| Bin | `<source>.a<n>.bset<m>.bin<k>` | `FW106-06-09-14-F02.a1.bset1.bin11` |
| MAG (assembly) | `<source>.mag<j>` | `FW106-06-09-14-F02.mag1` |
| MAG genome | `<source>.mag<j>.<v>` | `FW106-06-09-14-F02.mag1.1` |

### The source

`<source>` is a compact name with no spaces for what was sequenced. It is a
sample-like name, never a sequencing-library code (not `AA_WF_A-C-Q`, not
`HL1M-N`).

- **A sample with size fractions** (water collected on filters): the sample
  name plus the fraction, `<sample>-F<pore>`. The fraction is part of the name
  whenever the assembly used one fraction only, including when only one
  fraction of that sample was ever sequenced.
  - The fraction code is the lab's filter code, the same one used in sample
    names (`domains/enigma.md`): `F01` = 0.1 um, `F02` = 0.2 um, `F8` = 8 um,
    `F10` = 10 um. There is no formula; a new filter size needs a code agreed
    and added to that list.
- **A fraction that is itself a Sample** (the 2024 filter samples, whose
  sample names already end in the filter code, such as `20240529-EFP01-F01`):
  the sample name as it is. The fraction is never added twice. Whether a
  fraction is a Sample or a Community of a Sample differs between campaigns;
  the source name is the same either way.
- **Fractions pooled in one assembly**: the sample name alone. `X-F02` pooled
  with `X-F10` is `X`.
- **A sample with no fractions** (sediment): the sample name.
- **Replicate libraries of one community** pooled together are simply that
  community; replicate, DNA amount and sequencing date are not in the name.
- **Enrichments**: an assembly of one enrichment sample is named for that
  sample; a pool of a campaign's enrichments is named for the campaign
  (`SSOM6SED`); a pool by condition adds the one or two conditions that define
  it (`SSOM6SED-NLDM`, `SSOM6SED-SGW`). If no short meaningful name exists,
  discuss it; do not invent a code.
- What exactly was pooled is recorded in the process inputs, not in the name.

### The numbers

- **`a<n>`**: assemblies of one source, numbered 1, 2, 3 in the order they are
  registered; within one batch, by library date and then library name, so the
  order is reproducible. A different assembler, parameter set, read subset,
  library, or a length-filtered version of another assembly each get a number.
- **`bset<m>`**: bin sets of one assembly, in order. Re-binning the same
  contigs (another tool, another minimum contig length) is a new bin set, not
  a new assembly. A filtered subset of an existing bin set (for example "high
  quality bins") is not a bin set; it is a promotion list.
- **`bin<k>`**: the number the binning tool gave the bin, without padding
  (`Bin.001`, `Bin_1`, `bin.1` are all `bin1`). If the tool's labels are not
  numbers, number them in the tool's listing order and keep the label as an
  attribute. Bin numbers are unique only within a bin set.
- **`mag<j>`**: MAGs of one source, numbered in the order they are promoted.
  The name does not carry the assembly, bin set or bin; that lineage is the
  Refine Bin or Promote Bin process.
- **`.<v>`**: gene-call version of the MAG, from 1, as for isolate genomes
  (`<strain>.1`, `<strain>.2`).

Earlier names (`FW106_bin_11`, `FW602_bin_15_finished`, a tool's `bin.11`,
library codes) and public accessions are kept as searchable attributes.

## 3. Files in the EDR

The area has one folder per CORAL Sample; every top-level folder name is a
Sample name. Where one Sample was split into filter fractions that are not
Samples themselves, each source (sample + fraction) has its own folder beneath
it, holding that fraction's reads, assemblies and isolate-coverage file. A
Sample that is its own source has no extra level: sediment, and a filter
fraction that CORAL records as a Sample.

```
shotgun_metagenomics/
  <sample>/                               a Sample that is its own source
    reads/<technology>/
    assembliesAndAnnotations/
    <sample>_isolate_genomes.cov
  <sample>/                               a Sample split into fractions
    <source>/                             one per fraction sequenced, even when only one was
      reads/<technology>/
      assembliesAndAnnotations/
      <source>_isolate_genomes.cov
    assembliesAndAnnotations/             only for an assembly that pools the sample's fractions
  <pool name>/                            an assembly pooling several samples: its own folder, no reads
    assembliesAndAnnotations/
enrichments/<campaign>/assembliesAndAnnotations/     one folder per campaign, many sources inside

Inside every assembliesAndAnnotations/:

  <source>.a1/
    <source>.a1_contigs.fasta
    whole-assembly gene calls and per-contig coverage, where they exist (files only)
    <source>.a1.bset1/
      <source>.a1.bset1.bins.tsv               generated index: bin, contig
      original/                                what the originator delivered (logs, CheckM,
                                               GTDB-Tk, anvi'o databases and summaries)
      <source>.a1.bset1.bin11/
        <source>.a1.bset1.bin11_contigs.fasta
        checkm2/, gtdbtk/, summaries           written by the area's scripts, as for genomes
  <source>.mag1.1/
    <source>.mag1_contigs.fasta
    gene calls (version 1), then the same script outputs
  <source>.mag1.2/                             a later gene-call version of the same MAG:
                                               gene calls only; the contigs file is in .mag1.1
```

- Where a campaign recorded each filter fraction as its own Sample (the 2024
  filter samples, `20240529-L8-SZ2-F8`), that Sample is the top-level folder
  and is its own source. It is not grouped under the same-day sample without
  the suffix, which is a different Sample (a sibling aliquot), not a parent.
- A water sample with one fraction sequenced is still nested
  (`FW106-06-09-14/FW106-06-09-14-F02/`), so a second fraction never forces a
  move.
- All raw libraries in one source folder are the same community and are pooled
  by anything that maps or counts per source (isolate coverage in particular).
- A Community in CORAL corresponds to one source and is named for it; results
  per source (such as isolate coverage) link to that Community.
- Every bin has its own folder and contigs file, as raw bins are stored
  everywhere else (one FASTA per bin from MetaBAT2, a folder per bin from
  anvi'o) and as the genome scripts expect. `bins.tsv` is a generated index
  that supplies CORAL's contig lists.
- Read mappings (BAM files) and assembler intermediates are not stored.
- A pooled source has no `reads/` of its own; its reads are named in the
  manifest.
- New files are written on dipa (`/data/edr`) and synced to niya, never
  overwriting a file changed on niya.

## 4. Manifest

Same six columns as now (ID, Date, Data Type, File Name, Method, Inputs).

| Data Type | One row per | File Name | Inputs |
| --- | --- | --- | --- |
| Reads | read file | as now | as now |
| Assembly | assembly; MAG assembly | the contigs file | the reads or assemblies used; for a MAG, the bin's contigs file and "refined" or "promoted" |
| Bin | bin | the bin's contigs file | the assembly's contigs file |
| Genome | MAG genome version | the gene-call file | the MAG's contigs file |

- ID is the sample (the top-level folder); the source is the second component
  of File Name where there is one. Date is when the object was made, not when
  it was copied.
- Method is the registration script that placed the file. Tools and settings
  belong in the CORAL protocol.
- Inputs carry the lineage (what each file was made from), so the inputs and
  outputs of every CORAL process in the chain can be generated from the
  manifest. Who did the step, when, and by what protocol are not in the
  manifest; the registration script for a batch supplies them. All bins that
  share an assembly and a bin-set name were made by one Binning process.
  Data from KBase is cited as `KBase: <workspace>/<object>/<version>`, as for
  isolates.

## 5. Helper scripts

In each area's `scripts/`, run in order by that area's `run_all.sh`, each
doing only what is missing:

| Script | Does |
| --- | --- |
| `count_reads.pl` | read count beside each read file (exists) |
| `assembly_stats.pl` | contig count, total length, N50 per assembly |
| `check_bin_set.pl` | every binned contig is in the assembly and in one bin only; writes `bins.tsv` and per-bin sizes |
| `check_mag.pl` | compares a MAG with the bin it claims to come from: identical (promoted), changed (refined), or no shared sequence (wrong bin) |
| `check_manifest.pl` | files exist, primary files are listed, names fit the convention, Inputs resolve |
| genome scripts | gene and contig counts, CheckM2, GTDB-Tk and the rest of the isolate set, run on bins and MAGs. CheckM2 and GTDB-Tk are run once per bin set as a batch and the results split into the bin folders |
| `withdraw.pl` | moves withdrawn data to the `_withdrawn` area (exists) |

Separate from these: one registration script per batch brought in (it is the
manifest's Method), and the builder in this repository that reads the manifest
and writes the CORAL records and processes.

Bin quality and taxonomy are always rerun with the same tools and versions as
for genomes, so they are comparable across bin sets; the originator's results
are kept under `original/`.

## 6. CORAL and the Lakehouse

| From | Process | To | Notes |
| --- | --- | --- | --- |
| Reads or Assemblies | Metagenome Assembly | Assembly `<source>.a<n>` | no strain; link is the EDR contigs file |
| Assembly | Binning | Bins of one bin set | one process per bin set; Bin = name, assembly, contig list |
| Bin | Refine Bin | Assembly `<source>.mag<j>` | contigs may differ |
| Bin | Promote Bin *(new process type)* | Assembly `<source>.mag<j>` | contigs identical |
| Assembly (MAG) | Genome Annotation | Genome `<source>.mag<j>.<v>` | one per gene-call version |

- There is no bin-set object type. A bin set is the name component, the EDR
  folder, and the Binning process (person, date, protocol with tool and
  parameters).
- Bin quality and taxonomy go in bricks with a bin dimension.
- A process's person is whoever did that step.
- Each filter fraction sequenced is a Community of its Sample; reads are
  produced from the Community by a sequencing process.
- Lakehouse: no new tables. Rows of `sdt_assembly`, `sdt_bin`, `sdt_genome`;
  the chain through `sys_process_input` and `sys_process_output`. Names are
  the join keys, and the systematic names make lineage readable: a bin's name
  begins with its assembly's name, a MAG genome's with its MAG's.

## 7. Data from KBase

- A KBase "BinnedContigs" object is a bin set, unless it is a filtered subset
  of another (then it is a promotion list).
- KBase stores an extracted bin as an "Assembly". Register it as a bin. It is a
  MAG only where the owner selected it (an "HQ" set); "MQ" bins are not MAGs.
- An annotated extracted bin that is a MAG becomes `<source>.mag<j>.1`.
- Several per-library assemblies of one sample are `.a1`, `.a2` ... of that
  source.
- A length-filtered assembly (for example contigs >= 2,000 bp) is its own
  assembly; where the unfiltered one is held, it is derived from it.
- "AnnotatedMetagenomeAssembly" objects are whole-assembly gene calls: files.

## 8. Cases not yet decided

Do not improvise these; raise them with the user when they first occur.

- A MAG made by merging several bins (several Bin inputs to one Refine Bin).
- A MAG whose source bin is not held.
- Refining an existing MAG again (a new MAG number, or a new version).
- A co-assembly across samples that is not an enrichment campaign.
- A filter size with no code yet.
