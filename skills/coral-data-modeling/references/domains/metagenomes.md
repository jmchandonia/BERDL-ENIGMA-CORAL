# Metagenome Assemblies, Bins and MAGs: Naming and Modelling Convention

Status: names and object chain agreed by John-Marc Chandonia with Lauren Lui
and Alexey Kazakov (whiteboard, 2026-12-09; clarified 2026-12-11). The file
layout, manifest rows and CORAL/Lakehouse details below are a **proposal** by
this document and are marked as such. Nothing has been renamed or moved yet.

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

- Location through Reads (raw reads, then processed reads) already exist in the
  EDR and in CORAL and keep their names and layout.
- An **assembly** is a set of contigs.
- A **bin** is a subset of one assembly's contigs. It has no sequence of its
  own; it is defined by its parent assembly and a list of contig names.
- A **MAG** is an assembly made from a bin, by one of two processes:
  - **Refine Bin**: assumed to change the contigs (reassembly, circularising,
    trimming, removing contamination);
  - **Promote Bin**: the bin's contigs are taken unchanged.
- **Not every bin is a MAG.** Bins that are too incomplete, contaminated or
  short are never promoted and are not called MAGs in ENIGMA, even though some
  outside conventions call every bin a MAG.
- In CORAL, an assembly plus gene calls is a **genome**. A MAG with gene calls
  is a genome, versioned like isolate genomes.
- **`T_water` is excluded.** It was a co-assembly of all water samples that
  proved too contaminated. Its assemblies, bins and derived genomes are not
  registered, moved or named.

## 2. Names

| Object | Name | Example |
| --- | --- | --- |
| Assembly | `<source>.a<n>` | `FW104-67-11-14-12.a1` |
| Bin set | `<source>.a<n>.bset<m>` | `FW104-67-11-14-12.a1.bset1` |
| Bin | `<source>.a<n>.bset<m>.bin<k>` | `FW104-67-11-14-12.a1.bset1.bin11` |
| MAG (assembly) | `<source>.mag<j>` | `FW104-67-11-14-12.mag1` |
| MAG genome | `<source>.mag<j>.<v>` | `FW104-67-11-14-12.mag1.1` |

Rules:

- **`<source>`** is a compact name with no spaces for the community that was
  sequenced. It is normally the **sample name**. It is a sample-like name, never
  a sequencing-library code (not `AA_WF_A-C-Q`, not `HL1M-N`).
  - When one community of a sample was assembled on its own and must be told
    apart from another community of the same sample (for example two filter
    fractions), the source is the sample name plus a short community suffix
    (`X-F02`, `X-F10`).
  - When communities are **pooled**, the source is a name that meaningfully
    represents the pool: `X-F02` pooled with `X-F10` is `X`. Pools of several
    libraries of one community are simply that community.
  - A pool that spans samples needs a meaningful sample-like name agreed for
    that pool (for an enrichment campaign, the campaign code); record what was
    pooled in the producing process, not in the name.
- **`a<n>`**: assemblies of one source are numbered 1, 2, 3 in the order they
  are registered. A different assembler, different parameters, a different
  read subset or a different DNA extraction of the same community each give a
  new number.
- **`bset<m>`**: bin sets of one assembly are numbered in order. Re-binning the
  same contigs (another tool, another minimum contig length) is a new bin set,
  not a new assembly.
- **`bin<k>`**: `k` is the number the binning tool gave the bin, so the name
  matches the tool's output. Bin numbers are unique only within a bin set.
- **`mag<j>`**: MAGs of one source are numbered 1, 2, 3 in the order they are
  promoted. The name deliberately does not carry the assembly, bin set or bin
  it came from; that lineage is the Refine Bin or Promote Bin process.
- **`.<v>`**: gene-call version of the MAG, numbered from 1, exactly as
  isolate genomes are versioned in the EDR (`<strain>.1`, `<strain>.2`).
- Earlier names (`FW106_bin_11`, `FW602_bin_15_finished`, a tool's `bin.11`)
  and public accessions are kept as separate, searchable attributes, not as
  the name.

## 3. Files in the EDR (proposal)

Existing, unchanged: `shotgun_metagenomics/<sample or sample-fraction>/reads/<technology>/`
and `enrichments/<campaign>/reads/<technology>/`, each area with a
`manifest.tsv` (ID, Date, Data Type, File Name, Method, Inputs).

Proposed additions, under the same area, in a directory named for the source:

```
shotgun_metagenomics/<source>/
  assemblies/<source>.a1/
    <source>.a1.contigs.fasta.gz        the assembly
    <source>.a1.stats.txt               contig count, total length, N50
    logs/                               assembler logs
    annotation/                         whole-assembly gene calls (Prodigal, Pfam, Rfam)
    mapping/                            per-contig coverage (BAM files optional)
    binsets/<source>.a1.bset1/
      <source>.a1.bset1.bins.tsv        bin name, contig name: the definition of every bin
      <source>.a1.bset1.quality.tsv     CheckM completeness and contamination per bin
      <source>.a1.bset1.taxonomy.tsv    GTDB-Tk classification per bin
      logs/                             binning, CheckM and GTDB-Tk logs
  mags/<source>.mag1/
    <source>.mag1.fasta.gz              the MAG assembly
    <source>.mag1.1/                    genome version 1: gene calls (gbff, gff, faa), as for isolates
```

- Per-bin FASTA files are not stored; a bin is its row set in `bins.tsv` plus
  the parent contigs. (They can be regenerated on demand.)
- A pooled source gets its own directory; its reads stay where they are and
  are named in the manifest's Inputs.
- Manifest rows: one per assembly (Data Type `Assembly`), per bin set
  (`Bin Set`), per MAG (`MAG`) and per genome version (`Genome`); Inputs name
  the reads, assembly, or bin the file was made from; Method names the script.
- Files are written on dipa (`/data/edr`) and then synced to niya, never
  overwriting a file changed on niya.

## 4. CORAL (proposal)

Static objects and the processes between them:

| From | Process | To | Notes |
| --- | --- | --- | --- |
| Reads | Metagenome Assembly | Assembly `<source>.a<n>` | no strain; link is the EDR path of the contigs |
| Assembly | Binning | Bin `...bset<m>.bin<k>` (all bins of the set) | one process per bin set; Bin = name, assembly, contig list |
| Bin | Refine Bin | Assembly `<source>.mag<j>` | contigs may differ from the bin's |
| Bin | Promote Bin *(new process type)* | Assembly `<source>.mag<j>` | contigs identical to the bin's |
| Assembly (MAG) | Genome Annotation | Genome `<source>.mag<j>.<v>` | one per gene-call version |

- CORAL has no bin-set object type. A bin set exists as the name component,
  the EDR folder, and the Binning process that produced its bins (person, date,
  protocol naming the tool and parameters).
- Bin quality (CheckM) and taxonomy (GTDB-Tk) are measurements on bins and go
  in bricks with a bin dimension, not in the Bin records.
- A process's person is whoever did that step; refinement and annotation are
  often by someone other than the assembler.
- Promotion is a deliberate act. A bin is promoted only when someone decides
  it is good enough; no automatic promotion of all bins.

## 5. Lakehouse

No new tables. Assemblies, bins and genomes are rows of `sdt_assembly`,
`sdt_bin` and `sdt_genome`; the chain is followed through `sys_process`,
`sys_process_input` and `sys_process_output`. Names are the join keys, so the
systematic names make the lineage readable without a join: every bin name
begins with its assembly's name, and every MAG genome with its MAG's.

## 6. Applying it to what exists (examples, to be confirmed)

| Today | Under the convention |
| --- | --- |
| Assembly `FW106.contigs` (Torben Nielsen, 2019) | `FW106-06-09-14.a1` |
| Bin `FW106_bin_11` (Torben's MetaBAT2 bins, contigs >= 2,500 bp) | `FW106-06-09-14.a1.bset1.bin11` |
| Lauren Lui's April 2019 re-binning of the same contigs (>= 1,000 bp), `bin.11` | `FW106-06-09-14.a1.bset2.bin11` |
| Finished genome `FW602_bin_15_finished` (really made from the bin now called `FW602_bin_55`) | MAG `FW602-26-06-10-14.mag1`, genome `FW602-26-06-10-14.mag1.1` |
| Co-assemblies `AA_WF_A-C-Q` and `AA_WF_D-U` (FW106 2017-04-05, 0.2 um filter; Fields-lab and Arkin-lab DNA extractions) | two assemblies of one source, `.a1` and `.a2` |

## 7. Open points

1. The exact compact form of the community suffix (`-F02`, `-F10`) and the
   source name for each existing co-assembly.
2. Whether existing CORAL names are corrected in place (a name-only change) and
   where the old names are recorded.
3. A name for whole-assembly gene calls, if they are registered as a genome
   (`<source>.a<n>.<v>` would follow the same pattern).
4. Whether Dylan Chivian's KBase assemblies and bins of the same reads are
   registered as further assemblies and bin sets of the same sources.
5. The new "Promote Bin" process term.
6. Scheduling of read counting and the dipa-to-niya sync for these areas.
