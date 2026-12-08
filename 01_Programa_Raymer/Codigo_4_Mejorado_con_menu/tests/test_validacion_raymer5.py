"""Pruebas de independencia, geometría fija y polar efectiva de código5.

No ejecutan la misión ni el solver. Las pruebas de frontera aíslan la carga
de una aeronave fijada y la clasificación del diagnóstico de validación.
"""
from copy import deepcopy
import json
import math
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ecuaciones.aerodinamica import parametros_estado
from ecuaciones.atmosfera import G
from ecuaciones.geometria import dimensionar
from ecuaciones.raymer import cargar_catalogo
from motor_calculo.diagnostico5 import adjuntar
from motor_calculo.integrado5 import resolver5

ROOT=Path(__file__).resolve().parents[1]


class ValidezContextualRaymer5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((ROOT/'validacion/reproduccion_747/config_747.json').read_text(encoding='utf-8-sig'))
        cls.geometry=json.loads((ROOT/'validacion/reproduccion_747/geometria_747.json').read_text(encoding='utf-8-sig'))
        cls.model=json.loads((ROOT/'datos/modelo_componentes.json').read_text(encoding='utf-8-sig'))
        cls.catalog=cargar_catalogo(ROOT)

    def cfg(self):
        cfg=deepcopy(self.base)
        cfg.pop('estimaciones',None)
        cfg['version_modelo']='5.0'
        cfg['analisis']={'modo':'verificar_aeronave'}
        cfg['oei_ruta']={'activo':False}
        cfg['aeronave_fijada']={'mtow_kg':447695.,'superficie_alar_m2':554.,'envergadura_m':68.4,'longitud_m':76.25}
        cfg['propulsion'].update(modo_empuje='fijo',empuje_motor_sin_instalar_n=299800.)
        cfg['_modelo_componentes']=deepcopy(self.model)
        cfg['_geometria_actual']=deepcopy(self.geometry)
        cfg['_raymer_catalogo']=self.catalog
        cfg['referencias_comparacion']={**cfg['aeronave_fijada'],'oew_kg':220128.,'empuje_motor_sin_instalar_n':299800.,'capacidad_combustible_kg':191603.}
        return cfg

    def result(self,method):
        return {'mtow_kg':447695.,'geometria':deepcopy(self.geometry),
            'pesos':{'oew_vvip_kg':220128.,'metodo_oew':method},
            'mision':{'estados_trayectoria':[],'max_combustible_mision_kg':195000.,'segmentos':[]},
            'diagrama':{'ws_n_m2':[7000.],'curvas_tw':{'crucero_y_reservas':[.3]}},
            'punto_diseno':{'ws_n_m2':7000.,'tw':.31,'curva_actuacion_mas_exigente':'crucero_y_reservas'},
            'comprobaciones':[{'comprobacion':'Cierre','cumple':True,'valor':0.,'limite':1.}],
            'factible_comprobaciones_implementadas':True}

    def test_oew_raymer_se_identifica_como_prediccion_aunque_mtow_sea_fija(self):
        result=adjuntar(self.result('raymer_historico'),self.cfg(),{},ROOT,None)
        values={r['magnitud']:r for r in result['diagnostico5']['comparacion_747']}
        self.assertIn('entrada fija',values['mtow_kg']['rol'])
        self.assertIn('predicción histórica',values['oew_kg']['rol'])
        self.assertIn('independencia',values['oew_kg']['conclusion_admisible'])
        self.assertFalse(values['oew_kg']['validacion_independiente'])
        self.assertFalse(result['validacion_contextual']['comparaciones_son_validacion_independiente'])

    def test_oew_manual_y_ancla_no_son_validacion_independiente(self):
        manual=adjuntar(self.result('vacio_manual'),self.cfg(),{},ROOT,None)
        empty=next(r for r in manual['diagnostico5']['comparacion_747'] if r['magnitud']=='oew_kg')
        self.assertIn('impuesto',empty['rol'])
        anchored=adjuntar(self.result('componentes'),self.cfg(),{},ROOT,None)
        anchor=anchored['diagnostico5']['anclas_modelo'][0]
        self.assertEqual(anchor['oew_kg'],220128.)
        self.assertIn('747',anchor['nombre'])
        self.assertFalse(anchor['validacion_independiente'])
        self.assertEqual(anchored['validacion_contextual']['anclas_modelo'],[anchor])

    def test_capacidad_efectiva_no_se_sustituye_por_geometrica_mas_generosa(self):
        cfg=self.cfg();cfg['limites_aeronave']={'capacidad_combustible_kg':191603.}
        result=self.result('raymer_historico')
        result['geometria']['combustible']['capacidad_kg']=202614.
        result=adjuntar(result,cfg,{},ROOT,None)
        geometric,effective=result['diagnostico5']['capacidad_tanques']
        self.assertTrue(geometric['cumple'])
        self.assertFalse(effective['cumple'])
        self.assertEqual(effective['limite'],191603.)
        self.assertEqual(effective['tolerancia_numerica_kg'],max(.1,447695.*cfg['solver']['tolerancia_relativa']))

    def test_geometria_fija_no_evalua_longitud_manual_ignorada(self):
        cfg=self.cfg()
        cfg['_opciones_estimacion']={'activo':True,'edicion':'edicion_6','clase':'jet_transport',
            'parametros':{'geometria.longitud_fuselaje_m':{'modo':'manual','valor':1.}}}
        point={'ws_n_m2':447695.*G/554.,'tw':.3}
        model=SimpleNamespace(evaluar=lambda mass:55.)
        geometry=dimensionar(447695.,point,cfg,[{'longitud_m':50.}],model)
        self.assertEqual(geometry['fuselaje']['longitud_m'],76.25)
        self.assertNotIn('estimacion_longitud',geometry['fuselaje'])
        self.assertAlmostEqual(geometry['ala']['superficie_m2'],554.,places=12)

    def test_frontera_verificar_conserva_dimensiones_y_etiqueta_selectores_ignorados(self):
        cfg=self.cfg()
        cfg['aerodinamica']['ar']=9.5
        cfg['_opciones_estimacion']={'activo':True,'edicion':'edicion_6','clase':'jet_transport',
            'entradas':{'mach_max':.9},'parametros':{
                'aerodinamica.ar':{'modo':'manual','valor':9.5},
                'geometria.longitud_fuselaje_m':{'modo':'manual','valor':1.},
                'aerodinamica.e':{'modo':'historico','correlacion':'oswald'}}}
        cfg['estimaciones_resueltas']={'aerodinamica.ar':{'valor':9.5,'metodo':'manual'}}
        model=SimpleNamespace(evaluar=lambda mass:55.)
        with patch('motor_calculo.integrado5._finalizar',side_effect=lambda current,*args,**kwargs:current):
            closed=resolver5(cfg,{}, {'longitud':model,'oew':None},[],[{'longitud_m':50.}],[],ROOT)
        actual_ar=68.4**2/554.
        self.assertAlmostEqual(closed['aerodinamica']['ar'],actual_ar,places=12)
        self.assertEqual(closed['estimaciones_resueltas']['aerodinamica.ar']['metodo'],'entrada_aeronave_fijada')
        self.assertEqual(closed['estimaciones_resueltas']['geometria.longitud_fuselaje_m']['valor'],76.25)
        ignored=closed['estimaciones_ignoradas_por_aeronave_fijada']
        self.assertEqual(ignored['aerodinamica.ar']['seleccion_original']['valor'],9.5)
        self.assertEqual(ignored['geometria.longitud_fuselaje_m']['seleccion_original']['valor'],1.)
        self.assertEqual(closed['_opciones_estimacion']['parametros']['aerodinamica.ar']['modo'],'modelo_actual')
        le=math.atan(math.tan(math.radians(37.5))+(1-.28)/(actual_ar*(1+.28)))
        self.assertAlmostEqual(closed['aerodinamica']['e'],4.61*(1-.045*actual_ar**.68)*math.cos(le)**.15-3.1,places=12)
        self.assertEqual(cfg['_opciones_estimacion']['parametros']['aerodinamica.ar']['valor'],9.5)

    def test_ld_post_receptor_y_k_de_flaps_no_se_confunden_con_objetivo_limpio(self):
        cfg=self.cfg();cfg['aerodinamica']['e']=.85
        cfg['aerodinamica']['e_configuracion']={'to':.65,'landing':.6,'approach':.7}
        cfg['reabastecimiento']['delta_cd0_receptor']=.001
        cfg['_opciones_estimacion']={'activo':True,'edicion':'edicion_6','clase':'jet_transport',
            'parametros':{'aerodinamica.ld_max':{'modo':'manual','valor':20.},
                'aerodinamica.cd0':{'modo':'historico','correlacion':'cd0_desde_ldmax'}}}
        state=parametros_estado(cfg,11000.,.85,self.geometry)
        ar=cfg['aerodinamica']['ar']
        clean_k=1/(math.pi*ar*.85)
        expected_cd=1/(4*clean_k*20**2)+.001
        expected_ld=1/(2*math.sqrt(expected_cd*clean_k))
        self.assertAlmostEqual(state['cd0'],expected_cd,places=13)
        self.assertAlmostEqual(state['k'],clean_k,places=13)
        self.assertAlmostEqual(state['k_to'],1/(math.pi*ar*.65),places=13)
        self.assertAlmostEqual(state['k_landing'],1/(math.pi*ar*.6),places=13)
        self.assertAlmostEqual(state['ld_max_efectivo_limpio'],expected_ld,places=12)
        effective=state['diagnostico_raymer']['polar_efectiva']
        self.assertAlmostEqual(effective['ld_max_limpio'],expected_ld,places=12)
        self.assertLess(effective['ld_max_limpio'],20.)
        self.assertAlmostEqual(effective['e_equivalente_to'],.65,places=13)


if __name__=='__main__':unittest.main()
