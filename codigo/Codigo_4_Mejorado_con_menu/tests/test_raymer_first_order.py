"""Identidades de polar inicial; sin ajustar aeronaves ni ejecutar misión."""
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest

from ecuaciones.raymer import (aplicar_polar,cargar_catalogo,estimar,
    expandir_estrategia,inferir_polar_inicial,preparar_configuracion)

ROOT=Path(__file__).resolve().parents[1]


class PrimeraEstimacionCoherente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((ROOT/'validacion/reproduccion_747/config_747.json').read_text(encoding='utf-8-sig'))
        cls.geo=json.loads((ROOT/'validacion/reproduccion_747/geometria_747.json').read_text(encoding='utf-8-sig'))
        cls.catalogo=cargar_catalogo(ROOT)

    def prepare(self,edition='edicion_6',params=None,strategy='raymer_first_order'):
        cfg=deepcopy(self.base)
        for key in ('estimaciones','_opciones_estimacion','_entradas_manuales','_raymer_catalogo'):
            cfg.pop(key,None)
        opts={'activo':True,'edicion':edition,'clase':'jet_transport',
            'estrategia_aerodinamica':strategy,'entradas':{'mach_max':.9},'parametros':deepcopy(params or {})}
        saved=deepcopy(opts)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'opciones.json';path.write_text(json.dumps(opts),encoding='utf-8')
            content=path.read_bytes();cfg['estimaciones']={'archivo':str(path)}
            preparar_configuracion(cfg,ROOT)
            self.assertEqual(path.read_bytes(),content)
        self.assertEqual(opts,saved)
        return cfg

    def raw(self,cfg):
        return {'cd0':.03,'cd0_to':.05,'cd0_landing':.08,'cd0_approach':.07,
            'cd0_parasita':.025,'cd_excrescencias':.001,'delta_cd_onda':.004,
            'clmax_clean':1.4,'clmax_to':2.,'clmax_landing':2.6,'clmax_approach':2.4,
            'k':1/(math.pi*cfg['aerodinamica']['ar']*cfg['aerodinamica']['e'])}

    def test_identidad_sin_regresion_en_tres_geometrias(self):
        for ar,wet in ((7.5,5.7),(8.44505415162455,6.3),(11.2,6.8)):
            cd=.0026*wet;ld=15.5*math.sqrt(ar/wet)
            answer=inferir_polar_inicial(ar,cd,ld)
            # Las dos relaciones hacen que e no dependa de AR ni Swet/S.
            expected_e=4*.0026*15.5**2/math.pi
            self.assertAlmostEqual(answer['e_inferida'],expected_e,places=13)
            self.assertAlmostEqual(1/(2*math.sqrt(cd*answer['k_inferido'])),ld,places=12)
            self.assertAlmostEqual(1/(math.pi*ar*answer['e_inferida']),answer['k_inferido'],places=13)
            self.assertIn('algebraica',answer['metodo'])

    def test_datos_imposibles_no_se_recortan(self):
        for values in ((0,.02,20),(8.5,-.02,20),(8.5,.02,float('nan')),(8.5,.02,50)):
            with self.subTest(values=values),self.assertRaises(ValueError):
                inferir_polar_inicial(*values)

    def test_estrategia6_reproduce_las_dos_estimaciones_globales(self):
        cfg=self.prepare()
        result=aplicar_polar(self.raw(cfg),cfg,self.geo)
        ar=cfg['aerodinamica']['ar'];cd=.0026*6.3;ld=15.5*math.sqrt(ar/6.3)
        self.assertAlmostEqual(result['cd0'],cd,places=13)
        self.assertAlmostEqual(result['ld_max_efectivo_limpio'],ld,places=12)
        self.assertAlmostEqual(cfg['aerodinamica']['e'],4*.0026*15.5**2/math.pi,places=13)
        inferred=result['estimaciones_aplicadas']['aerodinamica.e']
        self.assertIsNone(inferred['edicion'])
        self.assertEqual(inferred['ediciones_datos'],['edicion_6'])
        self.assertEqual(inferred['metodo'],'inferencia_algebraica_primera_estimacion')
        self.assertEqual(result['delta_cd_onda'],0.)

    def test_e_publicada_sigue_disponible_como_alternativa_literal(self):
        independent=self.prepare(params={'aerodinamica.e':{'modo':'historico','correlacion':'oswald'}},strategy='raymer_cfe')
        coherent=self.prepare(params={'aerodinamica.e':{'modo':'historico','correlacion':'oswald'}})
        self.assertLess(independent['aerodinamica']['e'],.5)
        self.assertGreater(coherent['aerodinamica']['e'],.79)
        ignored=coherent['_opciones_estimacion']['estrategia_resuelta']['selecciones_ignoradas']
        self.assertIn('aerodinamica.e',ignored)
        direct=estimar('oswald',{'ar':68.4**2/554.,'sweep_le_deg':39.811336},catalogo=self.catalogo)
        self.assertLess(direct['valor'],.5)
        self.assertEqual(float(direct['fila_coeficientes']['coefficient']),4.61)

    def test_7_exige_manuales_sin_tablas6(self):
        for params in ({},{'aerodinamica.swet_s':{'modo':'manual','valor':6.1}},
            {'aerodinamica.swet_s':{'modo':'manual','valor':6.1},'aerodinamica.cfe':{'modo':'manual','valor':.0028}}):
            with self.subTest(params=params),self.assertRaisesRegex(ValueError,'manual explícita'):
                self.prepare('edicion_7',params)

    def test_7_manuales_infiere_e_sin_usar_oswald7_fuera_de_dominio(self):
        cfg=self.prepare('edicion_7',{
            'aerodinamica.swet_s':{'modo':'manual','valor':6.1},
            'aerodinamica.cfe':{'modo':'manual','valor':.0028},
            'aerodinamica.k_ld':{'modo':'manual','valor':15.}})
        state=aplicar_polar(self.raw(cfg),cfg,self.geo)
        self.assertAlmostEqual(state['cd0'],.0028*6.1,places=13)
        self.assertAlmostEqual(state['k'],1/(4*.0028*15**2*cfg['aerodinamica']['ar']),places=13)
        self.assertIsNone(state['estimaciones_aplicadas']['aerodinamica.e']['edicion'])
        self.assertFalse(any('edición 6' in w for w in state['advertencias']))
        deps=state['estimaciones_aplicadas']['aerodinamica.e']['dependencias']
        for key in ('aerodinamica.cfe','aerodinamica.swet_s','aerodinamica.k_ld'):
            self.assertEqual(deps[key]['metodo'],'manual')
            self.assertIsNone(deps[key]['edicion'])

    def test_ld_manual_sigue_necesitando_swet_por_ruta_cfe(self):
        cfg=self.prepare('edicion_7',{
            'aerodinamica.swet_s':{'modo':'manual','valor':6.1},
            'aerodinamica.cfe':{'modo':'manual','valor':.0026},
            'aerodinamica.ld_max':{'modo':'manual','valor':18.}})
        state=aplicar_polar(self.raw(cfg),cfg,self.geo)
        self.assertAlmostEqual(state['ld_max_efectivo_limpio'],18.,places=12)
        self.assertEqual(state['estimaciones_aplicadas']['aerodinamica.swet_s']['valor'],6.1)
        self.assertNotIn('aerodinamica.k_ld',state['estimaciones_aplicadas'])

    def test_despues_de_inferir_no_se_modifican_los_coeficientes_originales(self):
        cat_before=deepcopy(self.catalogo['_filas'])
        cfg=self.prepare()
        saved_e=cfg['aerodinamica']['e']
        apply=aplicar_polar(self.raw(cfg),cfg,self.geo)
        cl=math.sqrt(apply['cd0']/apply['k'])
        self.assertAlmostEqual(cl/(apply['cd0']+apply['k']*cl**2),apply['ld_max_efectivo_limpio'],places=12)
        self.assertEqual(cfg['aerodinamica']['e'],saved_e)
        self.assertEqual(self.catalogo['_filas'],cat_before)


if __name__=='__main__':unittest.main()
