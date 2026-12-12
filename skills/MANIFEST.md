# Skills Manifest

This manifest summarizes the Codex skills available in this repo.

## Skills

- name: berdl-mcp
  description: Use the BERDL MCP API to discover databases/tables, inspect schemas, and query Lakehouse tables (including the enigma.coral namespace).
  path: skills/berdl-mcp/SKILL.md
  references:
    - skills/berdl-mcp/references/enigma_coral_schema.md
    - skills/berdl-mcp/references/berdl_mcp_openapi.json

- name: cleanup-coral-process-data
  description: Clean up CORAL Process.tsv exports by detecting duplicate or conflicting process provenance, preserving valid brick lifecycle provenance, and generating reviewed deletion candidates.
  path: skills/cleanup-coral-process-data/SKILL.md
  references:
    - skills/cleanup-coral-process-data/references/process_cleanup.md

- name: check-berdl-foreign-keys
  description: Validate declared foreign keys in BERDL tables against live Lakehouse data.
  path: skills/check-berdl-foreign-keys/SKILL.md

- name: coral-data-modeling
  description: Model data in the CORAL paradigm (static objects, processes, data bricks, contextons built from microtypes) and decide its Lakehouse representation; builds and reviews import packages, naming conventions and CORAL-style BERVO tabular datasets. Replaces coral-ndarray-generation.
  path: skills/coral-data-modeling/SKILL.md
  references:
    - skills/coral-data-modeling/references/philosophy.md
    - skills/coral-data-modeling/references/microtypes-and-contextons.md
    - skills/coral-data-modeling/references/ontology-terms.md
    - skills/coral-data-modeling/references/brick-format.md
    - skills/coral-data-modeling/references/ndarrays.md
    - skills/coral-data-modeling/references/static-objects.md
    - skills/coral-data-modeling/references/processes.md
    - skills/coral-data-modeling/references/packages.md
    - skills/coral-data-modeling/references/berdl-representation.md
    - skills/coral-data-modeling/references/review-checklist.md
    - skills/coral-data-modeling/references/bervo-tabular.md
    - skills/coral-data-modeling/references/domains/enigma.md
    - skills/coral-data-modeling/references/domains/metagenomes.md
  scripts:
    - skills/coral-data-modeling/scripts/find_term.py
    - skills/coral-data-modeling/scripts/coral_build_lib.py
    - skills/coral-data-modeling/scripts/check_generic.sh
    - skills/coral-data-modeling/scripts/CheckGenericDir.java
    - skills/coral-data-modeling/scripts/stage_ontologies.sh

- name: update-coral
  description: Load a reviewed package into the live CORAL instance (staging, ontology installs, toolx imports, record notebook, verification) and make approved in-place corrections. Requires the user's explicit approval for every change.
  path: skills/update-coral/SKILL.md
  scripts:
    - skills/update-coral/scripts/run_import.py
    - skills/update-coral/scripts/run_long.py
    - skills/update-coral/scripts/coral_kernel.py
    - skills/update-coral/scripts/hub_notebook.py
    - skills/update-coral/scripts/hubconf.py

- name: enigma-berdl-query
  description: Query ENIGMA (enigma.coral) data using the BERDL MCP API with the provided schema references; use when answering questions about ENIGMA tables, brick/ndarray data, or when composing BERDL queries that must adhere strictly to the enigma.coral table/column list.
  path: skills/enigma-berdl-query/SKILL.md
  references:
    - skills/enigma-berdl-query/references/enigma_coral_schema.md
    - skills/enigma-berdl-query/references/ddt_ndarray_table.md
    - skills/enigma-berdl-query/references/sys_ddt_typedef_table.md

- name: enigma-object-relationships
  description: Find and explain relationships/provenance between ENIGMA objects using tools/walk_provenance.py. Use when asked to trace upstream inputs, producing processes, coassemblies, or object-to-object lineage in the enigma.coral database.
  path: skills/enigma-object-relationships/SKILL.md
  tools:
    - skills/enigma-object-relationships/tools/walk_provenance.py

- name: sync-coral-to-berdl
  description: Export CORAL data into a BERDL-ready local package and sync changed tables into the canonical Iceberg enigma.coral namespace of the KBase BERDL Lakehouse using the supported ingest, preserving column comments and validating table/comment updates.
  path: skills/sync-coral-to-berdl/SKILL.md
  references:
    - skills/sync-coral-to-berdl/references/workflow.md
    - skills/sync-coral-to-berdl/references/manifest_schema.md
    - skills/sync-coral-to-berdl/references/comment_contract.md
    - skills/sync-coral-to-berdl/references/csv_import_pitfalls.md
    - skills/sync-coral-to-berdl/references/brick_lifecycle.md
