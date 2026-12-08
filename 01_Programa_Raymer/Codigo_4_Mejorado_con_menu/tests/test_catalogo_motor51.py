"""Verificación del anclaje a condiciones publicadas y de variantes ausentes."""
from copy import deepcopy
from pathlib import Path
import json,unittest
from ecuaciones.catalogo_motor import aplicar_catalogo_motor
from ecuaciones.propulsion import MapaMotor
ROOT=Path(__file__).resolve().parents[1]
class CatalogoMotor51(unittest.TestCase):
 def config(self):
  c=json.loads((ROOT/'datos/casos/revision51/b737_800.json').read_text(encoding='utf-8-sig'))
  c['propulsion'].update(fuente_tsfc='catalogo_motor',motor_tsfc='CFM56-7B26',aceptar_forma_mapa_sintetico=True)
  return c
 def test_reproduce_punto_publicado_sin_cambiar_lapse(self):
  c=self.config();aplicar_catalogo_motor(c,ROOT)
  raw=MapaMotor(ROOT/'datos/mapa_motor.csv');model=MapaMotor(ROOT/'datos/mapa_motor.csv',c['propulsion']['factor_tsfc'])
  a,tsfc=model.evaluar(10668,.8)
  self.assertAlmostEqual(tsfc,.603,places=12)
  self.assertEqual(a,raw.evaluar(10668,.8)[0])
  self.assertGreater(len(c['_tsfc_catalogo']['advertencias']),0)
 def test_no_traslada_variante_ausente(self):
  c=self.config();c['propulsion']['motor_tsfc']='GEnx-1B67'
  with self.assertRaisesRegex(ValueError,'ausente'):aplicar_catalogo_motor(c,ROOT)
 def test_punto_no_se_presenta_como_deck(self):
  c=self.config();c['propulsion']['aceptar_forma_mapa_sintetico']=False
  with self.assertRaisesRegex(ValueError,'no define un mapa'):aplicar_catalogo_motor(c,ROOT)
 def test_no_modifica_eleccion_existente_sin_activarse(self):
  c=self.config();c['propulsion']['fuente_tsfc']='selectores';before=deepcopy(c)
  aplicar_catalogo_motor(c,ROOT);self.assertEqual(c,before)
if __name__=='__main__':unittest.main()
