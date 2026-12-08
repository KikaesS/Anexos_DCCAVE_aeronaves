"""Fuerzas de suelo y búsqueda VEF sin ventanas arbitrarias ni ajuste a Boeing."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest

from ecuaciones.atmosfera import G
from ecuaciones.campo import limitar_cl_suelo,campo_compensado
from ecuaciones.actuaciones import despegue

ROOT=Path(__file__).resolve().parents[1]


class ConstantMap:
    def evaluar(self,h,mach):return 1.,.5


class CampoSuelo51(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        self.cfg['aerodinamica'].update(metodo='prescrito',ar=8.,e=.85,cd0_to=.04,
            clmax_to=2.4,delta_cd_tren_to=0.)
        self.cfg['reabastecimiento']['delta_cd0_receptor']=0.
        self.cfg['propulsion'].update(numero_motores=2,cd0_motor_parado=.003,cd0_trim_oei=0.,
            limite_tiempo_takeoff_s=300.,limite_tiempo_takeoff_oei_s=600.)
        self.cfg['aeropuerto'].update(altitud_m=0.,delta_isa_k=0.,cl_rodaje=.7,
            factor_vlof_vs=1.12,factor_v2_vs=1.2,mu_rodaje=.02,mu_frenada=.3,
            cl_frenada=.25,reaccion_fallo_s=2.,margen_adicional_stop_s=2.)
        self.map=ConstantMap()

    def test_fuerza_normal_no_negativa_y_drag_para_misma_sustentacion(self):
        ws=7000.;clmax=2.4;q=1.12**2*ws/clmax;requested=.9*clmax
        self.assertAlmostEqual(q*requested/ws,1.129,places=3)
        cl=limitar_cl_suelo(requested,q,ws)
        self.assertAlmostEqual(q*cl/ws,1.,places=14)
        self.assertAlmostEqual(cl,clmax/(1.12**2),places=14)
        k=1/(math.pi*8*.85)
        physical=q*(.04+k*cl*cl)/ws
        phantom=q*(.04+k*requested*requested)/ws
        self.assertLess(physical,phantom)
        # CL negativo no se trunca: sustentación hacia abajo aumenta normal.
        self.assertEqual(limitar_cl_suelo(-.2,q,ws),-.2)
        self.assertEqual(limitar_cl_suelo(.7,0.,ws),.7)

    def test_campo_y_despegue_comparten_cierre_suelo_lift_peso(self):
        for r in (campo_compensado(7000.,.30,self.cfg,self.map,320),
                  despegue(7000.,.30,self.cfg,self.map,320)):
            self.assertTrue(math.isfinite(r['total_m']))
            self.assertGreater(r['max_sustentacion_solicitada_sobre_peso_suelo'],1.1)
            self.assertLessEqual(r['max_sustentacion_sobre_peso_suelo'],1.)
            self.assertGreaterEqual(r['min_normal_sobre_peso_suelo'],0.)
            self.assertGreater(r['subpasos_cl_suelo_limitado'],0)

    def test_ventana_tardia_vef_mayor095_no_se_pierde(self):
        # Dos motores, poco exceso OEI y CLmandado que excedía W al final.
        # La ley antigua daba inf; tras cerrar fuerzas existe equilibrio tardío.
        r=campo_compensado(7000.,.24,self.cfg,self.map,640)
        self.assertGreater(r['gradiente_oei'],0.)
        self.assertTrue(math.isfinite(r['total_m']))
        self.assertTrue(r['equilibrado'])
        self.assertGreater(r['vef_m_s'],.95*r['vlof_m_s'])
        self.assertLess(r['vef_m_s'],r['v1_m_s'])
        self.assertLess(r['v1_m_s'],r['vlof_m_s'])
        self.assertLess(abs(r['residuo_equilibrio_m']),.01)
        self.assertIsNone(r['causa_no_solucion'])

    def test_no_se_fabrica_solucion_si_oei_no_puede_llegar_vlof(self):
        r=campo_compensado(7000.,.06,self.cfg,self.map,320)
        self.assertFalse(math.isfinite(r['total_m']))
        self.assertFalse(r['equilibrado'])
        self.assertIn('Aceleración OEI no positiva',r['causa_no_solucion'])

    def test_reaccion_cero_sin_salto_de_velocidad(self):
        self.cfg['aeropuerto']['reaccion_fallo_s']=0.
        r=campo_compensado(7000.,.30,self.cfg,self.map,320)
        self.assertTrue(math.isfinite(r['total_m']))
        self.assertEqual(r['distancia_reaccion_m'],0.)
        self.assertEqual(r['vef_m_s'],r['v1_m_s'])

    def test_refinar_no_oculta_singularidad_del_ultimo_tramo(self):
        a=campo_compensado(7000.,.24,self.cfg,self.map,160)
        b=campo_compensado(7000.,.24,self.cfg,self.map,640)
        self.assertTrue(math.isfinite(a['total_m']) and math.isfinite(b['total_m']))
        self.assertLess(abs(a['total_m']/b['total_m']-1),.005)


if __name__=='__main__':unittest.main()
