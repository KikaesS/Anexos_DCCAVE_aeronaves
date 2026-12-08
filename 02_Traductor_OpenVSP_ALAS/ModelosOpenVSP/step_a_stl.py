"""Convierte el STEP simplificado del 747-8I a STL para snappyHexMesh.

Malla de superficie con gmsh (OpenCASCADE). El STEP está en metros: se fija
Geometry.OCCTargetUnit = M, porque OpenCASCADE convierte por defecto a mm.
Con los valores por defecto resultan unos 133 000 triángulos.

Uso:
    python step_a_stl.py [entrada.stp] [salida.stl] [tamaño_max_m]
"""

from __future__ import annotations

import sys
from pathlib import Path

import gmsh

CFD = Path(__file__).resolve().parent / "CFD"


def convertir(step: Path, stl: Path, h_max: float = 0.6) -> None:
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 1)
        gmsh.option.setString("Geometry.OCCTargetUnit", "M")
        gmsh.model.occ.importShapes(str(step))
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.Algorithm", 6)               # Frontal-Delaunay
        gmsh.option.setNumber("Mesh.MeshSizeMax", h_max)         # m
        gmsh.option.setNumber("Mesh.MeshSizeMin", 0.02)          # m
        gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 12)  # elementos por 2π
        gmsh.model.mesh.generate(2)
        gmsh.option.setNumber("Mesh.Binary", 1)
        gmsh.write(str(stl))
    finally:
        gmsh.finalize()


if __name__ == "__main__":
    a = sys.argv[1:]
    convertir(Path(a[0]) if a else CFD / "B-747-8i_cfd_simple.stp",
              Path(a[1]) if len(a) > 1 else CFD / "B-747-8i_cfd_simple.stl",
              float(a[2]) if len(a) > 2 else 0.6)
