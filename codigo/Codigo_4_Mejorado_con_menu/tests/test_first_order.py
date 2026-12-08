"""Oráculos algebraicos de Breguet/reservas/vacío; no ejecutan la misión."""
from copy import deepcopy
import json
import math
from pathlib import Path
import unittest
from ecuaciones.first_order import first_order,fracciones_breguet

ROOT=Path(__file__).resolve().parents[1]


class SizingInicial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((ROOT/'validacion/reproduccion_747/config_747.json').read_text(encoding='utf-8-sig'))

    def cfg(self,edition='edicion_6'):
        cfg=deepcopy(self.base);cfg.pop('estimaciones',None)
        cfg.pop('_raymer_catalogo',None);cfg.pop('_entradas_manuales',None)
        cfg['_opciones_estimacion']={'activo':True,'edicion':edition,'clase':'jet_transport',
            'entradas':{'mach_max':.9},'parametros':{}}
        cfg['mision'].update(alcance_transporte_objetivo_nmi=1000.,alcance_nmi=900.,
            alternativo_nmi=200.,espera_min=30.,contingencia_fraccion_trip=.03,reserva_final_kg=1000.)
        cfg['masas'].update(payload_kg=30000.,tripulantes=12,masa_por_tripulante_kg=100.,
            interior_vvip_adicional_kg=0.,sistemas_adicionales_kg=0.,redundancia_adicional_kg=0.,factor_tecnologia_oew=1.)
        cfg['propulsion']['modo_empuje']='dimensionado'
        cfg['solver']['semilla_mtow_kg']=150000.
        return cfg

    def options(self,**extra):
        return {'tsfc_crucero_h_inv':.5,'tsfc_espera_h_inv':.4,**extra}

    def run_case(self,cfg=None,**opt):
        return first_order(ROOT,self.cfg() if cfg is None else cfg,segmentos=[],opciones=self.options(**opt))

    def test_breguet_convierte_ambos_tiempos_a_horas(self):
        result=fracciones_breguet(1000*1852,250,18,.5,3600,20,.4)
        hours=1000*1852/250/3600
        self.assertAlmostEqual(result['crucero'],math.exp(-hours*.5/18),places=14)
        self.assertAlmostEqual(result['espera'],math.exp(-.4/20),places=14)

    def test_reservas_explicitas_no_se_multiplican_otra_vez_por106(self):
        result=self.run_case();f=result['fracciones_mision']
        trip=f['start']*f['ascenso']*f['crucero']*f['aterrizaje']
        expected_fraction=1-f['final_total']+.03*(1-trip)
        self.assertEqual(result['politica_reservas'],'explicitas')
        self.assertAlmostEqual(result['combustible_kg'],result['m0_kg']*expected_fraction+1000.,places=8)
        self.assertNotAlmostEqual(result['combustible_kg'],1.06*result['m0_kg']*(1-f['final_total'])+1000.,places=3)
        self.assertTrue(result['comprobaciones_del_balance']['balance_cumple'])

    def test_factor106_auto_solo_si_no_existen_reservas_explicitas(self):
        cfg=self.cfg()
        for key in ('alternativo_nmi','espera_min','contingencia_fraccion_trip','reserva_final_kg'):cfg['mision'][key]=0.
        result=self.run_case(cfg)
        self.assertEqual(result['politica_reservas'],'factor_1_06')
        self.assertAlmostEqual(result['combustible_kg']/result['m0_kg'],1.06*(1-result['fracciones_mision']['final_total']),places=13)

    def test_balance_crew_una_vez_y_semilla_no_es_una_masa_fijada(self):
        cfg=self.cfg();saved=deepcopy(cfg)
        first=self.run_case(cfg,semilla_m0_kg=80000.)
        second=self.run_case(cfg,semilla_m0_kg=200000.)
        self.assertLess(abs(first['m0_kg']/second['m0_kg']-1),3e-8)
        self.assertAlmostEqual(first['OEW_modelo_kg']-first['We_kg'],1200.,places=8)
        self.assertEqual(cfg,saved)

    def test_refinada6_en_lb_psf_tw_instalado_machmax(self):
        result=self.run_case(metodo_vacio='refinado')
        m=result['m0_kg'];ar=result['ar'];tw=result['tw'];ws=result['ws_n_m2']
        expected=.32+.66*(m/.45359237)**-.13*ar**.3*tw**.06*(ws*.3048**2/4.4482216152605)**-.05*.9**.05
        self.assertAlmostEqual(result['We_kg']/m,expected,places=13)
        source=result['estimaciones_aplicadas']['masas.fraccion_vacio']
        self.assertEqual(source['id'],'fraccion_vacio_refinada')
        self.assertEqual(source['unidad_peso_formula'],'lb')
        self.assertEqual(result['alcance_transporte_nmi'],1000.)

    def test_ascenso_inicial6_usa_mach_crucero_y_fuente_primaria(self):
        result=self.run_case(modelo_ascenso='jet_inicial')
        self.assertAlmostEqual(result['fracciones_mision']['ascenso'],1.0065-.0325*.85,places=14)
        self.assertNotAlmostEqual(result['fracciones_mision']['ascenso'],1.0065-.0325*.9,places=5)
        source=result['estimaciones_aplicadas']['fraccion_ascenso']
        self.assertEqual(source['pagina'],150)
        self.assertEqual(source['pagina_pdf'],180)

    def test_rechaza_aar_sin_llamar_al_solver(self):
        with self.assertRaisesRegex(ValueError,'no admite AAR'):
            first_order(ROOT,self.cfg(),segmentos=[{'tipo':'reabastecimiento'}],opciones=self.options())

    def test_estimaciones_desactivadas_no_se_reactivan_silenciosamente(self):
        cfg=self.cfg()
        cfg['_opciones_estimacion']['activo']=False
        saved=deepcopy(cfg)
        with self.assertRaisesRegex(ValueError,'First-order requiere estimaciones activas'):
            self.run_case(cfg)
        self.assertEqual(cfg,saved)

    def test_opciones_ausentes_conservan_el_arranque_por_defecto(self):
        cfg=self.cfg()
        cfg['_opciones_estimacion']={}
        result=self.run_case(cfg)
        self.assertTrue(result['calculo_convergido'])
        self.assertTrue(result['opciones_estimacion_aplicadas']['activo'])

    def test_solo_primer_orden_no_anuncia_factibilidad_global(self):
        result=self.run_case()
        self.assertEqual(result['version_modelo'],'5.1_first_order')
        self.assertTrue(result['valido_solo_primer_orden'])
        self.assertNotIn('factible_comprobaciones_implementadas',result)
        self.assertNotIn('estabilidad',result)
        self.assertNotIn('campo_compensado',result)
        self.assertAlmostEqual(result['ld_crucero'],.866*result['ld_max'],places=13)

    def test_7_necesita_aero_y_fracciones_manuales_no_hereda6(self):
        cfg=self.cfg('edicion_7')
        cfg['_opciones_estimacion']['parametros']={
            'aerodinamica.swet_s':{'modo':'manual','valor':6.1},
            'aerodinamica.cfe':{'modo':'manual','valor':.0026},
            'aerodinamica.k_ld':{'modo':'manual','valor':15.}}
        with self.assertRaisesRegex(ValueError,'fraccion_start exige dato manual'):
            self.run_case(cfg)
        result=self.run_case(cfg,fraccion_start=.98,fraccion_ascenso=.98,fraccion_aterrizaje=.995)
        self.assertAlmostEqual(result['We_kg']/result['m0_kg'],1.202*result['m0_kg']**-.072,places=13)
        editions=[]
        def collect(obj):
            if isinstance(obj,dict):
                if obj.get('edicion'):editions.append(obj['edicion'])
                for value in obj.values():collect(value)
            elif isinstance(obj,list):
                for value in obj:collect(value)
        collect(result['estimaciones_aplicadas'])
        self.assertNotIn('edicion_6',editions)
        self.assertNotIn(6,editions)

    def test_we_manual_elegida_se_respeta_y_no_se_renombra_prediccion(self):
        cfg=self.cfg()
        cfg['_opciones_estimacion']['parametros']['masas.vacio_sin_crew_kg']={'modo':'manual','valor':100000.}
        result=self.run_case(cfg)
        self.assertEqual(result['We_kg'],100000.)
        self.assertEqual(result['estimaciones_aplicadas']['masas.vacio_sin_crew_kg']['metodo'],'manual')
        self.assertNotIn('masas.fraccion_vacio',result['estimaciones_aplicadas'])


if __name__=='__main__':unittest.main()
