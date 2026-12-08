"""Oráculos y contratos de fuentes/estrategias; no ejecuta el cierre MTOW."""
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest

from ecuaciones.raymer import (aplicar_polar, cargar_catalogo, contexto,
    diagnosticar_raymer, estimar, expandir_estrategia, preparar_configuracion)

ROOT=Path(__file__).resolve().parents[1]


class EstrategiasRaymer5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogo=cargar_catalogo(ROOT)
        cls.base=json.loads((ROOT/'validacion/reproduccion_747/config_747.json').read_text(encoding='utf-8-sig'))
        cls.geometry=json.loads((ROOT/'validacion/reproduccion_747/geometria_747.json').read_text(encoding='utf-8-sig'))

    def cfg(self):
        cfg=deepcopy(self.base)
        for key in ('estimaciones','_opciones_estimacion','_entradas_manuales','_raymer_catalogo'):
            cfg.pop(key,None)
        return cfg

    def opts(self,strategy='por_parametro',edition='edicion_6',params=None):
        return {'activo':True,'edicion':edition,'clase':'jet_transport',
            'estrategia_aerodinamica':strategy,'entradas':{'mach_max':.9},
            'parametros':deepcopy(params or {})}

    def prepare(self,opts,cfg=None):
        cfg=self.cfg() if cfg is None else cfg
        original=deepcopy(opts)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'options.json'
            path.write_text(json.dumps(opts),encoding='utf-8')
            content=path.read_bytes()
            cfg['estimaciones']={'archivo':str(path)}
            preparar_configuracion(cfg,ROOT)
            self.assertEqual(path.read_bytes(),content)
        self.assertEqual(opts,original)
        return cfg

    def raw(self,cfg):
        return {'cd0':.030,'cd0_parasita':.025,'cd_excrescencias':.001,
            'delta_cd_onda':.004,'cd0_to':.050,'cd0_landing':.080,'cd0_approach':.070,
            'clmax_clean':1.4,'clmax_to':2.0,'clmax_landing':2.6,'clmax_approach':2.4,
            'k':1/(math.pi*cfg['aerodinamica']['ar']*cfg['aerodinamica']['e']),
            'desglose_resistencia':[{'grupo':'oráculo','cd0':.025}], 'advertencias':[]}

    def test_por_parametro_no_cambia_elecciones(self):
        opts=self.opts(params={'aerodinamica.cd0':{'modo':'manual','valor':.02}})
        self.assertEqual(expandir_estrategia(opts),opts)
        self.assertIsNot(expandir_estrategia(opts),opts)

    def test_actual_desactiva_resistencia_pero_preserva_ar_y_clmax(self):
        opts=self.opts('actual',params={
            'aerodinamica.cd0':{'modo':'manual','valor':.02},
            'aerodinamica.cfe':{'modo':'manual','valor':.003},
            'aerodinamica.ar':{'modo':'manual','valor':9.2},
            'aerodinamica.clmax_landing':{'modo':'manual','valor':2.9}})
        expanded=expandir_estrategia(opts)
        self.assertEqual(expanded['parametros']['aerodinamica.cd0']['modo'],'modelo_actual')
        self.assertEqual(expanded['parametros']['aerodinamica.cfe']['modo'],'modelo_actual')
        self.assertEqual(expanded['parametros']['aerodinamica.ar']['valor'],9.2)
        self.assertEqual(expanded['parametros']['aerodinamica.clmax_landing']['valor'],2.9)
        self.assertIn('aerodinamica.cd0',expanded['estrategia_resuelta']['selecciones_ignoradas'])
        self.assertEqual(expandir_estrategia(expanded),expanded)
        self.assertEqual(opts['parametros']['aerodinamica.cd0']['modo'],'manual')

    def test_cfe6_usa_tabla_y_lectura747_sin_sumar_buildup(self):
        cfg=self.prepare(self.opts('raymer_cfe',params={'aerodinamica.e':{'modo':'manual','valor':.85}}))
        state=aplicar_polar(self.raw(cfg),cfg,self.geometry,mach=.85,h_m=11000.)
        self.assertAlmostEqual(state['cd0'],.0026*6.3,places=13)
        self.assertAlmostEqual(state['cd0_to'],.0026*6.3+.02,places=13)
        self.assertEqual(state['delta_cd_onda'],0.)
        self.assertEqual(state['cd_excrescencias'],0.)
        deps=state['estimaciones_aplicadas']['aerodinamica.cd0']['dependencias']
        self.assertEqual(deps['aerodinamica.cfe']['edicion'],'edicion_6')
        self.assertEqual(deps['aerodinamica.swet_s']['incertidumbre_lectura_y'],.1)
        self.assertIn('lectura visual',deps['aerodinamica.swet_s']['tipo_incertidumbre'])

    def test_ld6_cierra_identidad_con_el_k_limpio_efectivo(self):
        cfg=self.prepare(self.opts('raymer_ld'))
        state=aplicar_polar(self.raw(cfg),cfg,self.geometry)
        ar=cfg['aerodinamica']['ar']
        expected_ld=15.5*math.sqrt(ar/6.3)
        expected_cd=1/(4*state['k']*expected_ld**2)
        self.assertAlmostEqual(state['cd0'],expected_cd,places=13)
        self.assertAlmostEqual(state['ld_max_efectivo_limpio'],expected_ld,places=12)
        self.assertEqual(state['estimaciones_aplicadas']['aerodinamica.k_ld']['valor'],15.5)

    def test_edicion7_no_completa_tablas_ausentes(self):
        for strategy in ('raymer_cfe','raymer_ld'):
            with self.subTest(strategy=strategy),self.assertRaisesRegex(ValueError,'manual explícita'):
                self.prepare(self.opts(strategy,'edicion_7'))
        with self.assertRaisesRegex(ValueError,'k_ld'):
            self.prepare(self.opts('raymer_ld','edicion_7',{
                'aerodinamica.swet_s':{'modo':'manual','valor':6.1}}))

    def test_edicion7_cfe_manuales_son_hipotesis_no_tablas(self):
        cfg=self.prepare(self.opts('raymer_cfe','edicion_7',{
            'aerodinamica.e':{'modo':'manual','valor':.82},
            'aerodinamica.swet_s':{'modo':'manual','valor':6.1},
            'aerodinamica.cfe':{'modo':'manual','valor':.0028}}))
        state=aplicar_polar(self.raw(cfg),cfg,self.geometry)
        self.assertAlmostEqual(state['cd0'],.0028*6.1,places=13)
        deps=state['estimaciones_aplicadas']['aerodinamica.cd0']['dependencias']
        self.assertEqual(deps['aerodinamica.cfe']['metodo'],'manual')
        self.assertIsNone(deps['aerodinamica.cfe']['edicion'])
        self.assertEqual(state['estimaciones_aplicadas']['aerodinamica.cd0']['edicion'],'edicion_7')

    def test_edicion7_ld_exige_kld_manual_y_respeta_valor(self):
        cfg=self.prepare(self.opts('raymer_ld','edicion_7',{
            'aerodinamica.e':{'modo':'manual','valor':.82},
            'aerodinamica.swet_s':{'modo':'manual','valor':6.1},
            'aerodinamica.k_ld':{'modo':'manual','valor':16.}}))
        state=aplicar_polar(self.raw(cfg),cfg,self.geometry)
        expected=16*math.sqrt(cfg['aerodinamica']['ar']/6.1)
        self.assertAlmostEqual(state['ld_max_efectivo_limpio'],expected,places=12)
        self.assertEqual(state['estimaciones_aplicadas']['aerodinamica.ld_max']['k_ld_usado'],16.)

    def test_ld_manual_es_alternativa_a_swet_y_kld_tambien_en7(self):
        cfg=self.prepare(self.opts('raymer_ld','edicion_7',{
            'aerodinamica.e':{'modo':'manual','valor':.82},
            'aerodinamica.ld_max':{'modo':'manual','valor':20.}}))
        state=aplicar_polar(self.raw(cfg),cfg,self.geometry)
        self.assertAlmostEqual(state['ld_max_efectivo_limpio'],20.,places=12)
        self.assertNotIn('aerodinamica.swet_s',state['estimaciones_aplicadas'])
        self.assertNotIn('aerodinamica.k_ld',state['estimaciones_aplicadas'])

    def test_oswald7_barrido_falla_en_carga_antes_del_solver(self):
        with self.assertRaisesRegex(ValueError,'LE>30'):
            self.prepare(self.opts('raymer_cfe','edicion_7',{
                'aerodinamica.swet_s':{'modo':'manual','valor':6.1},
                'aerodinamica.cfe':{'modo':'manual','valor':.0028}}))

    def test_cd0_manual_es_limpio_y_onda_solo_opt_in(self):
        for include in (False,True):
            cfg=self.prepare(self.opts(params={'aerodinamica.cd0':{
                'modo':'manual','valor':.02,'incluir_onda_modelo_actual':include}}))
            raw=self.raw(cfg)
            saved=deepcopy(raw)
            state=aplicar_polar(raw,cfg,self.geometry)
            wave=.004 if include else 0.
            self.assertAlmostEqual(state['cd0'],.02+wave,places=13)
            self.assertAlmostEqual(state['cd0_to'],.04+wave,places=13)
            self.assertEqual(state['cd0_base_limpia'],.02)
            self.assertEqual(state['cd_excrescencias'],0.)
            self.assertEqual(raw,saved)

    def test_ld_efectivo_tras_receptor_no_se_confunde_con_objetivo(self):
        cfg=self.prepare(self.opts('raymer_ld',params={'aerodinamica.e':{'modo':'manual','valor':.85}}))
        state=aplicar_polar(self.raw(cfg),cfg,self.geometry)
        target=state['ld_max_efectivo_limpio']
        state['cd0']+=.001
        state['delta_cd0_receptor']=.001
        report=diagnosticar_raymer(cfg,self.geometry,state,mach=.85,h_m=11000.)
        expected=1/(2*math.sqrt(state['cd0']*state['k']))
        self.assertAlmostEqual(report['polar_efectiva']['ld_max_limpio'],expected,places=13)
        self.assertLess(expected,target)
        self.assertEqual(report['polar_efectiva']['ld_max_objetivo_base'],target)
        self.assertFalse(report['validacion_fisica'])

    def test_auxiliar_e_o_ar_no_puede_falsear_la_polar(self):
        for aux in ({'ar':5.},{'e':.5}):
            cfg=self.prepare(self.opts(params={
                'aerodinamica.ld_max':{'modo':'manual','valor':20.},
                'aerodinamica.cd0':{'modo':'historico','correlacion':'cd0_desde_ldmax','entradas':aux}}))
            with self.subTest(aux=aux),self.assertRaisesRegex(ValueError,'no corresponde'):
                aplicar_polar(self.raw(cfg),cfg,self.geometry)

    def test_mach_max_no_se_sustituye_por_crucero(self):
        data=contexto(self.cfg(),geometry=self.geometry)
        self.assertIsNone(data['mach_max'])
        with self.assertRaisesRegex(ValueError,'mach_max'):
            estimar('tw_referencia',data,catalogo=self.catalogo)

    def test_oswald6_no_recorta_el_resultado_bajo_del747(self):
        ar=68.4**2/554.
        cr=2*554/(68.4*(1+.28))
        ct=.28*cr
        lead_offset=.5*68.4*math.tan(math.radians(37.5))+.25*(cr-ct)
        sweep=math.degrees(math.atan2(lead_offset,68.4/2))
        expected=4.61*(1-.045*ar**.68)*math.cos(math.radians(sweep))**.15-3.1
        answer=estimar('oswald',{'ar':ar,'sweep_le_deg':sweep},catalogo=self.catalogo)
        self.assertAlmostEqual(answer['valor'],expected,places=13)
        self.assertAlmostEqual(answer['valor'],.48027,places=5)
        self.assertEqual(float(answer['fila_coeficientes']['coefficient']),4.61)
        self.assertEqual(float(answer['fila_coeficientes']['offset']),-3.1)
        self.assertTrue(any('no es un límite' in w for w in answer['advertencias']))
        self.assertIn('no es una correlación de e con flaps',answer['configuracion_fuente'])

    def test_oswald6_interpolacion_conserva_ambas_filas_reales(self):
        answer=estimar('oswald',{'ar':8.5,'sweep_le_deg':15.},catalogo=self.catalogo)
        straight=1.78*(1-.045*8.5**.68)-.64
        swept30=4.61*(1-.045*8.5**.68)*math.cos(math.radians(30.))**.15-3.1
        self.assertAlmostEqual(answer['valor'],(straight+swept30)/2,places=13)
        self.assertEqual(answer['fraccion_interpolacion_flecha'],.5)
        rows=answer['filas_coeficientes_interpolacion']
        self.assertEqual(float(rows['recta']['coefficient']),1.78)
        self.assertEqual(float(rows['barrida_evaluada_a_30_deg']['coefficient']),4.61)

    def test_rugosidad_si_conversion_y_errata_no_silenciosa(self):
        smooth=estimar('rugosidad',{},clase='smooth_paint',catalogo=self.catalogo)
        self.assertEqual(smooth['unidad'],'m')
        self.assertAlmostEqual(smooth['valor'],6.34e-6,places=14)
        self.assertLess(abs(smooth['valor']/(2.08e-5*.3048)-1),.001)
        with self.assertRaisesRegex(ValueError,'inconsistente'):
            estimar('rugosidad',{},clase='smooth_molded_composite',catalogo=self.catalogo)
        converted=estimar('rugosidad',{'usar_conversion_fps':True},clase='smooth_molded_composite',catalogo=self.catalogo)
        self.assertAlmostEqual(converted['valor'],7e-6*.3048,places=14)
        self.assertEqual(float(converted['fila_coeficientes']['k_m']),.52e-6)

    def test_fuentes7_conservan_pagina_y_nivel_secundario(self):
        answer=estimar('fraccion_vacio_refinada',{'mtow_kg':400000,'ar':8.5,'tw':.3,'ws_n_m2':7000,'mach_max':.9},'edicion_7',catalogo=self.catalogo)
        self.assertEqual(str(answer['pagina']),'154')
        self.assertEqual(str(answer['pagina_pdf']),'3')
        self.assertTrue(any('layout' in w for w in answer['advertencias']))
        low=estimar('oswald',{'ar':9.5,'sweep_le_deg':28.},'edicion_7',catalogo=self.catalogo)
        self.assertEqual(low['pagina_pdf'],11)
        self.assertIn('apunte',low['fuente']['nivel_evidencia'])


if __name__=='__main__': unittest.main()
