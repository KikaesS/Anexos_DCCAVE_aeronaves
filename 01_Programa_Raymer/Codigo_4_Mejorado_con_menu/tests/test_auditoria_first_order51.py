"""Regresiones independientes de entradas canónicas y empuje instalado."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from ecuaciones.first_order import first_order
from ecuaciones.atmosfera import G

ROOT=Path(__file__).resolve().parents[1]


class AuditoriaFirstOrder51(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'validacion/reproduccion_747/config_747.json').read_text(encoding='utf-8-sig'))
        self.cfg.pop('estimaciones',None)
        self.cfg['_opciones_estimacion']={'activo':True,'edicion':'edicion_6','clase':'jet_transport',
            'entradas':{'mach_max':.9},'parametros':{
                'masas.vacio_sin_crew_kg':{'modo':'manual','valor':100000.},
                'aerodinamica.ld_max':{'modo':'manual','valor':18.}}}
        self.cfg['mision'].update(mach_crucero=.85,alcance_nmi=900.,
            alcance_transporte_objetivo_nmi=1000.,alternativo_nmi=0.,espera_min=0.,
            contingencia_fraccion_trip=0.,reserva_final_kg=1000.)
        self.cfg['masas'].update(payload_kg=30000.,tripulantes=12,masa_por_tripulante_kg=100.,
            interior_vvip_adicional_kg=0.,sistemas_adicionales_kg=0.,redundancia_adicional_kg=0.,
            factor_tecnologia_oew=1.)
        self.cfg['propulsion']['modo_empuje']='dimensionado'
        self.opt=dict(tsfc_crucero_h_inv=.5,tsfc_espera_h_inv=.4,
            fraccion_start=.97,fraccion_ascenso=.985,fraccion_aterrizaje=.995)

    def calculate(self,cfg=None):
        return first_order(ROOT,self.cfg if cfg is None else cfg,segmentos=[],opciones=self.opt)

    def test_alcance_canonico_prevalece_sobre_alias_y_semilla_crucero(self):
        self.cfg['mision']['alcance_total_destino_nmi']=1333.
        r=self.calculate()
        self.assertEqual(r['alcance_transporte_nmi'],1333.)
        expected=first_order(ROOT,{**self.cfg,'mision':{**self.cfg['mision'],
            'alcance_transporte_objetivo_nmi':1333.}},segmentos=[],opciones=self.opt)
        self.assertAlmostEqual(r['combustible_kg'],expected['combustible_kg'],places=6)

    def test_reserva_min_alias_activa_explicitas_y_no_se_pierde(self):
        self.cfg['mision'].pop('reserva_final_kg')
        self.cfg['mision']['reserva_final_min_kg']=1000.
        r=self.calculate()
        self.assertEqual(r['politica_reservas'],'explicitas')
        self.assertEqual(r['reserva_final_kg'],1000.)
        fraction=1-r['fracciones_mision']['final_total']
        self.assertAlmostEqual(r['combustible_kg'],r['m0_kg']*fraction+1000.,places=6)

    def test_motor_fijo_toma_instalacion_una_vez_y_no_se_escala_con_masa(self):
        self.cfg['propulsion'].update(modo_empuje='fijo',numero_motores=4,
            empuje_motor_sin_instalar_n=299800.,eta_instalacion_sl=.97)
        a=self.calculate()
        heavy=deepcopy(self.cfg);heavy['masas']['payload_kg']=60000.
        b=self.calculate(heavy)
        total=4*299800*.97
        self.assertAlmostEqual(a['empuje_total_neto_n'],total,places=7)
        self.assertAlmostEqual(b['empuje_total_neto_n'],total,places=7)
        self.assertGreater(b['m0_kg'],a['m0_kg'])
        self.assertLess(b['tw'],a['tw'])
        self.assertAlmostEqual(a['tw'],total/(a['m0_kg']*G),places=13)
        self.assertEqual(a['We_kg'],100000.)

    def test_override_etapa_antes_de_validar_perfil_integrado(self):
        import motor_calculo.solver as solver
        cfg=deepcopy(self.cfg);cfg.setdefault('analisis',{})['etapa']='integrado'
        profile=(ROOT/cfg['mision'].get('archivo_segmentos','datos/segmentos_mision.csv')).resolve()
        original=solver.csv_tabla
        with patch.object(solver,'csv_tabla',side_effect=lambda p: [] if Path(p).resolve()==profile else original(p)):
            loaded=solver.cargar(ROOT,configuracion=cfg,etapa='first_order')
        self.assertEqual(loaded[0]['analisis']['etapa'],'first_order')
        self.assertEqual(loaded[4],[])
        result=first_order(ROOT,loaded[0],segmentos=loaded[4],opciones=self.opt)
        self.assertTrue(result['comprobaciones_del_balance']['balance_cumple'])


if __name__=='__main__':unittest.main()
