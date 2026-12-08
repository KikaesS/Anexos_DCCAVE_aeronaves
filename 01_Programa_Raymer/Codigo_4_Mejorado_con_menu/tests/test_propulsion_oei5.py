"""Oráculos de referencia de empuje, ratings y OEI; sin cerrar un avión."""
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from ecuaciones.atmosfera import G,isa
from ecuaciones.propulsion import (MapaMotor,estado_motor,empuje_referencia_n,
                                   tw_disponible,alpha_oei,incremento_cd_oei)
from ecuaciones.actuaciones import Restricciones
from ecuaciones.campo import campo_compensado

ROOT=Path(__file__).resolve().parents[1]


class ConstantMap:
    def evaluar(self,h,mach):return .8,.5


class PropulsionOEI5(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        self.cfg['aerodinamica'].update(metodo='prescrito',delta_cd_tren_to=.006)
        self.cfg['reabastecimiento']['delta_cd0_receptor']=0.
        self.cfg['propulsion'].update(factor_max_continuo=.9,cd0_motor_parado=.003,cd0_trim_oei=.002)
        self.tables=json.loads((ROOT/'datos/tablas.json').read_text(encoding='utf-8-sig'))
        self.cfg['maniobras']['incluir_giro']=False
        self.map=ConstantMap()

    def diagram(self,cfg=None,states=None):
        c=cfg or self.cfg
        mission=dict(masa_destino_kg=300000.,segmentos=[dict(beta_fin=.997)],
                     estados_nivelados=[],estados_trayectoria=states or [])
        with patch('ecuaciones.actuaciones.tw_despegue',return_value=.1),patch('ecuaciones.actuaciones.tw_campo',return_value=.1):
            return Restricciones(c,self.map,self.tables).curvas(400000.,mission,[7000.])

    def test_factor_oei_una_vez_para_dos_tres_cuatro(self):
        for n in (2,3,4):
            self.cfg['propulsion']['numero_motores']=n
            aeo=estado_motor(self.cfg,self.map,6000,.6)['alpha']
            oei=estado_motor(self.cfg,self.map,6000,.6,motores_operativos=n-1)['alpha']
            self.assertAlmostEqual(oei/aeo,(n-1)/n,places=14)
            self.assertAlmostEqual(alpha_oei(aeo,n),oei,places=14)
            continuous=estado_motor(self.cfg,self.map,6000,.6,rating='max_continuo',motores_operativos=n-1)
            self.assertAlmostEqual(continuous['alpha'],.8*.9*(n-1)/n,places=14)
            self.assertTrue(any('no deck' in w for w in continuous['advertencias']))

    def test_deck_ratings_referencia_comun_sin_doble_factor_mct(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tests') as td:
            file=Path(td)/'deck.csv'
            rows=['rating;altitud_m;mach;alpha;tsfc_h_inv']
            for rating,alpha,tsfc in [('takeoff',1.,.5),('max_continuo',.7,.55)]:
                for h in (0,11000):
                    for mach in (0,.85):rows.append(f'{rating};{h};{mach};{alpha};{tsfc}')
            file.write_text('\n'.join(rows),encoding='utf-8')
            deck=MapaMotor(file,1.2)
            self.cfg['propulsion'].update(numero_motores=4,factor_max_continuo=.5)
            engine=estado_motor(self.cfg,deck,6000,.6,rating='max_continuo',motores_operativos=3)
            self.assertAlmostEqual(engine['alpha'],.7*3/4,places=14)
            self.assertAlmostEqual(engine['tsfc_h_inv'],.55*1.2,places=14)
            with self.assertRaisesRegex(ValueError,'Rating no disponible'):
                estado_motor(self.cfg,deck,6000,.6,rating='go_around')

    def test_rating_temporal_no_oculta_exceso(self):
        p=self.cfg['propulsion'];p.update(limite_tiempo_takeoff_s=300.,limite_tiempo_takeoff_oei_s=600.)
        self.assertTrue(estado_motor(self.cfg,self.map,0,.2,tiempo_s=300.)['rating_temporal_cumple'])
        self.assertFalse(estado_motor(self.cfg,self.map,0,.2,tiempo_s=301.)['rating_temporal_cumple'])
        self.assertTrue(estado_motor(self.cfg,self.map,0,.2,motores_operativos=3,tiempo_s=500.)['rating_temporal_cumple'])
        self.assertIsNone(estado_motor(self.cfg,self.map,0,.2)['rating_temporal_cumple'])

    def test_motor_fijo_no_crece_y_instalacion_una_vez(self):
        self.cfg['propulsion'].update(modo_empuje='fijo',empuje_motor_sin_instalar_n=299800.,eta_instalacion_sl=.97)
        self.assertAlmostEqual(empuje_referencia_n(self.cfg),4*299800*.97)
        self.assertAlmostEqual(tw_disponible(self.cfg,447695.,.9),.26494787123488933,places=13)
        self.assertAlmostEqual(tw_disponible(self.cfg,895390.,.9),.26494787123488933/2,places=13)

    def test_primer_segundo_final_goaround_oraculos_2_3_4(self):
        for n in (2,3,4):
            self.cfg['propulsion']['numero_motores']=n
            d=self.diagram();a=self.cfg['aerodinamica'];x=7000.;beta=.997;k=1/(math.pi*a['ar']*a['e'])
            # Primer segmento: VLOF, tren extendido y motor crítico parado.
            h=self.cfg['aeropuerto']['altitud_m'];at=isa(h)
            v=self.cfg['aeropuerto']['factor_vlof_vs']*math.sqrt(2*beta*x/(at['rho_kg_m3']*a['clmax_to']))
            q=.5*at['rho_kg_m3']*v*v
            gradient=max({2:0.,3:.003,4:.005}[n],1e-9)
            expected=(q*(a['cd0_to']+.006+.003+.002)/x+k*beta**2*x/q+beta*gradient)/(.8*(n-1)/n)
            self.assertAlmostEqual(d['curvas_tw']['ascenso_oei_1_segmento'][0],expected,places=12)
            for record in d['fases_actuacion']:
                beta=record['beta'];q=record['q_pa'];rating_factor=.9 if record['rating']=='max_continuo' else 1.
                expected_alpha=.8*rating_factor*record['motores_operativos']/n
                self.assertAlmostEqual(record['alpha'],expected_alpha,places=13)
                expected=(q*record['cd0']/x+record['k']*beta*beta*x/q+beta*record['gradiente_exigido'])/expected_alpha
                self.assertAlmostEqual(record['tw_requerido'],expected,places=12)
            final=next(r for r in d['fases_actuacion'] if r['fase']=='final_to')
            self.assertAlmostEqual(final['h'],h+457.2)
            self.assertAlmostEqual(final['cd0'],a['cd0']+.005,places=13)

    def test_trayectoria_consume_alpha_del_estado_sin_otro_oei_o_mct(self):
        st=dict(h=6000.,mach=.6,beta=.9,alpha=.3,rating='max_continuo',motores_operativos=3,
                cd0=.02,k=.04,clmax=2.,empuje_idle_n=0.,dh_dt_m_s=0.,dv_dt_m_s2=0.)
        d=self.diagram(states=[st]);at=isa(6000);q=.5*at['rho_kg_m3']*(.6*at['a_m_s'])**2
        expected=(q*.02/7000+.04*.9**2*7000/q)/.3
        self.assertAlmostEqual(d['curvas_tw']['trayectoria'][0],expected,places=12)
        st['rating_temporal_cumple']=False
        self.assertTrue(math.isinf(self.diagram(states=[st])['curvas_tw']['trayectoria'][0]))

    def test_beta_to_es_masa_despegue_no_fin_de_todo_el_ascenso(self):
        mission=dict(masa_destino_kg=300000.,masa_despegue_requerida_kg=400000.,
            segmentos=[dict(beta_fin=.8)],estados_nivelados=[],estados_trayectoria=[])
        with patch('ecuaciones.actuaciones.tw_despegue',return_value=.1),patch('ecuaciones.actuaciones.tw_campo',return_value=.1):
            d=Restricciones(self.cfg,self.map,self.tables).curvas(400000.,mission,[7000.])
        early=[r for r in d['fases_actuacion'] if r['fase'] in ('primer_segmento','segundo_segmento')]
        self.assertEqual(len(early),2)
        self.assertTrue(all(r['beta']==1. for r in early))

    def test_dia_calido_se_aplica_a_aeo_y_techo_una_vez(self):
        self.cfg['ascenso']['delta_isa_k']=20.
        d=self.diagram()
        for row in d['fases_actuacion']:
            if row['fase'] not in ('ascenso_aeo','techo_roc'):continue
            at=isa(row['h'],20.)
            self.assertAlmostEqual(row['q_pa'],.5*at['rho_kg_m3']*(row['mach']*at['a_m_s'])**2)
            expected=.8*.9*at['rho_kg_m3']/isa(row['h'])['rho_kg_m3']
            self.assertAlmostEqual(row['alpha'],expected,places=13)

    def test_windmill_y_yaw_no_son_otro_factor_de_motor(self):
        self.assertAlmostEqual(incremento_cd_oei(self.cfg),.005)
        before=self.diagram()['curvas_tw']['ascenso_oei_2_segmento'][0]
        self.cfg['propulsion']['cd0_trim_oei']=.01
        self.assertGreater(self.diagram()['curvas_tw']['ascenso_oei_2_segmento'][0],before)

    def test_k_to_se_utiliza_sin_sustituir_k_clean(self):
        from ecuaciones.propulsion import polar_fase
        def local(c,h,mach):
            result=polar_fase(c,h,mach)
            result.update(k_to=.09,k_approach=.08)
            return result
        with patch('ecuaciones.actuaciones.polar_fase',side_effect=local):
            d=self.diagram()
        for row in d['fases_actuacion']:
            expected=.09 if row['fase'] in ('primer_segmento','segundo_segmento') else (.08 if row['fase']=='go_around' else 1/(math.pi*.85*8.5))
            self.assertAlmostEqual(row['k'],expected,places=13)

    def test_selector_motor_fijo_rechaza_no_lo_redimensiona(self):
        self.cfg['propulsion'].update(modo_empuje='fijo',empuje_motor_sin_instalar_n=10000.)
        d=self.diagram()
        with self.assertRaisesRegex(ValueError,'No hay punto factible'):
            Restricciones(self.cfg,self.map,self.tables).seleccionar(d)

    def test_campo_separa_vef_v1_y_mayor_stop_y_aeo115(self):
        result=campo_compensado(7000.,.4,self.cfg,self.map,160)
        self.assertLess(result['vef_m_s'],result['v1_m_s'])
        self.assertGreater(result['distancia_reaccion_m'],0.)
        self.assertAlmostEqual(result['accelerate_stop_m'],max(result['accelerate_stop_aeo_m'],result['accelerate_stop_oei_m']))
        self.assertGreaterEqual(result['total_m'],result['despegue_aeo_115_m'])
        self.cfg['propulsion'].update(limite_tiempo_takeoff_s=1.,limite_tiempo_takeoff_oei_s=1.)
        self.assertTrue(math.isinf(campo_compensado(7000.,.4,self.cfg,self.map,160)['total_m']))


if __name__=='__main__':unittest.main()
