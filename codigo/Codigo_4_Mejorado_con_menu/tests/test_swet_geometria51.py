"""Swet dinámico: oráculo de áreas, independencia de FF/Q y ausencia de cache."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest

from ecuaciones.first_order import first_order
from ecuaciones.raymer import (STATIC_PATHS,aplicar_polar,cargar_catalogo,contexto,
    expandir_estrategia,medir_swet_s_geometria,resolver_parametro,validar_opciones)

ROOT=Path(__file__).resolve().parents[1]


class SuperficieMojadaDinamica(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((ROOT/'validacion/reproduccion_747/config_747.json').read_text(encoding='utf-8-sig'))
        cls.catalogo=cargar_catalogo(ROOT)

    def cfg(self,edition='edicion_6'):
        cfg=deepcopy(self.base);cfg.pop('estimaciones',None)
        params={'aerodinamica.swet_s':{'modo':'manual','valor':99.}}
        if edition=='edicion_7':
            params.update({'aerodinamica.cfe':{'modo':'manual','valor':.0026},
                'aerodinamica.k_ld':{'modo':'manual','valor':15.5}})
        cfg['_opciones_estimacion']=expandir_estrategia({'activo':True,'edicion':edition,
            'clase':'jet_transport','estrategia_aerodinamica':'raymer_first_order',
            'origen_swet_s':'geometria_actual','entradas':{'mach_max':.9,'swet_s':88.},
            'parametros':params})
        cfg['_raymer_catalogo']=self.catalogo
        validar_opciones(cfg['_opciones_estimacion'],self.catalogo)
        return cfg

    def geo(self,s=100.):
        return {'ala':{'superficie_m2':s,'superficie_mojada_m2':2*s},
            'fuselaje':{'superficie_mojada_m2':400.},
            'superficies_detalle':{'horizontal':{'superficie_mojada_m2':80.},
                'vertical':{'superficie_mojada_m2':40.}},
            'nacelas':{'superficie_mojada_total_m2':30.}}

    def raw(self,cfg):
        return {'cd0':.03,'cd0_to':.05,'cd0_landing':.08,'cd0_approach':.07,
            'k':1/(math.pi*cfg['aerodinamica']['ar']*.85),
            'clmax_clean':1.4,'clmax_to':2.,'clmax_landing':2.6,'clmax_approach':2.4}

    def test_suma_cinco_partidas_y_no_cambia_por_ff_cf_o_q(self):
        geo=self.geo();saved=deepcopy(geo)
        a=medir_swet_s_geometria(geo)
        self.assertEqual(a['superficie_mojada_total_m2'],750.)
        self.assertEqual(a['valor'],7.5)
        self.assertIsNone(a['edicion'])
        geo['ala'].update(cf=.1,factor_forma=50.,factor_interferencia=100.)
        self.assertEqual(medir_swet_s_geometria(geo)['valor'],a['valor'])
        self.assertEqual(saved,self.geo())

    def test_layout_incompleto_no_subestima_areas_silenciosamente(self):
        geo=self.geo();del geo['superficies_detalle']['vertical']
        with self.assertRaisesRegex(ValueError,'geometría completa'):
            medir_swet_s_geometria(geo)

    def test_estatico_difiere_e_y_swet_sin_layout_y_ignora_manual(self):
        cfg=self.cfg()
        self.assertIsNone(resolver_parametro(cfg,'aerodinamica.swet_s'))
        self.assertIsNone(resolver_parametro(cfg,'aerodinamica.e'))
        ignored=cfg['_opciones_estimacion']['estrategia_resuelta']['selecciones_ignoradas']
        self.assertIn('aerodinamica.swet_s',ignored)
        self.assertIn('aerodinamica.e',STATIC_PATHS)

    def test_geometria_actual_sustituye_auxiliar_y_recalcula_cada_polar(self):
        cfg=self.cfg();saved=deepcopy(cfg)
        # Mismo fuselaje/colas/nacelas: al crecer el ala, r baja de7.5 a4.75.
        a=aplicar_polar(self.raw(cfg),cfg,self.geo(100.))
        b=aplicar_polar(self.raw(cfg),cfg,self.geo(200.))
        c=aplicar_polar(self.raw(cfg),cfg,self.geo(100.))
        self.assertAlmostEqual(a['cd0'],.0026*7.5,places=14)
        self.assertAlmostEqual(b['cd0'],.0026*4.75,places=14)
        self.assertGreater(b['ld_max_efectivo_limpio'],a['ld_max_efectivo_limpio'])
        self.assertEqual(a['cd0'],c['cd0'])
        self.assertEqual(cfg,saved)
        trace=b['estimaciones_aplicadas']['aerodinamica.swet_s']
        self.assertEqual(trace['metodo'],'geometria_actual_hipotesis')
        self.assertEqual(trace['superficie_referencia_m2'],200.)

    def test_7_usa_geometria_y_manuales_sin_heredar_tabla6(self):
        cfg=self.cfg('edicion_7')
        p=aplicar_polar(self.raw(cfg),cfg,self.geo())
        deps=p['estimaciones_aplicadas']['aerodinamica.e']['dependencias']
        self.assertEqual(deps['aerodinamica.swet_s']['metodo'],'geometria_actual_hipotesis')
        self.assertNotIn('edicion_6',p['estimaciones_aplicadas']['aerodinamica.e']['ediciones_datos'])
        self.assertAlmostEqual(p['cd0'],.0026*7.5,places=14)

    def test_auxiliar_local_no_sobrescribe_swet_geometrico(self):
        cfg=self.cfg()
        cfg['_opciones_estimacion']['parametros']['aerodinamica.cd0']['entradas']={'swet_s':6.3}
        with self.assertRaisesRegex(ValueError,'auxiliar swet_s'):
            aplicar_polar(self.raw(cfg),cfg,self.geo())

    def test_polar_sin_layout_no_reutiliza_auxiliar_ni_marcador_historico(self):
        cfg=self.cfg()
        with self.assertRaisesRegex(ValueError,'requiere layout completo'):
            aplicar_polar(self.raw(cfg),cfg)

    def test_firstorder_sin_layout_rechaza_y_con_layout_declara_razon_congelada(self):
        cfg=self.cfg();cfg['mision'].update(alcance_nmi=500.,alcance_total_destino_nmi=500.)
        cfg['masas']['payload_kg']=30000.
        with self.assertRaisesRegex(ValueError,'sin layout'):
            first_order(ROOT,cfg,[],{'tsfc_crucero_h_inv':.5})
        answer=first_order(ROOT,cfg,[],{'tsfc_crucero_h_inv':.5},geometry=self.geo())
        self.assertTrue(answer['hipotesis']['razon_swet_layout_congelada'])
        self.assertEqual(answer['estrategia_resuelta']['origen_swet_s'],'geometria_actual')
        self.assertAlmostEqual(answer['cd0_base_limpia'],.0026*7.5,places=14)
        self.assertNotIn('_geometria_actual',cfg)


if __name__=='__main__':unittest.main()
