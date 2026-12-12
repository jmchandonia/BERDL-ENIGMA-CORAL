#!/bin/bash
# Prepare a CORAL-to-BERDL sync run up to the point of review: export CORAL's static tables, download new or
# forced bricks, build brick tables, classify lifecycle, list live Lakehouse tables and select changed tables.
# It does not write to the Lakehouse. After reviewing its output, run:
#   run_sync_pipeline.py --run-dir <printed run dir> --prefer-env-file --skip-delta-compat --resume --apply-obsolete-drops
#
# usage: sync_prep.sh <previous completed run directory>
#   e.g. sync_prep.sh sync-coral-to-berdl/exports/sync-20261125-134831
# Run from the repository root. Optional environment:
#   FORCE_BRICKS  file listing brick ids to re-download and re-convert (after an in-place correction in CORAL)
#   FORCE_TABLES  file listing tables to reload although their identifiers did not change
#   PY, SPY       python interpreters for the BERDL tools and for the CORAL export tools (defaults below)
#   CORAL_CONVERT directory of CORAL's export scripts (default /h/jmc/src/CORAL/convert/spark-minio)
set -e
[ $# -eq 1 ] && [ -f "$1/manifests/current.json" ] || { sed -n 2,13p "$0"; exit 2; }
PREV="$1"
[ -f .env ] && [ -d skills/sync-coral-to-berdl ] || { echo "run from the repository root" >&2; exit 2; }
REPO="$(pwd)"
HERE=skills/sync-coral-to-berdl/scripts
CORAL_CONVERT="${CORAL_CONVERT:-/h/jmc/src/CORAL/convert/spark-minio}"
PY="${PY:-/h/jmc/src/BERIL-research-observatory/.venv-berdl/bin/python}"; SPY="${SPY:-$CORAL_CONVERT/.venv/bin/python}"
RUN=sync-$(date +%Y%m%d-%H%M%S); D=sync-coral-to-berdl/exports/$RUN
echo "RUN_ID=$RUN"; df -h /scratch | tail -1
mkdir -p $D/coral_export/static_tsv $D/coral_export/schema $D/coral_export/ontologies $D/logs $D/ingest; echo $RUN > $D/RUN_ID
TYPEDEF=$(grep '^CORAL_TYPEDEF=' .env | cut -d= -f2-); ONT=$(grep '^CORAL_ONTOLOGIES=' .env | cut -d= -f2-)
cp -p "$TYPEDEF" $D/coral_export/schema/typedef.json
for f in $(ls $PREV/coral_export/ontologies/) robertson_soil_behavior_type.obo geochip_functional_gene_category.obo; do [ -e "$ONT/$f" ] && cp -p "$ONT/$f" $D/coral_export/ontologies/$f; done
cmp -s $D/coral_export/schema/typedef.json $PREV/coral_export/schema/typedef.json && echo "typedef unchanged"
for f in $D/coral_export/ontologies/*.obo; do cmp -s $f $PREV/coral_export/ontologies/$(basename $f) || echo "CHANGED $(basename $f)"; done
(cd $CORAL_CONVERT && $SPY download_typedef_tsvs.py --typedef "$TYPEDEF" --out_dir $REPO/$D/coral_export/static_tsv > $REPO/$D/logs/download_typedef_tsvs.log 2>&1); echo "typedef export ok"
for t in Sample Process Protocol OTU Taxon Community Reads Condition; do echo "$t: prev $(($(wc -l < $PREV/coral_export/static_tsv/$t.tsv)-1)) now $(($(wc -l < $D/coral_export/static_tsv/$t.tsv)-1))"; done
set -a; . ./.env; set +a
$SPY skills/sync-coral-to-berdl/scripts/download_coral_bricks.py --out-dir $D/coral_export/brick_csv --previous-run-dir $PREV --workers 8 > $D/logs/download_coral_bricks.log 2>&1; grep -v -i warning $D/logs/download_coral_bricks.log | tail -2
if [ -n "$FORCE_BRICKS" ]; then for b in $(cat $FORCE_BRICKS); do rm -f $D/coral_export/brick_csv/$b.csv; done; $SPY skills/sync-coral-to-berdl/scripts/download_coral_bricks.py --out-dir $D/coral_export/brick_csv --workers 8 > $D/logs/download_coral_bricks_forced.log 2>&1; grep -v -i warning $D/logs/download_coral_bricks_forced.log | tail -2; for b in $(cat $FORCE_BRICKS); do cmp -s $D/coral_export/brick_csv/$b.csv $PREV/coral_export/brick_csv/$b.csv && echo "UNCHANGED raw $b"; done; fi
$PY skills/sync-coral-to-berdl/scripts/prepare_brick_tables.py --run-dir $D --previous-run-dir $PREV ${FORCE_BRICKS:+--force-convert-file $FORCE_BRICKS} > $D/logs/prepare_brick_tables.log 2>&1; grep -v -i warning $D/logs/prepare_brick_tables.log | tail -3
$PY skills/sync-coral-to-berdl/scripts/dry_run_tools.py --run-dir $D --run-id $RUN --previous-manifest $PREV/manifests/current.json > $D/logs/dry_run_tools.log 2>&1
/usr/bin/python3 -c "
import json;s=json.load(open('$D/reports/dry_run_summary.json'))
print({k:s[k] for k in ('total_bricks_with_metadata','explicit_obsolete','inferred_update_candidates','review_needed','array_context_issues','delete_candidates')})"
ls $D/reports | grep "process_.*_sync" || echo "no lifecycle process files"
KB_AUTH_TOKEN="$KBASE_AUTH_TOKEN" $PY $HERE/list_live_tables.py $D 2>&1 | grep -v -i warn
$PY skills/sync-coral-to-berdl/scripts/select_changed_tables.py --run-dir $D --previous-manifest $PREV/manifests/current.json --previous-config $PREV/ingest/config.dry_run.json --live-tables-file $D/ingest/live_iceberg_tables.txt ${FORCE_TABLES:+--force-reload-file $FORCE_TABLES} > $D/logs/select_changed_tables.log 2>&1
for f in changed_tables changed_tables_with_foreign_keys comment_only_tables live_obsolete_tables newly_obsolete_tables; do printf "%-34s %s\n" $f "$(wc -l < $D/ingest/$f.txt)"; done
grep -v ddt_brick $D/ingest/changed_tables.txt | tr "\n" " "; echo; grep ddt_brick $D/ingest/changed_tables.txt | tr "\n" " "; echo; echo "obsolete:"; cat $D/ingest/live_obsolete_tables.txt
