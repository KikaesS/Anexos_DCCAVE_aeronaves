"""Distancia de misión y uso efectivo de hipótesis, con oráculos separados."""
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from ecuaciones.atmosfera import isa,G
from ecuaciones.plan_mision import preparar_alcance,distancia_transicion
from ecuaciones.trayectoria import integrar_trayectoria
from ecuaciones.aerodinamica import parametros_estado
from ecuaciones.raymer import preparar_configuracion
from ecuaciones.propulsion import MapaMotor,estado_motor
from motor_calculo.integrado5 import _ajustar_colas

ROOT=Path(__file__).resolve().parents[1]
class ConstantMap:
    def evaluar(self,h,mach):return .8,.5

class AnalisisCodigo5(unittest.TestCase):
    def setUp(self):
        self.c=json.loads((ROOT/'datos/requisitos.json').read_text(encoding='utf-8-sig'))
        self.c['mision'].update(paso_integracion_s=30.,mach_crucero=.6,espera_min=5.)
        self.c['aerodinamica']['metodo']='prescrito'
        self.c['reabastecimiento']['delta_cd0_receptor']=0.
    def seg(self,name,kind,**kw):
        return dict(nombre=name,tipo=kind,grupo='mision',**kw)
    def test_espera_sin_duracion_se_descuenta_del_destino(self):
        self.c['mision']['alcance_transporte_objetivo_nmi']=1000.
        profile=[self.seg('Espera','espera',altitud_m=6000,mach=.6),self.seg('Crucero','crucero',valor=1,altitud_m=6000,mach=.6)]
        preparar_alcance(self.c,profile)
        expected=.6*isa(6000)['a_m_s']*300/1852
        self.assertAlmostEqual(self.c['mision']['alcance_nmi'],1000-expected,places=10)
    def test_transicion_hereda_altitud_previa_como_mision(self):
        self.c['mision']['alcance_transporte_objetivo_nmi']=1000.
        profile=[self.seg('Subida','ascenso',altitud_m=0,altitud_fin_m=6000,mach=.6,mach_fin=.6,duracion_s=1200),
            self.seg('Espera','espera',mach=.6),self.seg('Crucero','crucero',valor=1,mach=.6)]
        preparar_alcance(self.c,profile)
        self.assertEqual(self.c['mision']['desglose_alcance']['detalle_transiciones'][1]['altitud_inicio_m'],6000.)
    def test_distancia_iguala_integrador_con_particiones_iguales(self):
        segment=self.seg('Transición','trayectoria',altitud_m=6000,altitud_fin_m=9000,mach=.5,mach_fin=.6,duracion_s=1200)
        expected=distancia_transicion(segment,self.c)
        _,detail=integrar_trayectoria(200000,400,6000,9000,.5,.6,1200,self.c,ConstantMap(),guardar=False,tipo_segmento='trayectoria')
        self.assertAlmostEqual(detail['alcance_horizontal_m'],expected,places=7)
    def test_mision_no_admite_objetivo_menor_que_transiciones(self):
        self.c['mision']['alcance_transporte_objetivo_nmi']=1.
        profile=[self.seg('Espera','espera',altitud_m=6000,mach=.6),self.seg('Crucero','crucero',valor=1,altitud_m=6000,mach=.6)]
        with self.assertRaisesRegex(ValueError,'transiciones superan'):preparar_alcance(self.c,profile)
    def test_perturbar_cd0_cambia_polar_y_consumo(self):
        base=parametros_estado(self.c,6000,.6)
        cc=deepcopy(self.c);cc['_factor_cd0_escenario']=1.1
        changed=parametros_estado(cc,6000,.6)
        self.assertAlmostEqual(changed['cd0'],1.1*base['cd0'],places=12)
        a,_=integrar_trayectoria(200000,400,6000,6000,.6,.6,1800,self.c,ConstantMap(),guardar=False,tipo_segmento='crucero')
        b,_=integrar_trayectoria(200000,400,6000,6000,.6,.6,1800,cc,ConstantMap(),guardar=False,tipo_segmento='crucero')
        self.assertLess(b,a)
    def test_tsfc_manual_usa_mapa_elegido_y_rating_mct(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tests') as td:
            td=Path(td);file=td/'mapa.csv'
            rows=['rating;altitud_m;mach;alpha;tsfc_h_inv']
            for rating,alpha,tsfc in [('takeoff',1.,.4),('max_continuo',.7,.6)]:
                for h in [0,12000]:
                    for mach in [0,.9]:rows.append(f'{rating};{h};{mach};{alpha};{tsfc}')
            file.write_text('\n'.join(rows),encoding='utf-8')
            opts=td/'opciones.json'
            opts.write_text(json.dumps({'activo':True,'edicion':'edicion_6','clase':'jet_transport',
                'parametros':{'propulsion.tsfc_crucero_h_inv':{'modo':'manual','valor':.3}}}),encoding='utf-8')
            self.c['estimaciones']={'archivo':str(opts)};self.c['propulsion']['archivo_mapa_motor']=str(file)
            preparar_configuracion(self.c,ROOT)
            self.assertAlmostEqual(self.c['propulsion']['factor_tsfc'],.5)
            model=MapaMotor(file,self.c['propulsion']['factor_tsfc'])
            self.assertAlmostEqual(estado_motor(self.c,model,6000,.6,rating='max_continuo')['tsfc_h_inv'],.3)
            self.assertAlmostEqual(estado_motor(self.c,model,6000,.6,rating='takeoff')['tsfc_h_inv'],.2)
    def test_cola_vertical_no_retiene_maximo_transitorio(self):
        self.c['_colas_base']={'vh':.9,'vv':.08}
        self.c['control'].update(activo=False,redimensionar_colas=True,vv_max=.16)
        self.c['geometria']['vv']=.15
        geo={'ala':{'superficie_m2':500.,'envergadura_m':70.,'mac_m':8.}}
        stability={'sv_oei_min_aprox_m2':130.}
        _ajustar_colas(self.c,geo,{}, {},400000.,{},None,stability)
        expected=max(.08,130*self.c['geometria']['brazo_vertical_m']/(500*70)*(1+1e-6))
        self.assertAlmostEqual(self.c['geometria']['vv'],expected,places=12)
        self.assertLess(self.c['geometria']['vv'],.15)
    def test_cola_horizontal_independiente_de_valor_iterado(self):
        self.c['_colas_base']={'vh':.9,'vv':.08}
        self.c['control'].update(activo=True,redimensionar_colas=True,vh_max=1.5)
        geo={'ala':{'superficie_m2':500.,'envergadura_m':70.,'mac_m':8.},'empenajes':{}}
        def state(cfg,*args):
            return {'margen_estatico_min':.06,'trim_cumple':cfg['geometria']['vh']>=1.1}
        values=[]
        for initial in [.95,1.45]:
            cc=deepcopy(self.c);cc['geometria']['vh']=initial
            with patch('motor_calculo.integrado5.comprobar',side_effect=state):
                _ajustar_colas(cc,geo,{}, {},400000.,{},None,{'sv_oei_min_aprox_m2':100.})
            values.append(cc['geometria']['vh'])
        self.assertAlmostEqual(values[0],values[1],places=12)
        self.assertLess(abs(values[0]-1.1),1e-5)

if __name__=='__main__':unittest.main()
