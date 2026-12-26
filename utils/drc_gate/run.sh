#!/bin/bash
set -euo pipefail
usage() { echo "Usage: $0 CHECKOUT NEW_EMPTY_OUTPUT_DIR [BASELINE.json[.gz] | --collect-only]" >&2; }
if (( $# < 2 || $# > 3 ));then usage;exit 2;fi
script="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo="$(realpath -e -- "$1")";out="$(realpath -m -- "$2")"
case "$out/" in "$repo/"*) echo "Refusing to write results inside source checkout" >&2; exit 2;; esac
if [[ -e "$out" && ! -d "$out" ]];then echo "Output path is not a directory" >&2;exit 2;fi
if [[ -d "$out" && -n "$(find "$out" -mindepth 1 -maxdepth 1 -print -quit)" ]];then echo "Refusing nonempty output directory (use a fresh directory)" >&2;exit 2;fi
[[ -d "$repo/Footprints" && -f "$repo/MY_LIB.xlsx" && -f "$repo/MY_LIB_IEC.xlsx" ]] || { echo "Not a compatible checkout" >&2;exit 2; }
collect=false
if [[ "${3:-}" == '--collect-only' ]];then collect=true;baseline=''
elif [[ $# == 3 ]];then baseline="$(realpath -e -- "$3")"
else baseline="$script/baseline-cycle2.json.gz";fi
if [[ "$collect" == false && ! -f "$baseline" ]];then echo "Baseline not found; supply a reviewed baseline or --collect-only" >&2;exit 2;fi
command -v kicad-cli >/dev/null || { echo "KiCad CLI required" >&2;exit 2; }
python -c 'import openpyxl' || { echo "Python openpyxl required" >&2;exit 2; }
version="$(/usr/bin/python3 -c 'import pcbnew;print(pcbnew.Version())')" || { echo "System pcbnew Python API required" >&2;exit 2; }
[[ "$version" == '10.0.8' ]] || { echo "Baseline validated with KiCad 10.0.8, found $version; requalify the profile/baseline" >&2;exit 2; }
mkdir -p "$out";cd "$script"
python gate_catalog.py "$repo" "$out"
pids=()
for job in active:2 active:4 unused:2 unused:4; do
 mode=${job%:*}; n=${job#*:}; folder="$out/${mode}_${n}L";mkdir -p "$folder"
 (
  export XDG_CONFIG_HOME="$folder/config" XDG_CACHE_HOME="$folder/cache" XDG_DATA_HOME="$folder/data"
  /usr/bin/python3 gate.py "$out/source.json" "$folder" --layers "$n" --mode "$mode" > "$folder/run.log" 2>&1
 ) &
 pids+=("$!")
done
rc=0
for pid in "${pids[@]}";do wait "$pid" || rc=1;done
for mode in active unused;do for n in 2 4;do tail -n 1 "$out/${mode}_${n}L/run.log";done;done
python verify_inputs.py "$out/source.json"
if [[ "$rc" != 0 ]];then exit "$rc";fi
if [[ "$collect" == true ]];then echo "Collected DRC only, no regression baseline decision. Review results before recording a new baseline.";exit 0;fi
python judge.py "$out" "$baseline"
