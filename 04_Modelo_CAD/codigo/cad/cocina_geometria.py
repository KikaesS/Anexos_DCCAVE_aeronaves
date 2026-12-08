"""Geometría paramétrica de la cocina (galley) del avión presidencial, independiente de Blender.

Sistema local del módulo: x desde la cara trasera (contra el mamparo) hacia el frente de
servicio, y lateral centrado (negativo hacia el revestimiento del fuselaje), z desde el suelo.
Unidades en metros.

Disposición, tomada de la vista isométrica de referencia: fila inferior de carros con
pestillos giratorios rojos, fila de unidades estándar (contenedores y horno) sobre un
estante, encimera de trabajo, panel trasero y armario alto de dos puertas. Las cotas se
estiman de la imagen y de las proporciones habituales de un galley; no proceden de un plano.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

import aseo_geometria as ag


@dataclass(frozen=True)
class Cotas:
    n_carros: int = 3
    paso: float = 0.31            # anchura de cada hueco de carro con su separador
    lateral: float = 0.02         # espesor de los paneles laterales
    fondo: float = 0.84           # de la cara trasera al frente de los carros
    vuelo_encimera: float = 0.02
    z_estante: float = 0.70
    espesor_estante: float = 0.02
    z_encimera: float = 1.02
    espesor_encimera: float = 0.03
    z_armario: tuple[float, float] = (1.55, 1.95)
    fondo_armario: float = 0.40
    fondo_carro: float = 0.81
    alto_carro: float = 0.68
    r_rueda: float = 0.025
    ancho_carro: float = 0.29
    fondo_unidad: float = 0.40
    espesor_trasero: float = 0.015
    # Envolvente del modelo aislado (panel lateral curvo, mamparo y suelo)
    curva: bool = True
    holgura_pared: float = 0.08   # del lateral exterior al revestimiento, a la altura del ecuador
    radio_fus: float = 3.05
    z_ecuador: float = 0.60
    alto: float = 2.10
    espesor_suelo: float = 0.02
    pasillo: float = 0.40         # suelo y revestimiento por delante del frente, en el modelo aislado

    @property
    def ancho(self) -> float:
        return self.n_carros * self.paso + 2 * self.lateral

    @property
    def fondo_total(self) -> float:
        return self.fondo + self.vuelo_encimera

    def centros_huecos(self) -> np.ndarray:
        return -self.ancho / 2 + self.lateral + self.paso * (np.arange(self.n_carros) + 0.5)

    def tipo_unidad(self, i: int) -> str:
        """Unidad estándar sobre el hueco i: un horno de cada tres huecos, en el central del grupo."""
        return "horno" if i % 3 == 1 else "contenedor"

    def envolvente(self) -> ag.Cotas:
        """Cotas de aseo_geometria que describen el mamparo y el revestimiento del modelo aislado."""
        return replace(ag.Cotas(), largo=self.fondo + self.pasillo, y_int=self.ancho / 2 + 0.30, alto=self.alto,
                       curva=self.curva, y_pared=-self.ancho / 2 - self.holgura_pared, z_ecuador=self.z_ecuador,
                       radio_fus=self.radio_fus, espesor_suelo=self.espesor_suelo)

    def y_pared(self, z):
        """Cara interior del revestimiento; sin curva no hay revestimiento que limite el módulo."""
        if not self.curva:
            return np.full(np.shape(z), -np.inf) if np.ndim(z) else -math.inf
        return ag.y_pared(z, self.envolvente())

    def y_libre(self, z, holgura: float = 0.01):
        """Límite exterior utilizable a la altura z: el lateral del módulo o el revestimiento, el más interior."""
        return np.maximum(-self.ancho / 2, np.asarray(self.y_pared(z)) + holgura)

    @staticmethod
    def para_caja(fondo: float, ancho: float, alto: float) -> "Cotas":
        """Cotas de un módulo sin revestimiento que ocupa una caja fondo x ancho x alto.

        El número de huecos de carro es el máximo que cabe; el sobrante engrosa los laterales.
        """
        c = Cotas()
        n = int((ancho - 2 * c.lateral) / c.paso + 1e-9)   # tolerancia para anchos que son múltiplo exacto
        f = fondo - c.vuelo_encimera
        if n < 1 or f < c.fondo_carro + 0.02 or alto < c.z_armario[0] + 0.15:
            raise ValueError(f"caja de cocina demasiado pequeña: {fondo:.2f} x {ancho:.2f} x {alto:.2f} m")
        lateral = (ancho - n * c.paso) / 2
        z_arm = (c.z_armario[0], min(c.z_armario[1], alto - 0.05))
        return replace(c, n_carros=n, lateral=lateral, fondo=f, curva=False, z_armario=z_arm, alto=alto,
                       espesor_suelo=0.004)


def seccion_trasera(c: Cotas, z_sup: float, n: int = 40) -> np.ndarray:
    """Contorno (y, z) del panel trasero, recortado por el revestimiento en la parte alta."""
    z = np.linspace(0.0, z_sup, n)
    izq = np.column_stack((c.y_libre(z, 0.005), z))[::-1]
    return np.vstack(([[c.ancho / 2, 0.0], [c.ancho / 2, z_sup]], izq))


def y0_armario(c: Cotas) -> float:
    """Extremo exterior del armario alto, que se retira del revestimiento curvo."""
    return float(c.y_libre(c.z_armario[1], 0.01))


def ruedas(c: Cotas, yc: float, n: int = 20) -> ag.Malla:
    """Cuatro ruedas de un carro centrado en yc, con ejes paralelos a y."""
    x1 = c.fondo - 0.005
    x0 = x1 - c.fondo_carro
    r = c.r_rueda
    mallas = []
    for x in (x0 + 0.06, x1 - 0.06):
        for s in (-1, 1):
            y = yc + s * (c.ancho_carro / 2 - 0.035)
            mallas.append(ag.cilindro((x, y - 0.012, r), (x, y + 0.012, r), r, n))
    return ag.unir(*mallas)
