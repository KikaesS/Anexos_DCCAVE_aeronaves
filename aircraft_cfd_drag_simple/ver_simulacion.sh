#!/usr/bin/env bash
set -eo pipefail

if [[ "${1:-}" == --help || "${1:-}" == -h ]]; then
    cat <<'HELP'
Uso: bash ver_simulacion.sh NOMBRE_O_RUTA_DEL_CASO [Y_EN_METROS] [CAMPO]

Abre el último campo reconstruido de un caso existente en ParaView.
El corte inicial está en Y = 25 m. Puedes elegir Ma, U, p, T, rho, k u omega.
HELP
    exit 0
fi
if (( $# < 1 || $# > 3 )); then
    echo "Consulta la sintaxis con bash ver_simulacion.sh --help." >&2
    exit 2
fi

root=$(cd "$(dirname "$0")" && pwd)
case_dir=$1
station=${2:-25}
if [[ ! -d "$case_dir" ]]; then
    case_dir="$root/runs/$case_dir"
fi
if [[ ! -f "$case_dir/aircraft.foam" || ! -f "$case_dir/case.json" ]]; then
    printf 'No se encuentra el caso en %s.\n' "$case_dir" >&2
    exit 2
fi
case_dir=$(cd "$case_dir" && pwd)
if [[ -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
    echo "Ejecuta este visor desde un terminal del escritorio de Ubuntu." >&2
    exit 2
fi

source "${FOAM_BASHRC:-/opt/openfoam10/etc/bashrc}" || true
if [[ -x /opt/paraviewopenfoam56/bin/pvpython ]]; then
    export PATH="/opt/paraviewopenfoam56/bin:$PATH"
fi
if ! command -v paraview >/dev/null || ! command -v pvpython >/dev/null; then
    echo "ParaView y pvpython deben estar disponibles en Ubuntu." >&2
    exit 2
fi

temp_dir=$(mktemp -d)
state_file="$temp_dir/aircraft.pvsm"
trap 'rm -f -- "$state_file"; rmdir -- "$temp_dir"' EXIT
pvpython "$root/scripts/crear_vista.py" "$case_dir" "$state_file" "$station" "${3:-Ma}"
paraview --state="$state_file"
