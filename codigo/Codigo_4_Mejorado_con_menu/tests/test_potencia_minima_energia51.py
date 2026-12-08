"""Oráculos de potencia mínima; no reutilizan empuje ni ROC observados."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from ecuaciones.actuaciones import Restricciones,carga_empuje_ascenso_energia
from ecuaciones.atmosfera import G


class ConstantMap:
    def evaluar(self,h,mach):return 1.,.5


class PotenciaMinimaEnergia(unittest.TestCase):
    def test_oraculo_literal_de_resistencia_normalizada(self):
        # D=q*S*CD0+k*(beta*W0)^2/(q*S); S=W0/8000.
        weight=440000.*G;area=weight/8000.
        drag=10000.*area*.02+.04*(.9*weight)**2/(10000.*area)
        expected=drag/(weight*.94*.3)
        value=carga_empuje_ascenso_energia(8000.,10000.,.02,.04,.9,.3,.94,
            velocidad_m_s=220.,factor_energia=1.2)
        self.assertAlmostEqual(value,expected,places=13)
        # El resultado no contiene ninguna T/W de ensayo.
        self.assertNotAlmostEqual(value,.94*.25,places=3)

    def test_roc_minimo_y_factor_energia_en_unidades_si(self):
        zero=carga_empuje_ascenso_energia(8000.,10000.,.02,.04,.9,.3,.94,
            velocidad_m_s=220.,factor_energia=1.2)
        with_roc=carga_empuje_ascenso_energia(8000.,10000.,.02,.04,.9,.3,.94,
            velocidad_m_s=220.,factor_energia=1.2,roc_min_m_s=5.)
        self.assertAlmostEqual(with_roc-zero,.9*5.*1.2/(220.*.94*.3),places=13)

    def test_margen_cinco_por_ciento_produce_roc_positivo_sin_tiempo_csv(self):
        ws,q,cd0,k,beta,alpha,f,v,factor=8000.,10000.,.02,.04,.9,.3,.94,220.,1.2
        minimum=carga_empuje_ascenso_energia(ws,q,cd0,k,beta,alpha,f,
            velocidad_m_s=v,factor_energia=factor)
        drag_per_w0=q*cd0/ws+k*beta*beta*ws/q
        roc=(f*alpha*minimum*1.05-drag_per_w0)*v/(beta*factor)
        self.assertGreater(roc,0.)
        self.assertAlmostEqual(roc,.05*drag_per_w0*v/(beta*factor),places=12)

    def test_dominio_no_admite_fraccion_nula_roc_negativo_ni_factor_singular(self):
        base=dict(ws=8000.,q=10000.,cd0=.02,k=.04,beta=.9,alpha=.3,
            fraccion_empuje=.94,velocidad_m_s=220.)
        for key,value in [('fraccion_empuje',0.),('fraccion_empuje',1.01),
                ('roc_min_m_s',-1.),('factor_energia',0.),('q',0.),('alpha',math.nan)]:
            args={**base,key:value}
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                carga_empuje_ascenso_energia(**args)

    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        self.cfg=json.loads((root/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        self.tables=json.loads((root/'datos/tablas.json').read_text(encoding='utf-8-sig'))
        self.cfg['maniobras']['incluir_giro']=False
        self.cfg['propulsion']['modo_empuje']='dimensionado'
        self.state=dict(h=11000.,mach=.7,beta=.95,alpha=.4,cd0=.025,k=.04,
            clmax=1.4,q_pa=8000.,velocidad_m_s=200.,dh_dt_m_s=2.,dv_dt_m_s2=.001,
            factor_energia=1.15,throttle_requerido=.94,ratio_empuje=.94,
            metodo_trayectoria='energia_disponible',empuje_requerido_n=900000.,
            empuje_disponible_n=900000./.94,rating_temporal_cumple=True)

    def matching(self,state=None):
        mission=dict(masa_destino_kg=300000.,masa_despegue_requerida_kg=440000.,
            segmentos=[dict(beta_fin=1.)],estados_trayectoria=[state or self.state],estados_nivelados=[])
        with patch('ecuaciones.actuaciones.tw_despegue',return_value=.1),\
             patch('ecuaciones.actuaciones.tw_campo',return_value=.1):
            return Restricciones(self.cfg,ConstantMap(),self.tables).curvas(440000.,mission,[8000.])

    def test_matching_no_depende_de_tw_empuje_actual_ni_velocidad_vertical_observada(self):
        a=self.matching()
        changed=deepcopy(self.state)
        changed.update(empuje_requerido_n=2700000.,empuje_disponible_n=2700000./.94,
            dh_dt_m_s=10.,dv_dt_m_s2=.05)
        self.cfg['_tw_actual']=.7
        b=self.matching(changed)
        key='potencia_minima_ascenso_energia'
        self.assertEqual(a['curvas_tw'][key],b['curvas_tw'][key])
        self.assertNotEqual(a['curvas_diagnosticas']['ascenso_energia_disponible'],
            b['curvas_diagnosticas']['ascenso_energia_disponible'])
        expected=(.025+.04*.95**2)/(.94*.4)
        self.assertAlmostEqual(a['curvas_tw'][key][0],expected,places=13)
        self.assertIn(a['curvas_tw'][key][0],[r[0] for r in a['curvas_tw'].values()])
        self.assertNotIn('trayectoria',a['curvas_tw'])

    def test_matching_roc_de_config_usa_factor_guardado_y_fraccion_de_fila(self):
        zero=self.matching()['curvas_tw']['potencia_minima_ascenso_energia'][0]
        self.cfg['ascenso']['roc_min_ascenso_energia_m_s']=3.
        self.cfg['mision']['fraccion_empuje_ascenso']=.5  # fila guardada .94 prevalece
        value=self.matching()['curvas_tw']['potencia_minima_ascenso_energia'][0]
        self.assertAlmostEqual(value-zero,.95*3.*1.15/(200.*.94*.4),places=13)

    def test_roc_cero_y_margen_cero_advierte_frontera_sin_impedir_matching(self):
        self.cfg['seleccion']['margen_tw']=0.
        result=self.matching()
        self.assertTrue(any('frontera T=D' in w for w in result['advertencias_actuaciones']))

    def test_trayectoria_prescrita_no_recibe_condicion_de_potencia_libre(self):
        state=deepcopy(self.state);state.pop('metodo_trayectoria')
        result=self.matching(state)
        self.assertIn('trayectoria',result['curvas_tw'])
        self.assertNotIn('potencia_minima_ascenso_energia',result['curvas_tw'])


if __name__=='__main__':unittest.main()
