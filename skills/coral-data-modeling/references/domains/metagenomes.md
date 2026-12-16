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
  manifest.tsv                            the area's record (section 4)
  manifest-<yymmdd>.tsv                   dated read-only snapshots of the manifest
  scripts/                                the area's scripts and each batch's registration script (section 5)
  <sample>/                               a Sample that is its own source
    reads/<technology>/
      <library>_R1.fastq.gz, <library>_R2.fastq.gz          raw reads, one pair per library
      <library>_R1_reads_count.txt, ...                     read and base counts, one beside each reads file
      <library>_clean_paired.fastq.gz                       processed reads (cleaned or trimmed), interleaved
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
    gene calls (version 1), named for the caller as for isolates: <source>.mag1_RAST.gff,
    _RAST_proteins.faa, _RAST_genes.fna (or _Prodigal...); then the same script outputs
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
- All reads files are gzipped. Processed reads (an originator's cleaned reads,
  KBase-trimmed reads, a merged library that was assembled) are kept beside the
  raw reads when they were the actual input of an assembly or a binning, named
  `<library>_clean_paired.fastq.gz` as in the isolate area; their manifest row
  names the raw files they came from.
- **Two hosts.** niya (`niya.qb3.berkeley.edu:/auto/sahara/namib/home/gtl/enigma-data-repository`)
  is the master; dipa (`/data/edr`) is the working copy where new batches are
  written and then pushed to niya. The sync between them is a plain copy with
  no deletion: it never carries a move, rename or removal. Any restructure is
  therefore applied on both hosts with the same script and plan before the
  next sync, and a file is never overwritten on niya unless it is known to be
  broken (for example an empty file from a failed copy).
- **Lakehouse copy of the files.** The EDR on dipa is mirrored to BERDL object
  storage by `/data/edr/sync_berdl.sh` (see the `sync-coral-to-berdl` skill,
  "The EDR file mirror is a separate sync"). CORAL links written as
  `https://genomics.lbl.gov/enigma-data/<area>/...` become
  `enigma-data-repository/<area>/...` in the Lakehouse tables and resolve
  there once that mirror has run. So new files reach three places: dipa (where
  they are written), niya (pushed from dipa) and the Lakehouse (mirrored from
  dipa).
- **Withdrawn data.** `shotgun_metagenomics_withdrawn/` mirrors the area: a
  withdrawn file keeps its full relative path (`<sample>/[<source>/]reads/...`)
  and the withdrawn manifest has the same six columns, with the original row
  followed by a `WITHDRAWN` row naming who withdrew it and the file's path.
  `scripts/withdraw.pl <name>` does this for reads.
- **Layout as applied 2026-12-15**: 64 Sample folders; 20 water samples nested
  into 25 source folders (15 with one fraction, 5 with two); 36 sediment and 8
  filter-fraction Samples with no extra level.

## 4. Manifest

Same six columns as now (ID, Date, Data Type, File Name, Method, Inputs).

| Data Type | One row per | File Name | Inputs |
| --- | --- | --- | --- |
| Reads | read file | as now | as now |
| Assembly | assembly; MAG assembly | the contigs file | the reads or assemblies used; for a MAG, the bin's contigs file and "refined" or "promoted" |
| Bin | bin | the bin's contigs file | the assembly's contigs file |
| Genome | MAG genome version | the gene-call file | the MAG's contigs file |

- No columns are added. ID is the sample (the top-level folder, a CORAL Sample
  name); the source is the second component of File Name where there is one.
  Date is when the object was made, not when it was copied.
- A dated snapshot `manifest-<yymmdd>.tsv` (read-only) is taken in the area and
  in its withdrawn area after every batch or reorganisation, on each host. A
  script that changes the manifest first copies it to such a snapshot or to
  `manifest-<yymmdd>-before-<what>.tsv`.
- Manifest rows are appended only when every file of the batch is in place.
- Method is the registration script that placed the file. Tools and settings
  belong in the CORAL protocol.
- Inputs carry the lineage (what each file was made from), so the inputs and
  outputs of every CORAL process in the chain can be generated from the
  manifest. Who did the step, when, and by what protocol are not in the
  manifest; the registration script for a batch supplies them. All bins that
  share an assembly and a bin-set name were made by one Binning process.
  Data from KBase is cited as `KBase: <workspace>/<object>/<version>`, as for
  isolates.

## 5. Scripts

In the area's `scripts/`. `run_all_mg.pl` is the hourly driver (cron on niya,
at half past the hour; it skips a run while the previous one is going and logs
to `scripts/run_all_mg.log`). It runs the scripts below in order; each does
only what is missing and follows the manifest, so none depends on the folder
depth.

| Script | Does | Status |
| --- | --- | --- |
| `count_reads.pl` | `<reads>_reads_count.txt` (read_count, total_bases) beside every reads file in the manifest | in `run_all_mg.pl` |
| `assembly_stats.pl` | contig count, total length, N50 per assembly | to write |
| `check_bin_set.pl` | every binned contig is in the assembly and in one bin only; writes `bins.tsv` and per-bin sizes | done at registration; standalone script to write |
| `check_mag.pl` | compares a MAG with the bin it claims to come from: identical (promoted), changed (refined), or no shared sequence (wrong bin) | done at registration; standalone script to write |
| `check_manifest.pl` | files exist, primary files are listed, names fit the convention, Inputs resolve | to write |
| bin and MAG quality | CheckM2 and GTDB-Tk on bins and MAGs, forked from the isolate scripts (which are driven by `Genome` manifest rows and take file names from the manifest ID, so they do not run here unchanged); run once per bin set as a batch | to write |
| isolate coverage | maps each source's raw reads to the isolate genomes; must pool all raw libraries of a source folder and write `<source>_isolate_genomes.cov` (the existing pipeline, `genome_processing/local_apps/find_environmental`, groups by manifest ID and uses one read pair) | to change before its next run |
| `withdraw.pl` | moves a withdrawn reads file to the withdrawn area and records it | exists (reads only) |

One registration script per batch brought in is the manifest's Method for its
rows (`scripts/register_<who>_<year>_<what>.py`); a copy of the package it
used is kept beside it. A registration script never overwrites, writes to a
temporary name and renames when the file is complete and checked, and can be
re-run. The builder in the repository reads the same package to write the
CORAL records and processes.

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
