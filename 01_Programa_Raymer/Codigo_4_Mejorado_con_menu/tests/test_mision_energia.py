"""Acoplamiento de ascenso libre, disparo físico, alcance y contactos."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from ecuaciones.atmosfera import G
from ecuaciones.mision import calcular_mision_4
from ecuaciones.plan_mision import preparar_alcance


class ConstantMap:
    def evaluar(self,h,mach):return 1.,.5


class MisionEnergia(unittest.TestCase):
    def setUp(self):
        self.cfg={'version_modelo':'5.1','propulsion':{'numero_motores':4,'modo_empuje':'fijo',
            'empuje_motor_sin_instalar_n':5000.,'eta_instalacion_sl':1.,'factor_max_continuo':1.},
            'seleccion':{'tw_min':.2},'aeropuerto':{'altitud_m':0.},
            'mision':{'paso_integracion_s':60.,'paso_altitud_energia_m':100.,
                'perfil_ascenso':'energia_disponible','fraccion_empuje_ascenso':.94,
                'alcance_nmi':100.,'alcance_total_destino_nmi':150.,'mach_crucero':.4,
                'reserva_final_kg':100.,'contingencia_fraccion_trip':.03,'taxi_previo_kg':20.},
            'reabastecimiento':{'delta_cd0_receptor':0.,'cd0_contacto_adicional':0.},
            'aerodinamica':{'ar':8.,'e':.8,'cd0':.02,'cd0_to':.04,'cd0_approach':.05,
                'cd0_landing':.06,'clmax_clean':2.,'clmax_to':3.,'clmax_approach':3.,
                'clmax_landing':3.,'metodo':'prescrito'}}
        self.profile=[dict(nombre='Subida',tipo='ascenso',grupo='mision',altitud_m=0.,
                altitud_fin_m=2000.,mach=.3,mach_fin=.4,duracion_s=500.),
            dict(nombre='Cruise',tipo='crucero',grupo='mision',altitud_m=2000.,mach=.4,valor=1.),
            dict(nombre='Bajada',tipo='descenso',grupo='mision',altitud_m=2000.,altitud_fin_m=0.,
                mach=.4,mach_fin=.3,duracion_s=300.)]
        self.map=ConstantMap()

    def run_mission(self,profile=None,m0=10000.,**kw):
        options=dict(masa_seca_kg=7000.,capacidad_combustible_kg=15000.,masa_max_vuelo_kg=26000.)
        options.update(kw)
        return calcular_mision_4(m0,m0*G/40.,self.cfg,profile or self.profile,self.map,**options)

    def test_cierra_combustible_alcance_y_duracion_calculada(self):
        result=self.run_mission()
        self.assertNotEqual(result['segmentos'][0]['duracion_s'],500.)
        self.assertAlmostEqual(result['alcance_destino_nmi'],150.,places=3)
        self.assertLess(abs(result['residuo_alcance_destino_m']),.5)
        self.assertLess(result['alcance_crucero_calculado_nmi'],150.)
        self.assertAlmostEqual(result['duracion_total_s'],sum(s['duracion_s'] for s in result['segmentos']))
        self.assertAlmostEqual(result['combustible_inicial_kg']+result['combustible_recibido_kg'],
            result['combustible_consumido_kg']+result['combustible_final_kg'],places=8)
        self.assertTrue(result['factible_comprobaciones_mision'])
        start=result['segmentos'][1]['duracion_s']
        first_cruise=next(s for s in result['estados_trayectoria'] if s['segmento']=='Cruise')
        self.assertAlmostEqual(first_cruise['tiempo_s'],result['segmentos'][0]['duracion_s'])

    def test_duracion_csv_no_fija_ascenso_energia(self):
        profile=deepcopy(self.profile);profile[0]['duracion_s']=1.
        a=self.run_mission(combustible_inicial_kg=1000.)
        b=self.run_mission(profile,combustible_inicial_kg=1000.)
        self.assertEqual(a['combustible_consumido_kg'],b['combustible_consumido_kg'])
        self.assertEqual(a['duracion_total_s'],b['duracion_total_s'])
        del profile[0]['duracion_s']
        c=self.run_mission(profile,combustible_inicial_kg=1000.)
        self.assertEqual(a['duracion_total_s'],c['duracion_total_s'])

    def test_trial_alto_sin_ascenso_no_elimina_raiz_menor(self):
        self.cfg['aerodinamica']['clmax_clean']=.6
        result=self.run_mission(m0=25000.)
        self.assertTrue(result['factible_balance_mision'])
        self.assertTrue(result['ensayos_disparo_inviables'])
        self.assertLess(result['masa_despegue_requerida_kg'],15000.)
        self.assertTrue(any(q['causa']=='perdida' for q in result['ensayos_disparo_inviables']))

    def test_contacto_finito_y_fallo_con_carga_nominal(self):
        cruise=deepcopy(self.profile[1]);cruise['valor']=.5
        other=deepcopy(cruise);other['nombre']='Cruise2'
        contact=dict(nombre='Contacto',tipo='reabastecimiento',grupo='mision',altitud_m=2000.,mach=.4,
            duracion_s=60.,tasa_transferencia_kg_s=20.,eficiencia_transferencia=.95,
            reserva_min_precontacto_kg=100.,contacto_exitoso=1)
        p=[self.profile[0],cruise,contact,other,self.profile[2]]
        r=self.run_mission(p)
        self.assertEqual(r['combustible_recibido_kg'],1140.)
        self.assertGreater(r['eventos_reabastecimiento'][0]['consumido_contacto_kg'],0.)
        self.assertAlmostEqual(r['alcance_destino_nmi'],150.,places=3)
        failed=deepcopy(p);failed[2]['contacto_exitoso']=0
        with self.assertRaisesRegex(ValueError,'Misión inviable'):
            self.run_mission(failed,combustible_inicial_kg=r['combustible_inicial_kg'])

    def test_plan_no_predice_distancia_libre_desde_duracion_csv(self):
        profile=deepcopy(self.profile);del profile[0]['duracion_s']
        preparar_alcance(self.cfg,profile)
        plan=self.cfg['mision']['desglose_alcance']
        self.assertTrue(plan['pendiente_cierre_dinamico'])
        self.assertIsNone(plan['detalle_transiciones'][0]['alcance_horizontal_nmi'])
        self.assertIsNone(plan['crucero_nmi'])
        r=self.run_mission(profile)
        self.assertAlmostEqual(r['alcance_destino_nmi'],150.,places=3)

    def test_prescrito_sigue_usando_duracion_y_no_crece_motor(self):
        self.cfg['mision']['perfil_ascenso']='prescrito'
        self.cfg['mision'].pop('alcance_total_destino_nmi')
        a=self.run_mission(combustible_inicial_kg=1000.)
        self.assertEqual(a['segmentos'][0]['duracion_s'],500.)
        self.cfg['mision'].pop('perfil_ascenso')
        b=self.run_mission(combustible_inicial_kg=1000.)
        self.assertEqual(a['duracion_total_s'],b['duracion_total_s'])
        self.assertEqual(a['combustible_consumido_kg'],b['combustible_consumido_kg'])

    def test_margen_tw_no_limita_fraccion_diagnostica_de_ascenso(self):
        self.cfg['propulsion']['modo_empuje']='dimensionado'
        self.cfg['seleccion']['margen_tw']=.1
        self.cfg['mision']['fraccion_empuje_ascenso']=1.
        result=self.run_mission(combustible_inicial_kg=1000.)
        self.assertIsNone(result['fraccion_max_sin_realimentar_matching'])
        self.assertFalse(result['ascenso_libre_dimensiona_motor'])
        ascent=[s for s in result['estados_trayectoria'] if s['segmento']=='Subida']
        self.assertTrue(all(s['ratio_empuje']==1. for s in ascent))
        self.assertFalse(result['desglose_alcance']['pendiente_cierre_dinamico'])
        self.assertAlmostEqual(result['desglose_alcance']['crucero_nmi']+result['desglose_alcance']['transiciones_nmi'],150.,places=3)

    def test_cache_no_reintegra_ascenso_identico_en_cierre_distancia(self):
        from ecuaciones.ascenso_energia import integrar_ascenso_energia
        with patch('ecuaciones.ascenso_energia.integrar_ascenso_energia',wraps=integrar_ascenso_energia) as ascent:
            r=self.run_mission(combustible_inicial_kg=1000.)
        # Una evaluación física inicial y otra con estados de salida;
        # ajustar crucero no cambia las entradas del ascenso inicial.
        self.assertGreaterEqual(r['cierre_alcance_iteraciones'],2)
        self.assertEqual(ascent.call_count,2)

    def test_semilla_crucero_no_cambia_solucion_fuera_de_tolerancia(self):
        self.cfg['mision']['alcance_nmi']=50.
        a=self.run_mission()
        self.cfg['mision']['alcance_nmi']=140.
        b=self.run_mission()
        self.assertLess(abs(a['combustible_inicial_kg']-b['combustible_inicial_kg']),.05)
        self.assertLess(abs(a['duracion_total_s']-b['duracion_total_s']),.05)
        self.assertLess(abs(a['residuo_alcance_destino_m']),.5)
        self.assertLess(abs(b['residuo_alcance_destino_m']),.5)

    def test_matching_recupera_fraccion_tw_sin_crecimiento_artificial(self):
        from ecuaciones.actuaciones import Restricciones
        root=Path(__file__).resolve().parents[1]
        cfg=json.loads((root/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        cfg.update({k:deepcopy(self.cfg[k]) for k in ('aerodinamica','propulsion','reabastecimiento')})
        cfg['maniobras']['incluir_giro']=False
        tables=json.loads((root/'datos/tablas.json').read_text(encoding='utf-8-sig'))
        r=self.run_mission(combustible_inicial_kg=1000.)
        only_ascent=[s for s in r['estados_trayectoria'] if s['segmento']=='Subida']
        mission=dict(masa_destino_kg=7500.,masa_despegue_requerida_kg=8000.,
            segmentos=[dict(beta_fin=.8)],estados_trayectoria=only_ascent,estados_nivelados=[])
        ws=10000*G/40
        with patch('ecuaciones.actuaciones.tw_despegue',return_value=.1),\
             patch('ecuaciones.actuaciones.tw_campo',return_value=.1):
            d=Restricciones(cfg,self.map,tables).curvas(10000.,mission,[ws])
        expected=.94*20000/(10000*G)
        self.assertAlmostEqual(d['curvas_diagnosticas']['ascenso_energia_disponible'][0],expected,places=12)
        self.assertNotIn('trayectoria',d['curvas_tw'])
        self.assertEqual(d['envolvente_tw'][0],max(values[0] for values in d['curvas_tw'].values()))
        self.assertIn('perdida_trayectoria',d['limites_ws_max'])
        # La transición prescrita sí sigue imponiendo su propia demanda,
        # aunque resulte menor que el diagnóstico del ascenso libre.
        prescribed=dict(h=2000.,mach=.4,beta=.8,alpha=1.,cd0=.02,k=.04,
            clmax=2.,q_pa=5000.,velocidad_m_s=150.,dh_dt_m_s=0.,dv_dt_m_s2=0.)
        mission['estados_trayectoria']=only_ascent+[prescribed]
        with patch('ecuaciones.actuaciones.tw_despegue',return_value=.1),\
             patch('ecuaciones.actuaciones.tw_campo',return_value=.1):
            mixed=Restricciones(cfg,self.map,tables).curvas(10000.,mission,[ws])
        expected_prescribed=5000*.02/ws+.04*.8**2*ws/5000
        self.assertAlmostEqual(mixed['curvas_tw']['trayectoria'][0],expected_prescribed,places=12)
        self.assertAlmostEqual(mixed['curvas_diagnosticas']['ascenso_energia_disponible'][0],expected,places=12)

    def test_matching_energia_dia_calido_respeta_velocidad_y_clmax_clean_guardados(self):
        from ecuaciones.actuaciones import Restricciones
        from ecuaciones.ascenso_energia import integrar_ascenso_energia
        from ecuaciones.atmosfera import isa
        root=Path(__file__).resolve().parents[1]
        cfg=json.loads((root/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        cfg.update({k:deepcopy(self.cfg[k]) for k in ('aerodinamica','propulsion','reabastecimiento')})
        cfg['mision'].update(delta_isa_k=15.,paso_integracion_s=60.,paso_altitud_energia_m=100.)
        cfg['aerodinamica'].update(clmax_clean=1.35,clmax_to=3.1)
        cfg['maniobras']['incluir_giro']=False
        _,climb=integrar_ascenso_energia(8000.,40.,1000.,1300.,.3,.32,cfg,self.map,
            masa_referencia_kg=10000.,fraccion_empuje=.94,configuracion='clean')
        states=climb['estados']
        self.assertTrue(all(s['h']<1500. and s['configuracion']=='clean' for s in states))
        self.assertTrue(all(abs(s['clmax']-1.35)<1e-12 for s in states))
        # El TAS de estos estados difiere del ISA estándar: la identidad no
        # puede aprobarse reconstruyendo dh/dt/V con una velocidad fría.
        first=states[0]
        self.assertGreater(first['velocidad_m_s'],first['mach']*isa(first['h'])['a_m_s'])
        tables=json.loads((root/'datos/tablas.json').read_text(encoding='utf-8-sig'))
        mission=dict(masa_destino_kg=7500.,masa_despegue_requerida_kg=8000.,
            segmentos=[dict(beta_fin=.8)],estados_trayectoria=states,estados_nivelados=[])
        ws=10000*G/40
        with patch('ecuaciones.actuaciones.tw_despegue',return_value=.1),\
             patch('ecuaciones.actuaciones.tw_campo',return_value=.1):
            matching=Restricciones(cfg,self.map,tables).curvas(10000.,mission,[ws])
        self.assertAlmostEqual(matching['curvas_diagnosticas']['ascenso_energia_disponible'][0],
            .94*20000/(10000*G),places=12)
        self.assertNotIn('trayectoria',matching['curvas_tw'])
        expected_clean=min(s['q_pa']*s['clmax']/s['beta'] for s in states)
        wrong_flaps=min(s['q_pa']*cfg['aerodinamica']['clmax_to']/s['beta'] for s in states)
        self.assertAlmostEqual(matching['limites_ws_max']['perdida_trayectoria'],expected_clean,places=8)
        self.assertLess(expected_clean,wrong_flaps)


if __name__=='__main__':unittest.main()
