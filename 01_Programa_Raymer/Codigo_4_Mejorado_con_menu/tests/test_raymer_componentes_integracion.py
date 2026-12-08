"""Selección de partidas: balance híbrido, trazabilidad y dominios explícitos."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ecuaciones.componentes import estimar_componentes,modelo_predeterminado
from ecuaciones.geometria import ala,enriquecer
from ecuaciones.pesos import masas
from ecuaciones.raymer_componentes import calcular_componente

ROOT=Path(__file__).resolve().parents[1]


class SelectorComponentesRaymer(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        self.model=deepcopy(modelo_predeterminado())
        ref=self.model['referencia'];self.m0=ref['mtow_kg']
        self.cfg['_modelo_componentes']=self.model
        self.cfg['masas'].update(metodo_oew='componentes',factor_tecnologia_oew=1.,n_ultimo=3.75)
        self.cfg['geometria'].update(espesor_relativo=ref['espesor_relativo'],flecha_cuarto_cuerda_deg=ref['flecha_deg'])
        self.cfg['aerodinamica']['ar']=ref['envergadura_m']**2/ref['superficie_m2']
        wing=ala(self.m0,self.m0*9.80665/ref['superficie_m2'],self.cfg['aerodinamica']['ar'],self.cfg['geometria']['taper'])
        self.geometry={'ala':wing,'fuselaje':{'longitud_m':ref['longitud_m'],
            'longitud_cabina_m':ref['longitud_m']-self.cfg['geometria']['nariz_m']-self.cfg['geometria']['cono_cola_m'],
            'diametro_equivalente_m':ref['diametro_m']},
            'empenajes':{'horizontal_m2':ref['horizontal_m2'],'vertical_m2':ref['vertical_m2']},
            'propulsion':{'empuje_motor_neto_n':ref['empuje_motor_neto_n']},'combustible':{}}
        enriquecer(self.geometry,self.cfg)
        self.base=estimar_componentes(self.m0,self.cfg,self.geometry)

    def select(self,specs):
        cfg=deepcopy(self.cfg)
        cfg['_opciones_estimacion']={'activo':True,'componentes':specs}
        return cfg

    def historical(self,**inputs):
        return dict(modo='historico',edicion='edicion_6',entradas=inputs)

    def test_todas_actuales_y_desactivadas_preservan_filas(self):
        keys=['ala','fuselaje','cola_horizontal','cola_vertical','tren_principal','tren_morro']
        cfg=self.select({key:{'modo':'modelo_actual'} for key in keys})
        self.assertEqual(estimar_componentes(self.m0,cfg,self.geometry),self.base)
        cfg['_opciones_estimacion'].update(activo=False,componentes={'ala':self.historical()})
        self.assertEqual(estimar_componentes(self.m0,cfg,self.geometry),self.base)

    def test_ala_sustituye_sin_renormalizar_y_cierra_oew(self):
        cfg=self.select({'ala':self.historical(area_control_m2=80.)})
        before_cfg=deepcopy(cfg);before_geo=deepcopy(self.geometry)
        rows=estimar_componentes(self.m0,cfg,self.geometry)
        self.assertEqual(rows[1:],self.base[1:])
        row=rows[0];wing=self.geometry['ala'];g=cfg['geometria']
        expected=calcular_componente('ala',dict(masa_diseno_kg=self.m0,nz_ultimo=3.75,
            superficie_m2=wing['superficie_m2'],ar=wing['envergadura_m']**2/wing['superficie_m2'],
            espesor_relativo_raiz=g['espesor_relativo'],taper=g['taper'],
            flecha_cuarto_deg=g['flecha_cuarto_cuerda_deg'],area_control_m2=80.))
        self.assertAlmostEqual(row['masa_kg'],expected['masa_kg'])
        self.assertEqual((row['x_m'],row['z_m']),(self.base[0]['x_m'],self.base[0]['z_m']))
        estimate=masas(self.m0,cfg,None,self.geometry)
        baseline=masas(self.m0,self.cfg,None,self.geometry)
        self.assertAlmostEqual(estimate['oew_vvip_kg']-baseline['oew_vvip_kg'],row['masa_kg']-self.base[0]['masa_kg'])
        self.assertAlmostEqual(estimate['oew_vvip_kg'],sum(r['masa_kg'] for r in estimate['componentes']))
        self.assertEqual(cfg,before_cfg);self.assertEqual(self.geometry,before_geo)

    def test_override_explicito_y_factor_tecnologico_trazado(self):
        cfg=self.select({'ala':self.historical(area_control_m2=80.,masa_diseno_kg=self.m0/2)})
        cfg['masas']['factor_tecnologia_oew']=.9
        row=estimar_componentes(self.m0,cfg,self.geometry)[0]
        result=row['estimaciones_historicas'][0]
        self.assertEqual(result['entradas_usadas']['masa_diseno_kg'],self.m0/2)
        self.assertIn('explícito',result['origen_entradas']['masa_diseno_kg'])
        self.assertTrue(any('factor_tecnologia_oew no aplicado' in x for x in result['advertencias']))
        unscaled=deepcopy(cfg);unscaled['masas']['factor_tecnologia_oew']=1.
        self.assertEqual(row['masa_kg'],estimar_componentes(self.m0,unscaled,self.geometry)[0]['masa_kg'])

    def test_seis_componentes_con_auxiliares_explicitos(self):
        main=dict(masa_aterrizaje_kg=300000.,nl_ultimo=4.5,longitud_extendida_m=2.,
            numero_ruedas=16,numero_amortiguadores=4,velocidad_stall_m_s=65.,kmp=1.)
        nose=dict(masa_aterrizaje_kg=300000.,nl_ultimo=4.5,longitud_extendida_m=1.5,
            numero_ruedas=2,knp=1.)
        specs={'ala':self.historical(area_control_m2=80.),
            'fuselaje':self.historical(longitud_estructural_m=60.,profundidad_estructural_m=6.,kdoor=1.,klg=1.),
            'cola_horizontal':self.historical(ancho_fuselaje_m=2.,radio_giro_cabeceo_m=12.,
                flecha_cuarto_deg=35.,area_elevador_m2=35.,kuht=1.),
            'cola_vertical':self.historical(altura_ht_sobre_hv=0.,radio_giro_guinada_m=40.,flecha_cuarto_deg=40.),
            'tren_principal':self.historical(**main),'tren_morro':self.historical(**nose)}
        rows=estimar_componentes(self.m0,self.select(specs),self.geometry)
        self.assertEqual(len(rows),len(self.base))
        gear=next(r for r in rows if r['grupo']=='Tren de aterrizaje')
        self.assertAlmostEqual(gear['masa_kg'],calcular_componente('tren_principal',main)['masa_kg']+calcular_componente('tren_morro',nose)['masa_kg'])
        self.assertEqual(len(gear['estimaciones_historicas']),2)
        self.assertTrue(all('estimaciones_historicas' in r for r in rows[:5]))
        self.assertEqual(rows[5:],self.base[5:])

    def test_rechazos_de_seleccion_y_auxiliares(self):
        invalid=[{'ala':{'modo':'historico','edicion':'edicion_7','entradas':{}}},
            {'ala':{'modo':'manual'}},{'no_existe':{'modo':'modelo_actual'}},
            {'tren_principal':self.historical()},
            {'ala':self.historical()},
            {'fuselaje':self.historical(kdoor=1.,klg=1.)},
            {'ala':self.historical(area_control_m2=80.,masa_diseno_kg_error=1.)}]
        for specs in invalid:
            with self.subTest(specs=specs),self.assertRaises(ValueError):
                estimar_componentes(self.m0,self.select(specs),self.geometry)


if __name__=='__main__':unittest.main()
