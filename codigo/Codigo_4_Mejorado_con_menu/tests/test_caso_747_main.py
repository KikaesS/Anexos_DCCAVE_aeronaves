"""Casos747 por la API de carga de main/GUI, sin resolver el avión.

Comprueba elecciones pendientes y cargas reales; el alcance se integra con
cinemática/temperatura ISA independiente, sin usar el integrador de misión.
"""
from copy import deepcopy
import csv
import hashlib
import json
import math
from pathlib import Path
import unittest

from configurar_estimaciones import cargar_previsualizacion
from ecuaciones.geometria import dimensionar
from ecuaciones.pesos import masas
from motor_calculo.solver import cargar

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'datos/casos/boeing_747_main'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def case_paths(variant):
    return DATA/f'requisitos_747_{variant}.json',DATA/f'opciones_747_{variant}.json'


def snapshot():
    # Sólo entradas: las ejecuciones main pueden estar escribiendo resultados
    # simultáneamente. No se observa ni modifica su directorio de salida.
    files=[ROOT/'datos/requisitos.json',ROOT/'datos/opciones_estimacion.json',
        ROOT/'datos/mapa_motor.csv',ROOT/'datos/modelo_componentes.json',
        *DATA.glob('*.json'),*DATA.glob('*.csv')]
    return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def horizontal_transition(row,intervals=4096):
    """Integral independiente de sqrt(V²-hdot²), con h/M lineales.

    Temperatura ISA estándar:288.15-.0065h hasta11000m,216.65K después;
    a=sqrt(1.4*287.05287*T). No llama a isa() ni al código de trayectoria.
    """
    h0=float(row['altitud_m']);h1=float(row['altitud_fin_m'])
    m0=float(row['mach']);m1=float(row['mach_fin'])
    duration=float(row['duracion_s']);vz=(h1-h0)/duration
    integral=0.
    for i in range(intervals+1):
        f=i/intervals
        h=h0+f*(h1-h0);mach=m0+f*(m1-m0)
        temperature=288.15-.0065*h if h<=11000 else 216.65
        speed=mach*math.sqrt(1.4*287.05287*temperature)
        if speed<=abs(vz):
            raise AssertionError('Trayectoria cinemáticamente imposible')
        value=math.sqrt(speed*speed-vz*vz)
        integral+=value*(1 if i in (0,intervals) else 4 if i%2 else 2)
    return integral*duration/(3*intervals)


class Caso747Main(unittest.TestCase):
    def setUp(self):
        self.before=snapshot()

    def tearDown(self):
        self.assertEqual(snapshot(),self.before,'Una carga/previsualización modificó entradas')

    def preview(self,variant,choices=None):
        config,options=case_paths(variant)
        selected=read(options) if choices is None else choices
        original=deepcopy(selected)
        loaded=cargar_previsualizacion(config,options,selected,root=ROOT)
        self.assertEqual(selected,original,'La previsualización modificó las elecciones pendientes')
        return loaded

    def test_casos_sin_arrastre_de_vvip_ni_aar(self):
        expected_payload=606000*.45359237-220128
        for variant in ('manual','raymer6'):
            with self.subTest(variante=variant):
                cfg,_,_,_,segments,_,_=self.preview(variant)
                self.assertIn('747',cfg['nombre'])
                self.assertAlmostEqual(cfg['masas']['payload_kg'],expected_payload,delta=.5)
                for key in ('interior_vvip_adicional_kg','sistemas_adicionales_kg','redundancia_adicional_kg'):
                    self.assertEqual(cfg['masas'][key],0.)
                self.assertFalse(cfg['masas'].get('archivo_payload'))
                self.assertFalse(cfg['masas'].get('archivo_inventario_vvip'))
                self.assertFalse(cfg.get('_inventario_vvip'))
                self.assertFalse(any(s['tipo']=='reabastecimiento' for s in segments))
                for key in ('masa_sistema_kg','delta_cd0_receptor','cd0_contacto_adicional'):
                    self.assertEqual(cfg['reabastecimiento'][key],0.)
                self.assertFalse(cfg['maniobras']['incluir_giro'])
                self.assertTrue(cfg['control']['activo'])
                self.assertFalse(cfg['control']['redimensionar_colas'])

    def test_pesos_son_alternativas_y_crew_se_suma_una_vez(self):
        fixed=self.preview('manual')[0]
        historical=self.preview('raymer6')[0]
        self.assertEqual(fixed['masas']['metodo_oew'],'vacio_manual')
        self.assertEqual(historical['masas']['metodo_oew'],'raymer_historico')
        for mass in (400000.,447695.):
            known=masas(mass,fixed,None)
            predicted=masas(mass,historical,None)
            self.assertAlmostEqual(known['vacio_sin_crew_kg'],218928.)
            self.assertAlmostEqual(known['oew_vvip_kg'],220128.)
            # Tabla3.1 Raymer6, jet transport en MKS; coeficientes del libro,
            # independientes del catálogo devuelto por la API bajo prueba.
            expected=.97*mass**(-.06)*mass
            self.assertAlmostEqual(predicted['vacio_sin_crew_kg'],expected,places=7)
            self.assertAlmostEqual(predicted['oew_vvip_kg'],expected+1200.,places=7)
            self.assertEqual(predicted['crew_referencia_deducido_kg'],0.)
            self.assertNotIn('componentes',known)
            self.assertNotIn('componentes',predicted)

    def test_previsualizacion_aplica_ediciones_pendientes_sin_guardar(self):
        _,options=case_paths('manual')
        pending=read(options)
        pending['parametros']['aerodinamica.ar'].update(modo='manual',valor=9.25)
        pending['parametros']['masas.vacio_sin_crew_kg'].update(modo='manual',valor=210000.)
        pending['parametros']['propulsion.tsfc_crucero_h_inv'].update(modo='manual',valor=.45)
        cfg=self.preview('manual',pending)[0]
        self.assertEqual(cfg['aerodinamica']['ar'],9.25)
        self.assertAlmostEqual(cfg['propulsion']['factor_tsfc'],.9,places=12)
        self.assertEqual(masas(447695.,cfg,None)['vacio_sin_crew_kg'],210000.)
        # La copia guardada sigue con otro valor: cargar GUI ha usado el cambio
        # en memoria, no ha ignorado la elección para releer el archivo antiguo.
        self.assertEqual(read(options)['parametros']['masas.vacio_sin_crew_kg']['valor'],218928.)

    def test_previsualizacion_puede_cambiar_el_metodo_de_peso(self):
        _,options=case_paths('raymer6')
        pending=read(options)
        pending['parametros']['masas.fraccion_vacio']['modo']='modelo_actual'
        pending['parametros']['masas.vacio_sin_crew_kg'].update(modo='manual',valor=205000.)
        cfg=self.preview('raymer6',pending)[0]
        self.assertEqual(cfg['masas']['metodo_oew'],'vacio_manual')
        self.assertEqual(masas(400000.,cfg,None)['vacio_sin_crew_kg'],205000.)

    def test_carga_main_y_preview_equivalentes_para_opciones_guardadas(self):
        for variant in ('manual','raymer6'):
            with self.subTest(variante=variant):
                config,_=case_paths(variant)
                actual=cargar(ROOT,config)
                preview=self.preview(variant)
                # La única diferencia deliberada es convertir la ruta de
                # opciones a absoluta y adjuntar las elecciones en memoria.
                def semantic(cfg):
                    result=deepcopy(cfg)
                    result.pop('estimaciones',None)
                    return result
                self.assertEqual(semantic(actual[0]),semantic(preview[0]))
                self.assertEqual(actual[1],preview[1])
                self.assertEqual(actual[3:],preview[3:])

    def test_perfil_principal_7000nmi_con_cinematica_independiente(self):
        for variant in ('manual','raymer6'):
            with self.subTest(variante=variant):
                cfg,_,_,_,segments,_,_=self.preview(variant)
                principal=[s for s in segments if s['grupo']=='mision']
                cruises=[s for s in principal if s['tipo']=='crucero']
                transitions=[s for s in principal if s['tipo'] not in ('fraccion','crucero')]
                fraction=sum(float(s['valor']) for s in cruises)
                self.assertAlmostEqual(fraction,1.,places=12)
                distance=cfg['mision']['alcance_nmi']*fraction*1852
                distance+=sum(horizontal_transition(s) for s in transitions)
                self.assertAlmostEqual(distance/1852,7000.,delta=.005,
                    msg='El objetivo debe incluir ascenso/descenso/steps y excluir reservas')
                self.assertLess(cfg['mision']['alcance_nmi'],7000.)
                self.assertEqual(cfg['mision']['alternativo_nmi'],250.)
                self.assertTrue(any(s['grupo']=='reserva' and s['tipo']=='alternativo' for s in segments))
                reserve_seen=False;last_end=None
                for row in segments:
                    if row['grupo']=='reserva':reserve_seen=True
                    else:self.assertFalse(reserve_seen,'Reaparece misión después de reservas')
                    if row['tipo']=='fraccion':continue
                    start=(float(row['altitud_m']),float(row['mach']))
                    if last_end is not None:
                        self.assertAlmostEqual(start[0],last_end[0],places=7)
                        self.assertAlmostEqual(start[1],last_end[1],places=10)
                    last_end=(float(row['altitud_fin_m'] or row['altitud_m']),float(row['mach_fin'] or row['mach']))

    def test_referencias_no_se_convierten_en_datos_certificados_del_modelo(self):
        refs=read(DATA/'referencias_747.json')
        self.assertTrue(refs['no_validacion_completa'])
        cfg,_,models,_,_,zones,_=self.preview('manual')
        ref=refs['datos_publicados']
        self.assertEqual(cfg['geometria']['envergadura_max_m'],ref['envergadura_m'])
        self.assertAlmostEqual(cfg['solver']['semilla_mtow_kg'],ref['mtow_kg'])
        self.assertAlmostEqual(cfg['aeropuerto']['beta_landing_diseno'],ref['mlw_kg']/ref['mtow_kg'])
        point={'ws_n_m2':cfg['seleccion']['ws_objetivo_n_m2'],'tw':cfg['seleccion']['tw_min']}
        geo=dimensionar(ref['mtow_kg'],point,cfg,zones,models['longitud'])
        self.assertAlmostEqual(geo['ala']['superficie_m2'],554.,places=8)
        self.assertEqual(geo['fuselaje']['longitud_m'],ref['longitud_m'])
        self.assertAlmostEqual(geo['propulsion']['empuje_motor_sin_instalar_n'],ref['empuje_motor_sin_instalar_n'],places=7)
        # Una segunda geometría sin resolver muestra que la semilla/rating no
        # fijan la aeronave: T y S crecen con masa a W/S y T/W constantes.
        larger=dimensionar(ref['mtow_kg']*1.1,point,cfg,zones,models['longitud'])
        self.assertAlmostEqual(larger['ala']['superficie_m2']/geo['ala']['superficie_m2'],1.1)
        self.assertAlmostEqual(larger['propulsion']['empuje_motor_sin_instalar_n']/geo['propulsion']['empuje_motor_sin_instalar_n'],1.1)

    def test_se_rechazan_conflictos_y_limites_de_entradas_antes_del_solver(self):
        _,options=case_paths('manual')
        conflict=read(options)
        conflict['parametros']['masas.fraccion_vacio']['modo']='historico'
        with self.assertRaises(ValueError):
            self.preview('manual',conflict)
        invalid=read(options)
        invalid['parametros']['aerodinamica.e'].update(modo='manual',valor=1.2)
        with self.assertRaises(ValueError):
            self.preview('manual',invalid)


if __name__=='__main__':unittest.main()
