#!/usr/bin/env bash
case_dir=${1:?usage: bash run_case.sh CASE_DIR [PROCESSES]}
processes=${2:-4}
mode=${3:-full}
stage=${4:-solve}
source "${FOAM_BASHRC:-/opt/openfoam10/etc/bashrc}" || true
set -eo pipefail
command -v rhoSimpleFoam >/dev/null
cd "$case_dir"
export LC_ALL=C
mkdir -p logs
{
    foamVersion 2>&1
    uname -a
    mpirun --version
    free -h
    df -h .
} > logs/environment.txt
run() {
    local log=$1
    shift
    printf '%s\n' "$*" >> logs/commands.txt
    "$@" > "logs/$log.log" 2>&1
}
case "$mode" in
    full|screening|existing-screening) ;;
    *) echo "Mode must be full, screening or existing-screening" >&2; exit 2 ;;
esac
case "$stage" in
    solve|mesh-only) ;;
    *) echo "Stage must be solve or mesh-only" >&2; exit 2 ;;
esac
if [[ "$mode" != existing-screening ]]; then
    run surfaceCheck surfaceCheck -checkSelfIntersection constant/triSurface/aircraft.stl
    if ! grep -q 'Surface is closed' logs/surfaceCheck.log ||
       ! grep -q 'Surface is not self-intersecting' logs/surfaceCheck.log ||
       grep -Eq 'Surface has [1-9][0-9]* illegal triangles' logs/surfaceCheck.log; then
        echo "Surface check failed. See logs/surfaceCheck.log" >&2
        exit 1
    fi
    run blockMesh blockMesh
    if [[ -f system/surfaceFeaturesDict ]]; then
        run surfaceFeatures surfaceFeatures
    fi
    run snappyHexMesh snappyHexMesh -overwrite
fi
run checkMesh-full checkMesh -allTopology -allGeometry
run checkMesh checkMesh
if ! grep -q 'Mesh OK' logs/checkMesh.log; then
    echo "Mesh failed standard checks. See logs/checkMesh.log" >&2
    exit 1
fi
if ! awk '
    /Mesh non-orthogonality Max:/ { nonortho = $4; have_nonortho = 1 }
    /Max skewness =/ { skew = $4; have_skew = 1 }
    /Min volume =/ { volume = $4; have_volume = 1 }
    END { exit !(have_nonortho && have_skew && have_volume && nonortho <= 70 && skew <= 4 && volume > 0) }
' logs/checkMesh.log; then
    echo "Mesh exceeds the non-orthogonality, skewness or minimum volume limit." >&2
    exit 1
fi
if ! grep -q 'Mesh OK' logs/checkMesh-full.log; then
    count=$(awk '/Failed [0-9]+ mesh checks/ {print $2}' logs/checkMesh-full.log)
    known=$(grep -Ec 'Concave cells \(using face planes\) found|Faces with small interpolation weight .* found' logs/checkMesh-full.log || true)
    if [[ "$mode" == full || "$known" == 0 || "$known" != "$count" ]]; then
        echo "Mesh failed extended checks. See logs/checkMesh-full.log" >&2
        exit 1
    fi
    {
        echo "SCREENING ONLY: standard checks passed, with the following extended mesh findings."
        grep -E 'Concave cells \(using face planes\) found|Faces with small interpolation weight .* found' logs/checkMesh-full.log
    } | tee logs/screening.txt >&2
fi
if [[ "$stage" == mesh-only ]]; then
    exit 0
fi
if (( processes > 1 )); then
    run decomposePar decomposePar -force
    run solver mpirun -np "$processes" rhoSimpleFoam -parallel
    run reconstructPar reconstructPar -latestTime
else
    run solver rhoSimpleFoam
fi
