"""Pruebas de 04_Modelo_CAD/codigo/cad/pose_figuras.py.

Ejecución desde la raíz del proyecto:
    python -m pytest 04_Modelo_CAD/codigo/tests/test_pose_figuras.py
"""

from __future__ import annotations
import sys as _sys_rp, pathlib as _pl_rp  # rutas del repositorio por anexos
_sys_rp.path.insert(0, str(next(_q for _q in _pl_rp.Path(__file__).resolve().parents
                                if (_q / "_rutas_repositorio.py").is_file())))
from _rutas_repositorio import ruta_proyecto as _RP  # noqa: E402

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(_RP("02_Codigo") / "cad"))
import pose_figuras as pf  # noqa: E402


class TestRotacion(unittest.TestCase):
    def test_lleva_a_en_b(self) -> None:
        rng = np.random.default_rng(1)
        for _ in range(20):
            a, b = rng.normal(size=3), rng.normal(size=3)
            R = pf.rotacion_entre(a, b)
            np.testing.assert_allclose(R @ (a / np.linalg.norm(a)), b / np.linalg.norm(b), atol=1e-12)
            np.testing.assert_allclose(R @ R.T, np.eye(3), atol=1e-12)
            self.assertAlmostEqual(np.linalg.det(R), 1.0)

    def test_casos_limite(self) -> None:
        np.testing.assert_allclose(pf.rotacion_entre((0, 0, 1), (0, 0, 1)), np.eye(3), atol=1e-12)
        R = pf.rotacion_entre((1, 0, 0), (-1, 0, 0))
        np.testing.assert_allclose(R @ (1, 0, 0), (-1, 0, 0), atol=1e-12)
        self.assertAlmostEqual(np.linalg.det(R), 1.0)


class TestDireccion(unittest.TestCase):
    def test_brazo_caido_hacia_su_lado(self) -> None:
        for lado in (1.0, -1.0):
            d = pf.direccion_brazo((lado, 0.0, 0.05), apertura=0.3)
            self.assertAlmostEqual(np.linalg.norm(d), 1.0)
            self.assertLess(d[2], -0.9)
            self.assertGreater(d[0] * lado, 0.0)
            self.assertAlmostEqual(d[1], 0.0)


def _figura_t(angulo_deg: float = 0.0) -> np.ndarray:
    """Nube de puntos de una figura de 1.8 m: piernas, tronco, cabeza y brazos a `angulo_deg` bajo la horizontal."""
    rng = np.random.default_rng(0)
    caja = lambda lo, hi, n: rng.uniform(lo, hi, size=(n, 3))  # noqa: E731
    partes = [caja((-0.18, -0.1, 0.0), (0.18, 0.1, 0.9), 3000),        # piernas
              caja((-0.20, -0.12, 0.9), (0.20, 0.12, 1.50), 3000),     # tronco
              caja((-0.10, -0.10, 1.50), (0.10, 0.10, 1.80), 1000)]    # cabeza
    a = np.radians(angulo_deg)
    for lado in (1, -1):
        t = rng.uniform(0, 0.70, 3000)
        r = rng.uniform(-0.04, 0.04, size=(3000, 2))
        x = lado * (0.20 + t * np.cos(a)) + r[:, 0] * np.sin(a) * lado
        z = 1.42 - t * np.sin(a) + r[:, 0] * np.cos(a)
        partes.append(np.column_stack((x, r[:, 1], z)))
    return np.vstack(partes)


class TestBrazosMalla(unittest.TestCase):
    def test_hombros(self) -> None:
        x_h, z_h, phi = pf.hombros(_figura_t())
        self.assertAlmostEqual(x_h, 0.20, delta=0.03)
        self.assertAlmostEqual(z_h, 1.42, delta=0.04)
        self.assertAlmostEqual(phi, 0.0, delta=np.radians(6))

    def test_baja_brazos_sin_tocar_el_cuerpo(self) -> None:
        for ang in (0.0, 35.0):
            P = _figura_t(ang)
            Q = pf.bajar_brazos_malla(P)
            cuerpo = np.abs(P[:, 0]) < 0.13                                 # fuera de la transición del hombro
            np.testing.assert_allclose(Q[cuerpo], P[cuerpo])               # tronco, piernas y cabeza intactos
            self.assertLess(np.abs(Q[:, 0]).max(), 0.55)                    # envergadura reducida
            mano = np.abs(P[:, 0]) > 0.75 * np.abs(P[:, 0]).max()
            self.assertLess(Q[mano, 2].mean(), 1.0)                          # manos a la altura de la cadera
            np.testing.assert_allclose(Q[:, 1], P[:, 1])                    # sin movimiento fuera del plano


class TestPosarMalla(unittest.TestCase):
    def test_direcciones_del_brazo(self) -> None:
        P = _figura_t()
        j = pf.articulaciones(P)
        d_b, d_a = (0.2, 0.9, 0.2), (-0.3, 0.5, 0.8)
        Q = pf.posar_malla(P, {"D": (d_b, d_a)})
        izq = P[:, 0] > 0.1
        np.testing.assert_allclose(Q[izq], P[izq])                           # el otro brazo no se mueve
        # Puntos del eje del brazo derecho: hombro, codo y mano
        eje = (np.abs(P[:, 1]) < 0.01) & (np.abs(P[:, 2] - 1.42) < 0.01) & (P[:, 0] < -0.25)
        t = -P[eje, 0] - j["x_h"]
        piv = np.array((j["x0"] - j["x_h"], j["y0"], j["z_h"]))
        brazo = eje.copy()
        brazo[eje] = (t > 0.1) & (t < j["t_codo"] - 0.1)
        ante = eje.copy()
        ante[eje] = t > j["t_codo"] + 0.1
        u = np.mean(Q[brazo] - piv, 0)
        np.testing.assert_allclose(u / np.linalg.norm(u), pf._vector_cuerpo(d_b, -1.0), atol=0.06)
        codo = piv + j["t_codo"] * pf._vector_cuerpo(d_b, -1.0)
        v = np.mean(Q[ante] - codo, 0)
        np.testing.assert_allclose(v / np.linalg.norm(v), pf._vector_cuerpo(d_a, -1.0), atol=0.08)

    def test_tronco_y_cabeza(self) -> None:
        P = _figura_t()
        Q = pf.posar_malla(P, {"cabeza": (30.0, 0.0, 0.0), "tronco": (0.0, 10.0, 0.0)})
        piernas = P[:, 2] < 0.6
        np.testing.assert_allclose(Q[piernas], P[piernas])
        cabeza = P[:, 2] > 1.65
        self.assertLess(Q[cabeza, 1].mean(), P[cabeza, 1].mean() - 0.02)    # tronco hacia delante (−y)
        np.testing.assert_allclose(np.linalg.norm(Q - Q.mean(0), axis=1).max(),
                                   np.linalg.norm(P - P.mean(0), axis=1).max(), rtol=0.05)

    def test_poses_de_la_serie(self) -> None:
        P = _figura_t()
        for nombre, pose in pf.POSES.items():
            Q = pf.posar_malla(P, pose)
            self.assertTrue(np.isfinite(Q).all(), nombre)
            self.assertLess(np.abs(Q[:, 0] - np.median(Q[:, 0])).max(), 0.75, nombre)   # sin pose en T


class TestPoseEsqueleto(unittest.TestCase):
    def test_direccion_mundo(self) -> None:
        fuera, delante = np.array((0.0, 1.0, 0.0)), np.array((1.0, 0.0, 0.0))
        np.testing.assert_allclose(pf.direccion_mundo((0, 1, 0), fuera, delante), (1, 0, 0))
        np.testing.assert_allclose(pf.direccion_mundo((1, 0, 0), fuera, delante), (0, 1, 0))
        d = pf.direccion_mundo((0.0, 1.0, -1.0), fuera, delante)
        np.testing.assert_allclose(d, np.array((1, 0, -1)) / np.sqrt(2))

    def test_sentado(self) -> None:
        partes = dict(pf.SENTADO_BORDE)
        self.assertGreater(partes["UpLeg"][1], 0.9)                         # muslo al frente
        self.assertLess(partes["Leg"][2], -0.9)                             # pierna colgando
        orden = [p for p, _ in pf.SENTADO_BORDE]
        self.assertLess(orden.index("UpLeg"), orden.index("Leg"))          # padre antes que hijo
        self.assertLess(orden.index("Arm"), orden.index("ForeArm"))


if __name__ == "__main__":
    unittest.main()
