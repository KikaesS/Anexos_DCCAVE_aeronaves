"""Regresiones de cumplimiento entre perfil, ratings, misión y resultado final."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from ecuaciones.atmosfera import G
from ecuaciones.trayectoria import integrar_trayectoria
from ecuaciones.mision import calcular_mision_4
from ecuaciones.oei_ruta import analizar_oei
from motor_calculo.integrado5 import (_finalizar,_cobertura_rating,
                                       _incorporar_requisito_oei)

ROOT=Path(__file__).resolve().parents[1]


class ConstantMap:
    h=[0.,6000.,12000.]
    m=[0.,.9]
    def evaluar(self,h,mach):return .8,.5


def segment(name,kind='trayectoria',**kwargs):
    return dict(nombre=name,tipo=kind,grupo='mision',altitud_m=6000.,mach=.6,**kwargs)


class IntegracionTrayectoria5(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        self.cfg['version_modelo']='5.0'
        self.cfg['aerodinamica'].update(metodo='prescrito',cd0=.02,e=.85,ar=8.5)
        self.cfg['reabastecimiento']['delta_cd0_receptor']=0.
        self.cfg['propulsion'].update(numero_motores=4,factor_max_continuo=.9,
            limite_tiempo_takeoff_s=300.,cd0_motor_parado=.003,cd0_trim_oei=.002)
        self.cfg['mision'].update(alcance_nmi=1.,paso_integracion_s=25.,
            contingencia_fraccion_trip=0.,reserva_final_kg=1000.,taxi_previo_kg=0.)
        self.cfg['control']['activo']=False
        self.cfg['oei_ruta']=dict(altitudes_m=[0.,6000.,12000.],simular_descenso=False)
        self.cfg['seleccion']['tw_min']=.4
        self.map=ConstantMap()

    def mission(self,segments,**kw):
        return calcular_mision_4(120000.,6000.,self.cfg,segments,self.map,
            masa_seca_kg=100000.,combustible_inicial_kg=20000.,
            comprobar_limites=False,permitir_deficit_diagnostico=True,**kw)

    def test_rating_takeoff_no_reinicia_reloj_entre_filas(self):
        profile=[segment('TO uno',duracion_s=200.,rating_motor='takeoff'),
                 segment('TO dos',duracion_s=200.,rating_motor='takeoff'),
                 segment('Cruise','crucero',valor=1.)]
        result=self.mission(profile)
        second=[s for s in result['estados_trayectoria'] if s['segmento']=='TO dos']
        self.assertAlmostEqual(second[0]['tiempo_rating_s'],200.)
        self.assertAlmostEqual(second[-1]['tiempo_rating_s'],400.)
        self.assertFalse(second[-1]['rating_temporal_cumple'])
        self.assertTrue(any(s['rating_temporal_cumple'] is False for s in second))

    def test_cambio_rating_reinicia_solo_el_nuevo_rating(self):
        profile=[segment('TO uno',duracion_s=200.,rating_motor='takeoff'),
                 segment('MCT',duracion_s=50.,rating_motor='max_continuo'),
                 segment('TO nuevo',duracion_s=150.,rating_motor='takeoff'),
                 segment('Cruise','crucero',valor=1.)]
        result=self.mission(profile)
        last=[s for s in result['estados_trayectoria'] if s['segmento']=='TO nuevo']
        self.assertEqual(last[0]['tiempo_rating_s'],0.)
        self.assertEqual(last[-1]['tiempo_rating_s'],150.)
        self.assertTrue(last[-1]['rating_temporal_cumple'])

    def test_automatico_agota_presupuesto_to_acumulado(self):
        self.cfg['aeropuerto']['altitud_m']=2000.
        a=dict(nombre='Ascenso uno',tipo='ascenso',grupo='mision',altitud_m=2000.,
            altitud_fin_m=2400.,mach=.4,duracion_s=200.)
        b=dict(nombre='Ascenso dos',tipo='ascenso',grupo='mision',altitud_m=2400.,
            altitud_fin_m=2800.,mach=.4,duracion_s=200.)
        cruise=dict(nombre='Cruise',tipo='crucero',grupo='mision',altitud_m=2800.,mach=.4,valor=1.)
        r=self.mission([a,b,cruise])
        first=[s for s in r['estados_trayectoria'] if s['segmento']=='Ascenso uno']
        second=[s for s in r['estados_trayectoria'] if s['segmento']=='Ascenso dos']
        self.assertEqual(first[0]['rating'],'takeoff')
        self.assertEqual(first[0]['configuracion'],'to')
        self.assertEqual(second[0]['tiempo_rating_s'],200.)
        self.assertEqual(second[-1]['rating'],'max_continuo')
        self.assertFalse(any(s['rating_temporal_cumple'] is False for s in second))

    def test_mct_tiempo_continuo_es_conocido_no_none(self):
        _,detail=integrar_trayectoria(120000.,200.,6000.,6000.,.6,.6,10.,self.cfg,self.map,
            rating_motor='max_continuo',masa_referencia_kg=120000.)
        self.assertTrue(all(s['rating_temporal_cumple'] is True for s in detail['estados']))

    def test_polar_oei_guardada_reproduce_resistencia(self):
        _,detail=integrar_trayectoria(120000.,200.,6000.,6000.,.6,.6,10.,self.cfg,self.map,
            motores_operativos=3,masa_referencia_kg=120000.)
        st=detail['estados'][0]
        self.assertAlmostEqual(st['cd0'],.025,places=12)
        self.assertAlmostEqual(st['cd'],st['cd0']+st['k']*st['cl']**2,places=12)
        self.assertAlmostEqual(st['alpha'],.8*.9*3/4,places=12)

    def test_cobertura_desconocida_no_se_declara_verificada(self):
        report=_cobertura_rating({'estados_trayectoria':[{'rating_temporal_cumple':None}]},
            {'fases_actuacion':[]},6000.,{'rating_temporal_cumple':True},
            {'rating_temporal_cumple':False,'rating_temporal_aeo_cumple':True})
        self.assertEqual(report['limites_conocidos_incumplidos'],1)
        self.assertEqual(report['sin_verificacion_temporal'],1)
        self.assertFalse(report['cobertura_completa'])

    def oei(self,thrust,requirement=False):
        geometry={'ala':{'superficie_m2':200.},'propulsion':{'empuje_total_neto_n':thrust}}
        self.cfg['oei_ruta']['exigir_mantener_crucero']=requirement
        mission={'estados_trayectoria':[dict(tipo='crucero',grupo='mision',h=6000.,mach=.6,masa_kg=120000.)]}
        return analizar_oei(self.cfg,geometry,self.map,120000.,mission)

    def test_requisito_crucero_usa_punto_real_y_no_velocidad_optima(self):
        r=self.oei(10000.,True)
        check=r['comprobacion_mantener_crucero']
        self.assertTrue(check['exigido'])
        self.assertFalse(check['cumple'])
        self.assertEqual(check['puntos'][0]['altitud_m'],6000.)
        self.assertEqual(check['puntos'][0]['masa_kg'],120000.)
        self.assertEqual(check['puntos'][0]['mach'],.6)
        self.assertTrue(self.oei(1000000.,True)['comprobacion_mantener_crucero']['cumple'])

    def test_requisito_oei_actualiza_resultado_y_estado_contextual(self):
        def result(detail):
            return dict(diagnostico5={'oei_detalle':detail},comprobaciones=[{'cumple':True}],
                factible_comprobaciones_implementadas=True,advertencias=[],
                validacion_contextual={'estado':'conceptual_consistente_con_hipotesis','comprobaciones':[]})
        diagnostic=result(self.oei(10000.,False))
        _incorporar_requisito_oei(diagnostic)
        self.assertTrue(diagnostic['factible_comprobaciones_implementadas'])
        required=result(self.oei(10000.,True))
        _incorporar_requisito_oei(required)
        self.assertFalse(required['factible_comprobaciones_implementadas'])
        self.assertEqual(required['validacion_contextual']['estado'],'conceptual_con_incumplimientos')
        self.assertFalse(required['comprobaciones'][-1]['cumple'])

    def test_precontacto_incumplido_no_se_pierde_en_finalizacion(self):
        # Masa inicial cerrada, combustible positivo y reserva final suficiente;
        # sólo falla la reserva de 30 t exigida ANTES del contacto.
        contact=segment('Contacto','reabastecimiento',duracion_s=60.,
            tasa_transferencia_kg_s=10.,eficiencia_transferencia=1.,
            reserva_min_precontacto_kg=30000.,contacto_exitoso=1)
        profile=[segment('A','crucero',valor=.5),contact,segment('B','crucero',valor=.5)]
        mission=self.mission(profile)
        self.assertFalse(mission['factible_balance_mision'])
        self.assertGreater(mission['combustible_final_kg'],1000.)
        geo={'combustible':{'capacidad_kg':80000.,'alas_util_m3':100.,'central_util_m3':0.},
            'ala':{'envergadura_m':50.},'propulsion':{'empuje_total_neto_n':1000000.,
            'empuje_motor_sin_instalar_n':250000.},'fuselaje':{}}
        weight={'oew_vvip_kg':100000.,'payload_kg':0.,'componentes':{'fixture':1}}
        diagram={'ws_n_m2':[6000.],'envolvente_tw':[.01],'curvas_tw':{'fixture':[.01]},
            'beta_landing':1.,'limites_ws_max':{},'fases_actuacion':[]}
        def attach(r,*args):
            r['diagnostico5']={}
            r['validacion_contextual']={'datos_faltantes':[],'comprobaciones':[],
                'estado':'conceptual_con_incumplimientos'}
            return r
        cfg=deepcopy(self.cfg);cfg['geometria']['envergadura_max_m']=100.
        with patch('motor_calculo.integrado5.geometria_y_pesos',return_value=(geo,weight,{},{})),\
             patch('motor_calculo.integrado5.Restricciones') as constraints,\
             patch('motor_calculo.solver.malla',return_value=[6000.]),\
             patch('motor_calculo.integrado5.comprobar',return_value={'sv_instalada_m2':100.,'sv_oei_min_aprox_m2':10.}),\
             patch('motor_calculo.integrado5.despegue',return_value={'total_m':1000.,'rating_temporal_cumple':True}),\
             patch('motor_calculo.integrado5.aterrizaje',return_value={'total_m':1000.}),\
             patch('motor_calculo.integrado5.campo_compensado',return_value={'total_m':1000.,'rating_temporal_cumple':True}),\
             patch('motor_calculo.diagnostico5.adjuntar',side_effect=attach):
            constraints.return_value.curvas.return_value=diagram
            r=_finalizar(cfg,{}, {},profile,[],[],ROOT,120000.,6000.,.4,[],self.map,'verificar_aeronave',20000.)
        checks={row['comprobacion']:row for row in r['comprobaciones']}
        self.assertTrue(checks['Balance de masa inicial']['cumple'])
        self.assertTrue(checks['Reserva final y contingencia']['cumple'])
        self.assertTrue(checks['Combustible no agotado']['cumple'])
        self.assertFalse(checks['Balance y reservas de misión']['cumple'])
        self.assertFalse(r['factible_comprobaciones_implementadas'])


if __name__=='__main__':unittest.main()
