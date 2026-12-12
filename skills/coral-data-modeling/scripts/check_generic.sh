#!/bin/bash
# Validate CORAL brick JSON files with CORAL's own validator (GenericsUtilCommon).
#
# usage: check_generic.sh [--ontologies DIR] brick.json [brick.json ...]
#
# Writes <brick>.check beside each file (or into $CHECK_DIR) and prints one line per brick.
# A brick is valid only if its output contains the line "Generic is OK!"; exit status is 1 if any brick fails.
#
# --ontologies DIR   directory of .obo files to validate against. Default: $CORAL_ONTOLOGIES, else the installed
#                    directory /home/coral/prod/data_import/ontologies. To validate against terms that are not
#                    installed yet, build a staged directory with stage_ontologies.sh and pass it here.
#
# Environment (defaults are this project's; override elsewhere):
#   CORAL_JAVA_HOME     a Java 17+ JDK (default /usr/lib/jvm/java-21-openjdk-amd64; the system default java may be older)
#   CORAL_JAVA_CLASSES  compiled CORAL generics classes (default /h/jmc/src/java/classes)
#   CORAL_JAVA_LIBS     colon-separated jars: jackson-annotations, jackson-core, jackson-databind (2.5.1),
#                       opencsv 4.3.2, commons-lang3 3.4 (default: those versions under ~/.m2/repository)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENVF="$(cd "$(dirname "$0")/../../.." && pwd)/.env"
if [ -z "${CORAL_ONTOLOGIES:-}" ] && [ -f "$ENVF" ]; then CORAL_ONTOLOGIES="$(sed -n 's/^CORAL_ONTOLOGIES=//p' "$ENVF" | tr -d "\"'" | head -1)"; fi
ONT="${CORAL_ONTOLOGIES:-/home/coral/prod/data_import/ontologies}"
if [ "${1:-}" = "--ontologies" ]; then ONT="$2"; shift 2; fi
[ $# -ge 1 ] || { sed -n 2,18p "$0"; exit 2; }
JH="${CORAL_JAVA_HOME:-/usr/lib/jvm/java-21-openjdk-amd64}"
JAVA="$JH/bin/java"; JAVAC="$JH/bin/javac"
[ -x "$JAVA" ] && [ -x "$JAVAC" ] || { echo "no Java 17+ JDK at $JH; set CORAL_JAVA_HOME" >&2; exit 2; }
M2="$HOME/.m2/repository"
CLASSES="${CORAL_JAVA_CLASSES:-/h/jmc/src/java/classes}"
LIBS="${CORAL_JAVA_LIBS:-$M2/com/fasterxml/jackson/core/jackson-annotations/2.5.1/jackson-annotations-2.5.1.jar:$M2/com/fasterxml/jackson/core/jackson-core/2.5.1/jackson-core-2.5.1.jar:$M2/com/fasterxml/jackson/core/jackson-databind/2.5.1/jackson-databind-2.5.1.jar:$M2/com/opencsv/opencsv/4.3.2/opencsv-4.3.2.jar:$M2/org/apache/commons/commons-lang3/3.4/commons-lang3-3.4.jar}"
[ -d "$CLASSES" ] || { echo "CORAL classes not found at $CLASSES; set CORAL_JAVA_CLASSES" >&2; exit 2; }
BUILD="${XDG_CACHE_HOME:-$HOME/.cache}/coral-data-modeling/classes"
if [ ! -f "$BUILD/gov/lbl/enigma/app/CheckGenericDir.class" ] || [ "$HERE/CheckGenericDir.java" -nt "$BUILD/gov/lbl/enigma/app/CheckGenericDir.class" ]; then
  mkdir -p "$BUILD" && "$JAVAC" -nowarn -cp "$CLASSES:$LIBS" -d "$BUILD" "$HERE/CheckGenericDir.java" || { echo "could not compile the validator" >&2; exit 2; }
fi
status=0
for f in "$@"; do
  out="${CHECK_DIR:-$(dirname "$f")}/$(basename "$f").check"
  "$JAVA" -Xmx8g -cp "$BUILD:$CLASSES:$LIBS" gov.lbl.enigma.app.CheckGenericDir "$ONT" "$f" > "$out" 2>&1
  if grep -q "^Generic is OK!" "$out"; then echo "OK      $f"; else echo "FAILED  $f   (see $out)"; grep -m3 "^Exception" "$out"; status=1; fi
done
exit $status
