import math
import unittest
from pathlib import Path
from copy import deepcopy
from motor_calculo.solver import cargar
from ecuaciones.propulsion import MapaMotor
from ecuaciones.campo import campo_compensado,tw_campo

ROOT=Path(__file__).resolve().parents[1]

class Campo(unittest.TestCase):
    def setUp(self):
        self.c=cargar(ROOT)[0]
        self.m=MapaMotor(ROOT/'datos/mapa_motor.csv')

    def test_equilibrio_y_respuesta(self):
        r=campo_compensado(7000,.35,self.c,self.m,200)
        self.assertTrue(r['equilibrado'])
        self.assertLess(abs(r['residuo_equilibrio_m']),.01)
        self.assertLess(r['v1_m_s'],r['vlof_m_s'])
        self.assertGreater(campo_compensado(7000,.30,self.c,self.m)['total_m'],r['total_m'])
        weak=deepcopy(self.c);weak['aeropuerto']['mu_frenada']*=.7
        self.assertGreater(campo_compensado(7000,.35,weak,self.m)['total_m'],campo_compensado(7000,.35,self.c,self.m)['total_m'])

    def test_falta_empuje_y_discretizacion(self):
        self.assertFalse(math.isfinite(campo_compensado(7000,.05,self.c,self.m)['total_m']))
        a=campo_compensado(7000,.35,self.c,self.m,100)
        b=campo_compensado(7000,.35,self.c,self.m,400)
        self.assertLess(abs(a['total_m']-b['total_m'])/b['total_m'],.003)

    def test_pista_mas_corta(self):
        c=deepcopy(self.c);c['aeropuerto']['pista_to_m']*=.8
        self.assertGreater(tw_campo(7000,c,self.m),tw_campo(7000,self.c,self.m))

if __name__=='__main__': unittest.main()
