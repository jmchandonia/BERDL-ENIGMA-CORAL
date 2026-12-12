#!/bin/bash
# Build a staged ontology directory: a COPY of the installed ontologies with replacement files laid over it, so
# that bricks using terms that are not installed yet can be validated without touching the installed files.
#
# usage: stage_ontologies.sh <output directory> [<directory of replacement .obo/.txt files>]
#   e.g. stage_ontologies.sh /tmp/staged coral_import/ontology_update_20261209_compounds/production
#
# The output directory must not be the installed directory. Files are copied (symlinks are followed and
# existing destinations removed first), never linked: a symlink into the installed directory would let a later
# copy overwrite production.
set -eu
[ $# -ge 1 ] || { sed -n 2,9p "$0"; exit 2; }
OUT="$1"; SRC="${CORAL_ONTOLOGIES:-/home/coral/prod/data_import/ontologies}"
mkdir -p "$OUT"
[ "$(cd "$OUT" && pwd -P)" != "$(cd "$SRC" && pwd -P)" ] || { echo "output directory is the installed ontology directory" >&2; exit 2; }
# ncbitaxon and go (460 MB) are not read by the validator; set STAGE_ALL=1 to copy them too.
for f in "$SRC"/*.obo "$SRC"/*.txt; do
  case "$(basename "$f")" in ncbitaxon.obo|go.obo) [ "${STAGE_ALL:-0}" = 1 ] || continue;; esac
  cp -L --remove-destination "$f" "$OUT/"
done
if [ $# -ge 2 ]; then for f in "$2"/*.obo "$2"/*.txt; do [ -e "$f" ] && cp -L --remove-destination "$f" "$OUT/" && echo "overlaid $(basename "$f")"; done; fi
for f in "$OUT"/*; do [ -L "$f" ] && { echo "symlink left in staged directory: $f" >&2; exit 1; }; done
echo "staged $(ls "$OUT"/*.obo | wc -l) ontology files in $OUT"
