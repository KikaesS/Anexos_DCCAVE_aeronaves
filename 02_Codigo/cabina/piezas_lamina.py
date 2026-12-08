"""Criterio de piezas del CAD que se dibujan en las láminas de distribución.

Las láminas muestran la distribución: recintos, muros, puertas de salida, asientos,
literas, mesas y monumentos (cocinas, aseos, armarios, bastidores). Se omiten los
objetos que no aportan información de distribución y que, a escala de lámina, solo
superponen líneas: equipos de sobremesa, accesorios, marcos de ventana, señalización
y puertas correderas alojadas en tabiques. Las puertas de la piel se funden con el
fuselaje en vectorial.unir_piel.

Sin dependencias externas: lo importan tanto vectorial.py como el script de Blender.
"""

from __future__ import annotations

import re

PATRON_OMITIR = re.compile(
    r"Keyboard|Monitor|Screen|Exit_Signs|Window_Bezels|Window_Glass|Oxygen_Cylinder"
    r"|Bunk_Posts|Bunk_Mattress|Nightstand|Ottoman|Coffee_Table|Instrument_Panel_Base"
    r"|Glareshield|_Doors$"
)


def omitir(nombre: str) -> bool:
    """True si la pieza no aporta información de distribución."""
    return bool(PATRON_OMITIR.search(nombre))
