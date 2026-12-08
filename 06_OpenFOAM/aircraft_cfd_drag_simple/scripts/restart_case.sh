#!/usr/bin/env bash
set -eo pipefail
source "${FOAM_BASHRC:-/opt/openfoam10/etc/bashrc}" || true
previous=$(realpath "${1:?source case}")
case_dir=${2:?new case directory}
start=${3:?reconstructed start iteration}
finish=${4:?end iteration}
step=${5:-100}
scheme=${6:-unchanged}
rho_relax=${7:-}
transonic=${8:-}
processes=${9:-}
test -s "$previous/$start/p"
(( finish > start && step > 0 && (finish-start) % step == 0 ))
case "$scheme" in unchanged|linearUpwind) ;; *) exit 2 ;; esac
case "$transonic" in ''|yes|no) ;; *) exit 2 ;; esac
[[ -z "$processes" || "$processes" =~ ^[1-9][0-9]*$ ]] || exit 2
mkdir -p "$(dirname "$case_dir")"
mkdir "$case_dir"
cp -a "$previous"/{0,constant,system,aircraft.foam,case.json} "$case_dir/"
cp -a "$previous/$start" "$case_dir/"
cd "$case_dir"
mkdir logs
for name in checkMesh checkMesh-full snappyHexMesh screening; do
    if [[ -f "$previous/logs/$name.log" ]]; then
        cp "$previous/logs/$name.log" logs/
    fi
done
if [[ -f "$previous/logs/screening.txt" ]]; then
    cp "$previous/logs/screening.txt" logs/
fi
foamDictionary system/controlDict -entry startFrom -set latestTime >logs/restart.log
foamDictionary system/controlDict -entry endTime -set "$finish" >>logs/restart.log
write_every=$(python3 -c 'import math,sys; print(math.gcd(int(sys.argv[1]), int(sys.argv[2])))' "$start" "$step")
foamDictionary system/controlDict -entry writeInterval -set "$write_every" >>logs/restart.log
if [[ "$scheme" == linearUpwind ]]; then
    foamDictionary system/fvSchemes -entry 'divSchemes/div(phi,U)' \
        -set 'bounded Gauss linearUpwind grad(U)' >>logs/restart.log
    foamDictionary system/fvSchemes -entry 'divSchemes/div(phi,h)' \
        -set 'bounded Gauss linearUpwind grad(h)' >>logs/restart.log
fi
if [[ -n "$rho_relax" ]]; then
    python3 -c 'import sys; assert 0 < float(sys.argv[1]) <= 1' "$rho_relax"
    foamDictionary system/fvSolution -entry relaxationFactors/fields/rho -set "$rho_relax" >>logs/restart.log
fi
if [[ -n "$transonic" ]]; then
    foamDictionary system/fvSolution -entry SIMPLE/transonic -set "$transonic" >>logs/restart.log
fi
if [[ -n "$processes" ]]; then
    foamDictionary system/decomposeParDict -entry numberOfSubdomains -set "$processes" >>logs/restart.log
fi
python3 - "$previous" "$start" "$finish" "$step" "$scheme" "$rho_relax" "$transonic" "$processes" <<'PY'
import json
from pathlib import Path
import sys
case = Path("case.json")
meta = json.loads(case.read_text())
meta.update(restart_from=Path(sys.argv[1]).name, start_iteration=int(sys.argv[2]),
            iterations=int(sys.argv[3]), checkpoint_interval=int(sys.argv[4]), scheme=sys.argv[5])
if sys.argv[6]:
    meta["rho_relaxation"] = float(sys.argv[6])
if sys.argv[7]:
    meta["transonic"] = sys.argv[7] == "yes"
if sys.argv[8]:
    meta["processes"] = int(sys.argv[8])
case.write_text(json.dumps(meta, indent=2)+"\n")
print("Restart from", meta["start_iteration"], "to", meta["iterations"])
PY
np=$(foamDictionary system/decomposeParDict -entry numberOfSubdomains -value)
if (( np > 1 )); then
    decomposePar -latestTime -force >logs/decomposePar.log 2>&1
    mpirun -np "$np" rhoSimpleFoam -parallel >logs/solver.log 2>&1
    reconstructPar -time "$((start+step)):$finish" >logs/reconstructPar.log 2>&1
else
    rhoSimpleFoam >logs/solver.log 2>&1
fi
postProcess -dict system/symmetryFluxDict -fields '(phi)' -time "$((start+step)):$finish" >logs/symmetryFlux.log 2>&1
