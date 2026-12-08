#!/usr/bin/env bash
set -eo pipefail

usage() {
    cat <<'HELP'
Uso: bash aircraft_cfd_run.sh NOMBRE [opciones]

Genera y calcula un caso nuevo con el STL simplificado del 747-8I.
  --alpha GRADOS       Incidencia en grados (por defecto, 2).
  --mesh PERFIL        gruesa_cfd, media_cfd, fina_cfd o dominio_ampliado.
                       El perfil por defecto es media_cfd.
  --processes N        Procesos MPI (por defecto, 2).
  --pressure-mode MODO compressible (por defecto) o transonic.
  --iterations N       Iteraciones de la corrida inicial (por defecto, 360).
  --confirm N          Iteraciones adicionales desde el último campo (por defecto, 40).
                       Usa 0 para ejecutar solo la corrida inicial.
  --strict             Exige que la malla pase también checkMesh ampliado.
  --mesh-only          Genera y comprueba la malla sin ejecutar el solver.
  --no-view            Ejecuta el cálculo sin abrir ParaView.
  -h, --help           Muestra esta ayuda.

Los campos y registros se guardan en runs/NOMBRE y los análisis en results/NOMBRE.
El modo por defecto permite el diagnóstico con concavidad o pesos bajos de
interpolación si los controles estándar y los límites del encargo se cumplen.
HELP
}

fail() {
    printf '%s\n' "$*" >&2
    exit 2
}

if [[ $# -eq 0 || "$1" == --help || "$1" == -h ]]; then
    usage
    exit 0
fi
name=$1
shift
[[ "$name" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]] || fail "Usa un nombre de caso sin rutas ni espacios."
alpha=2
mesh=media_cfd
processes=2
pressure_mode=compressible
iterations=360
confirm=40
mode=screening
mesh_only=false
open_view=true
while (( $# > 0 )); do
    case "$1" in
        --alpha|--processes|--iterations|--confirm|--mesh|--pressure-mode)
            (( $# >= 2 )) || fail "Falta el valor para $1."
            case "$1" in
                --alpha) alpha=$2 ;;
                --processes) processes=$2 ;;
                --iterations) iterations=$2 ;;
                --confirm) confirm=$2 ;;
                --mesh) mesh=$2 ;;
                --pressure-mode) pressure_mode=$2 ;;
            esac
            shift 2
            ;;
        --strict) mode=full; shift ;;
        --mesh-only) mesh_only=true; shift ;;
        --no-view) open_view=false; shift ;;
        -h|--help) usage; exit 0 ;;
        *) fail "Opción desconocida $1." ;;
    esac
done
[[ "$processes" =~ ^[1-9][0-9]*$ && "$iterations" =~ ^[1-9][0-9]*$ && "$confirm" =~ ^(0|[1-9][0-9]*)$ ]] ||
    fail "Indica números enteros positivos para procesos e iteraciones. La confirmación admite 0."
python3 -c 'import math, sys; sys.exit(not math.isfinite(float(sys.argv[1])))' "$alpha" ||
    fail "Indica una incidencia numérica finita."

cd "$(dirname "$0")"
initial_case="runs/$name"
initial_results="results/$name"
finish=$((iterations + confirm))
confirmation_name="${name}_confirm_$finish"
final_case="runs/$confirmation_name"
final_results="results/$confirmation_name"
if [[ -e "$initial_case" || -e "$initial_results" ]] ||
   { (( confirm > 0 )) && [[ -e "$final_case" || -e "$final_results" ]]; }; then
    fail "Ya existe una carpeta de caso o de resultados. Elige otro nombre."
fi

source "${FOAM_BASHRC:-/opt/openfoam10/etc/bashrc}" || true
command -v rhoSimpleFoam >/dev/null || fail "Carga OpenFOAM Foundation 10 o indica la ruta de su bashrc en FOAM_BASHRC."

printf 'Preparando el caso %s. Incidencia %s°, %s procesos.\n' "$name" "$alpha" "$processes"
python3 scripts/prepare_case.py --mesh "$mesh" --alpha="$alpha" \
    --pressure-mode "$pressure_mode" --iterations "$iterations" --processes "$processes" --output "$initial_case"
mkdir "$initial_case/logs"
write_every=$iterations
if (( iterations % 60 == 0 )); then
    write_every=60
fi
foamDictionary "$initial_case/system/controlDict" -entry writeInterval -set "$write_every" \
    >"$initial_case/logs/configuration.log"

printf 'Generando y comprobando la malla. El solver arrancará si supera el control. Registros en %s/logs.\n' "$initial_case"
if [[ "$mesh_only" == true ]]; then
    bash scripts/run_case.sh "$initial_case" "$processes" "$mode" mesh-only
    exit 0
fi
bash scripts/run_case.sh "$initial_case" "$processes" "$mode"
test -s "$initial_case/$iterations/p" || fail "Falta el campo de presión de la iteración $iterations en $initial_case."
(
    cd "$initial_case"
    postProcess -dict system/symmetryFluxDict -fields '(phi)' -time "$iterations" >logs/symmetryFlux.log 2>&1
)
python3 scripts/analyze.py "$initial_case" --output "$initial_results" --compare-b748 >"$initial_case/logs/analysis.log"
python3 scripts/assess.py "$initial_case" --output "$initial_results/acceptance.json" >"$initial_case/logs/assessment.log"

if (( confirm > 0 )); then
    printf 'Continuando desde %s hasta %s. Registros en %s/logs.\n' "$iterations" "$finish" "$final_case"
    bash scripts/restart_case.sh "$initial_case" "$final_case" "$iterations" "$finish" "$confirm" unchanged
    test -s "$final_case/$finish/p" || fail "Falta el campo de presión de la iteración $finish en $final_case."
    python3 scripts/analyze.py "$final_case" --output "$final_results" --compare-b748 >"$final_case/logs/analysis.log"
    python3 scripts/assess.py "$final_case" --previous "$initial_case" \
        --output "$final_results/acceptance.json" >"$final_case/logs/assessment.log"
    output=$final_results
    viewer_case=$final_case
else
    output=$initial_results
    viewer_case=$initial_case
fi

python3 - "$output" <<'PY'
import json
from pathlib import Path
import sys

output = Path(sys.argv[1])
summary = json.loads((output / "summary.json").read_text())
checks = json.loads((output / "acceptance.json").read_text())
last = summary["last"]
print("Iteración {}. CL={:.6f}, CD={:.6f}, Cm={:.6f}.".format(
    int(last["iteration"]), last["Cl"], last["Cd"], last["Cm"]))
print("Convergencia iterativa: {}. Chequeo ampliado de malla: {}.".format(
    "cumple" if checks["iteratively_converged"] else "pendiente",
    "cumple" if checks["extended_mesh_ok"] else "fallido"))
print("Resultados en {}.".format(output))
PY

if [[ "$open_view" == true ]]; then
    if [[ -n "${DISPLAY:-}" || -n "${WAYLAND_DISPLAY:-}" ]]; then
        exec bash ver_simulacion.sh "$viewer_case"
    fi
    printf 'Para abrir el resultado desde un terminal del escritorio de Ubuntu, ejecuta bash ver_simulacion.sh %s.\n' "$viewer_case"
fi
