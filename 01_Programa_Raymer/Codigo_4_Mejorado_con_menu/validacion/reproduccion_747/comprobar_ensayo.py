"""Comprobaciones independientes del adaptador de ensayo, no de exactitud física."""
import argparse
from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest
from ensayo_747 import REF, POINTS, build_case, make_profile, simulate


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--codigo',type=Path,default=Path(__file__).resolve().parents[2])
    args=p.parse_args()
    cfg,geo,ws,tw=build_case(args.codigo.resolve())
    from ecuaciones.atmosfera import G,isa
    from ecuaciones.propulsion import MapaMotor
    from ecuaciones.mision import calcular_mision_4
    mapa=MapaMotor(args.codigo.resolve()/'datos/mapa_motor.csv')
    payload=POINTS[1][1]*.45359237-REF['oew_kg']

    class Ensayo(unittest.TestCase):
        def test_avion_fijado_sin_redimensionar(self):
            self.assertAlmostEqual(geo['ala']['superficie_m2'],554.)
            self.assertAlmostEqual(geo['ala']['envergadura_m'],68.4)
            self.assertAlmostEqual(geo['fuselaje']['longitud_m'],76.25)
            self.assertAlmostEqual(tw*REF['mtow_kg']*G,4*299800*.97)
            self.assertEqual(cfg['masas']['interior_vvip_adicional_kg'],0.)
            self.assertEqual(cfg['reabastecimiento']['masa_sistema_kg'],0.)

        def test_distancia_punto_a_punto_no_solo_crucero(self):
            for profile in ['nivel_11000','escalonado_320_380']:
                r=simulate(cfg,geo,mapa,payload,7000.,profile)
                self.assertLess(abs(r['alcance_trip_integrado_nmi']-7000.),.01)
                self.assertAlmostEqual(r['balance_residuo_kg'],0.,places=6)

        def test_adapter_coincide_con_mision_publica_en_caso_factible(self):
            c=deepcopy(cfg)
            segs=make_profile(3000.,'escalonado_320_380')
            cruise=sum(s['duracion_s']*s['mach']*isa(s['altitud_m'])['a_m_s'] for s in segs if s['tipo']=='crucero')
            c['mision']['alcance_nmi']=cruise/1852
            for s in segs:
                if s['tipo']=='crucero':
                    s['valor']=s['duracion_s']*s['mach']*isa(s['altitud_m'])['a_m_s']/cruise
            expected=simulate(c,geo,mapa,payload,3000.,'escalonado_320_380')
            actual=calcular_mision_4(REF['mtow_kg'],ws,c,segs,mapa,
                masa_seca_kg=REF['oew_kg']+payload,
                combustible_inicial_kg=REF['mtow_kg']-REF['oew_kg']-payload,
                capacidad_combustible_kg=REF['capacidad_combustible_kg'],masa_max_vuelo_kg=REF['mtow_kg'])
            self.assertAlmostEqual(actual['combustible_consumido_kg'],expected['consumo_total_kg'],places=5)
            self.assertAlmostEqual(actual['combustible_final_kg'],expected['combustible_final_diagnostico_kg'],places=5)
            self.assertAlmostEqual(actual['alcance_horizontal_total_m']/1852,
                expected['alcance_trip_integrado_nmi']+sum(x['distancia_m'] for x in expected['segmentos'] if x['grupo']=='reserva')/1852,places=5)

        def test_deficit_no_se_declara_factible(self):
            r=simulate(cfg,geo,mapa,payload,7000.,'escalonado_320_380')
            self.assertLess(r['margen_reserva_kg'],0.)
            self.assertFalse(r['fuel_reservas_cumple'])
            self.assertFalse(r['factible_bajo_hipotesis'])
            self.assertIsNotNone(r['primer_segmento_deficit_fuel'])

        def test_refinar_integracion_no_explica_deficit(self):
            a=simulate(cfg,geo,mapa,payload,7000.,'escalonado_320_380',dt=60.)
            b=simulate(cfg,geo,mapa,payload,7000.,'escalonado_320_380',dt=30.)
            self.assertLess(abs(a['consumo_total_kg']-b['consumo_total_kg']),100.)
            self.assertGreater(abs(a['margen_reserva_kg']),8000.)

        def test_benchmark_no_muta_entradas(self):
            before=deepcopy(cfg)
            simulate(cfg,geo,mapa,payload,3000.)
            self.assertEqual(before,cfg)

        def test_mach_de_curva_fuera_de_mapa_heredado(self):
            with self.assertRaises(ValueError):
                mapa.evaluar(11000.,.855)

    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Ensayo)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__=='__main__':
    raise SystemExit(main())
