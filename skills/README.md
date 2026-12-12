# Skills for BERDL-ENIGMA-CORAL

This directory contains Codex skills for working with ENIGMA/CORAL data:

- `berdl-mcp`: BERDL MCP API discovery and querying workflow.
- `cleanup-coral-process-data`: CORAL Process.tsv duplicate/conflict cleanup workflow.
- `coral-data-modeling`: modelling data in the CORAL paradigm (philosophy, microtypes and contextons, bricks, static objects, processes, ontology terms, Lakehouse representation, naming conventions, BERVO tabular projects). Replaces `coral-ndarray-generation`.
- `update-coral`: loading reviewed packages into the live CORAL instance and approved in-place corrections.
- `check-berdl-foreign-keys`: validation of declared foreign keys in Lakehouse tables against live data.
- `enigma-berdl-query`: ENIGMA/CORAL queries constrained to the published schema.
- `enigma-object-relationships`: Object lineage and provenance workflows using a bundled CLI.
- `sync-coral-to-berdl`: CORAL export packaging and changed-table sync planning for BERDL ingest.

## Install for Codex

Copy the skill folders into your Codex skills directory. By default this is
`$CODEX_HOME/skills` (or `~/.codex/skills` if `CODEX_HOME` is not set).

```bash
mkdir -p ~/.codex/skills
cp -R skills/berdl-mcp ~/.codex/skills/
cp -R skills/cleanup-coral-process-data ~/.codex/skills/
rm -rf ~/.codex/skills/coral-ndarray-generation
cp -R skills/coral-data-modeling ~/.codex/skills/
cp -R skills/update-coral ~/.codex/skills/
cp -R skills/check-berdl-foreign-keys ~/.codex/skills/
cp -R skills/enigma-berdl-query ~/.codex/skills/
cp -R skills/enigma-object-relationships ~/.codex/skills/
cp -R skills/sync-coral-to-berdl ~/.codex/skills/
```

Restart Codex so it picks up the new skills.

Note: `enigma-object-relationships` includes its own `tools/` directory, and `berdl-mcp` /
`enigma-berdl-query` include local `references/` to keep the skills self-contained.

## Use with ChatGPT

ChatGPT does not load Codex skills directly. To use these workflows, paste the
relevant `SKILL.md` contents into your ChatGPT project instructions or a custom
GPT's system instructions. You can also upload the `SKILL.md` files as reference
documents.

## Use with Claude Code

Claude Code loads skills from `~/.claude/skills`. In this project each skill
there is a symbolic link to its folder under `skills/`, so edits here take
effect at once:

```bash
ln -s "$PWD/skills/coral-data-modeling" ~/.claude/skills/coral-data-modeling
ln -s "$PWD/skills/update-coral" ~/.claude/skills/update-coral
```

Do not create a `.claude/` directory inside the repository.

When copying a skill for Codex, leave out `__pycache__` directories.
