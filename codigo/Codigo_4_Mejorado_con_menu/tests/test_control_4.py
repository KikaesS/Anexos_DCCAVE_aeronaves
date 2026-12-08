"""Conservación, cargas y eventos interiores de CG/trim; sin validación CFD."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest

from ecuaciones.control import trimar, combustible_por_tanques, evaluar
from ecuaciones.geometria import dimensionar
from ecuaciones.aerodinamica import buildup
from ecuaciones.pesos import masas
from ecuaciones.regresiones import Potencial

ROOT=Path(__file__).resolve().parents[1]


class Control(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        self.cfg['control'].update(incidencia_h_min_deg=0.,incidencia_h_max_deg=0.,consumo_tanques='central_primero')
        self.cfg['combustible']['densidad_kg_m3']=800.
        self.cfg['geometria']['brazo_horizontal_m']=29.
        self.cfg['control']['x_tanque_ala_mac']=.4
        self.cfg['control']['x_tanque_central_mac']=.55
        self.geometry={'ala':{'superficie_m2':100.,'mac_m':5.,'x_lemac_m':20.},
                       'empenajes':{'horizontal_m2':25.},'fuselaje':{'longitud_m':50.},
                       'combustible':{'alas_util_m3':100.,'central_util_m3':20.}}
        self.weight={'oew_vvip_kg':100000.,'payload_kg':10000.,
                     'componentes':[{'grupo':'Vacío de ejemplo','masa_kg':100000.,'x_m':25.}],
                     'vacio_sin_crew_kg':100000.,'crew_real_kg':0.,'interior_adicional_kg':0.,
                     'sistemas_adicionales_kg':0.,'redundancia_adicional_kg':0.}
        self.mission={'combustible_vuelo_kg':90000.,'combustible_inicial_kg':90000.,
                      'combustible_destino_kg':20000.,'trip_kg':70000.,'segmentos':[]}
        self.params={**self.cfg['estabilidad'],**self.cfg['control']}

    def evaluate(self,mission=None,geometry=None,cfg=None):
        return evaluar(cfg or self.cfg,geometry or self.geometry,self.weight,mission or self.mission,200000.,{'ws_n_m2':7000.,'tw':.35})

    def test_trim_conserva_lift_y_momento_para_cargas_extremas(self):
        for cl in (.35,.7,1.2):
            for cg in (.05,.25,.5):
                r=trimar(cl,cg,.25,5.8,self.params,-.06)
                self.assertAlmostEqual(r['cl_ala']+.9*.25*r['cl_cola'],cl,places=12)
                # Ecuación de momentos independiente, tomando momentos en CG.
                moment=-.06+(cg-.25)*r['cl_ala']-.9*.25*(.25+5.8-cg)*r['cl_cola']
                self.assertAlmostEqual(moment,0.,places=12)
                self.assertLess(abs(r['residuo_sustentacion']),1e-12)
                self.assertLess(abs(r['residuo_momento']),1e-12)

    def test_cg_delantero_exige_mas_elevador_con_estabilizador_fijo(self):
        forward=trimar(.7,.05,.25,5.8,self.params,-.06)
        middle=trimar(.7,.25,.25,5.8,self.params,-.06)
        self.assertLess(forward['cl_cola'],middle['cl_cola'])
        self.assertGreater(abs(forward['elevador_deg']),abs(middle['elevador_deg']))
        self.assertEqual(forward['incidencia_h_deg'],0.)

    def test_tanques_conservan_fuel_y_vacian_central_primero(self):
        for fuel in (0.,20000.,70000.,85000.,90000.):
            tanks=combustible_por_tanques(fuel,self.geometry,self.cfg)
            self.assertAlmostEqual(sum(r['masa_kg'] for r in tanks),fuel)
        high=combustible_por_tanques(90000.,self.geometry,self.cfg)
        lower=combustible_por_tanques(85000.,self.geometry,self.cfg)
        low=combustible_por_tanques(70000.,self.geometry,self.cfg)
        self.assertEqual(high[0]['masa_kg'],lower[0]['masa_kg'])
        self.assertEqual(high[1]['masa_kg']-lower[1]['masa_kg'],5000.)
        self.assertEqual(low[1]['masa_kg'],0.)
        proportional=deepcopy(self.cfg);proportional['control']['consumo_tanques']='proporcional'
        prop=combustible_por_tanques(70000.,self.geometry,proportional)
        self.assertGreater(prop[1]['masa_kg'],0.)

    def test_cg_lleno_vacio_y_cargas_sin_doble_conteo(self):
        cases={r['caso']:r for r in self.evaluate()['casos_cg']}
        full=cases['nominal / despegue'];empty=cases['nominal / sin fuel util']
        px=self.cfg['estabilidad']['x_payload_fraccion_lf']*50.
        expected_empty=(100000.*25.+10000.*px)/110000.
        expected_full=(100000.*25.+10000.*px+80000.*22.+10000.*22.75)/200000.
        self.assertAlmostEqual(empty['x_cg_m'],expected_empty)
        self.assertAlmostEqual(full['x_cg_m'],expected_full)
        self.assertEqual(full['masa_kg'],200000.)
        self.assertEqual(empty['masa_kg'],110000.)
        self.assertEqual(cases['sin payload / despegue']['masa_kg'],190000.)
        self.assertNotEqual(full['x_cg_m'],empty['x_cg_m'])

    def test_override_lemac_consistente_en_tanques_y_cg_mac(self):
        geometry=deepcopy(self.geometry);geometry['ala']['x_lemac_m']=18.
        tanks=combustible_por_tanques(90000.,geometry,self.cfg)
        self.assertEqual(tanks[0]['x_m'],20.)
        self.assertEqual(tanks[1]['x_m'],20.75)
        cases={r['caso']:r for r in self.evaluate(geometry=geometry)['casos_cg']}
        full=cases['nominal / despegue']
        self.assertAlmostEqual(full['x_cg_mac'],(full['x_cg_m']-18.)/5.)

    def test_contacto_incluye_maximo_interior_y_cambio_de_tanque(self):
        mission=deepcopy(self.mission)
        mission.update(combustible_vuelo_kg=70000.,combustible_inicial_kg=70000.,combustible_destino_kg=75000.,trip_kg=10000.,
                       segmentos=[{'segmento':'Contacto','masa_inicio_kg':180000.,'masa_fin_kg':185000.}],
                       estados_trayectoria=[{'segmento':'Contacto','masa_kg':200000.,'combustible_kg':90000.},
                                            {'segmento':'Contacto','masa_kg':185000.,'combustible_kg':75000.}],
                       max_masa_vuelo_kg=200000.)
        cases=self.evaluate(mission)['casos_cg']
        nominal=[r for r in cases if r['caso'].startswith('nominal / ')]
        self.assertIn(90000.,[r['fuel_kg'] for r in nominal])
        self.assertIn(80000.,[r['fuel_kg'] for r in nominal])
        interior=next(r for r in nominal if r['caso']=='nominal / máximo fuel de trayectoria')
        self.assertEqual(interior['masa_kg'],200000.)

    def test_mayor_cola_realimenta_oew_y_resistencia(self):
        cfg=deepcopy(self.cfg);cfg['masas']['metodo_oew']='componentes'
        cfg['aerodinamica']['metodo']='buildup'
        point={'ws_n_m2':7000.,'tw':.35};zones=[{'longitud_m':54.}]
        length=Potencial('longitud de ejemplo',74.,.3,400000.)
        geometry=dimensionar(400000.,point,cfg,zones,length)
        w=masas(400000.,cfg,None,geometry)
        drag=buildup(geometry,cfg,11000.,.85)
        larger=deepcopy(cfg);larger['geometria']['vh']*=1.2
        larger_geometry=dimensionar(400000.,point,larger,zones,length)
        larger_weight=masas(400000.,larger,None,larger_geometry)
        larger_drag=buildup(larger_geometry,larger,11000.,.85)
        self.assertGreater(larger_geometry['empenajes']['horizontal_m2'],geometry['empenajes']['horizontal_m2'])
        self.assertGreater(larger_weight['oew_vvip_kg'],w['oew_vvip_kg'])
        self.assertGreater(larger_drag['cd0'],drag['cd0'])


if __name__=='__main__':
    unittest.main()
