"""Ascenso libre: oráculo cerrado con drag constante y fallos físicos explícitos."""
from copy import deepcopy
import math
import unittest
from unittest.mock import patch

from ecuaciones.atmosfera import G,isa
from ecuaciones.ascenso_energia import integrar_ascenso_energia,AscensoInviable


class ConstantMap:
    def evaluar(self,h,mach):return 1.,.5


def constant_atmosphere(h,delta=0.):
    return {'T_k':216.65,'rho_kg_m3':1.,'a_m_s':300.,'p_pa':60000.}


def constant_polar(cfg,h,mach):
    # q=5000Pa a V=100m/s; S=40m² da D=4000N.
    return dict(cd0=.02,k=0.,clmax_clean=2.,clmax_to=3.,clmax_approach=3.,clmax_landing=3.,
                cd0_to=.04,cd0_approach=.05,cd0_landing=.06)


class AscensoEnergia(unittest.TestCase):
    def setUp(self):
        self.cfg={'version_modelo':'5.1','propulsion':{'numero_motores':4,'modo_empuje':'fijo',
            'empuje_motor_sin_instalar_n':5000.,'eta_instalacion_sl':1.,'factor_max_continuo':1.,
            'cd0_motor_parado':.003,'cd0_trim_oei':.002},
            'seleccion':{'tw_min':.2},'mision':{'paso_integracion_s':60.,'paso_altitud_energia_m':100.},
            'aeropuerto':{'altitud_m':0.},'aerodinamica':{'ar':8.,'e':.8,'cd0':.02,
                'cd0_to':.04,'cd0_approach':.05,'cd0_landing':.06,'clmax_clean':2.,
                'clmax_to':3.,'clmax_approach':3.,'clmax_landing':3.,'metodo':'prescrito'}}
        self.map=ConstantMap()

    def run_constant(self,**kwargs):
        with patch('ecuaciones.ascenso_energia.isa',side_effect=constant_atmosphere),\
             patch('ecuaciones.ascenso_energia.parametros_estado',side_effect=constant_polar):
            return integrar_ascenso_energia(10000.,40.,12000.,14000.,1/3,1/3,self.cfg,self.map,**kwargs)

    def test_oraculo_analitico_masa_tiempo_y_balance(self):
        mass,detail=self.run_constant()
        thrust,drag,v,c=20000.,4000.,100.,.5
        exact_mass=10000*math.exp(-c*thrust*2000/(3600*v*(thrust-drag)))
        burn=c*thrust/(3600*G)
        exact_time=(10000-exact_mass)/burn
        self.assertAlmostEqual(mass,exact_mass,places=7)
        self.assertAlmostEqual(detail['duracion_s'],exact_time,places=7)
        self.assertAlmostEqual(10000-mass,detail['combustible_consumido_kg'],places=10)
        self.assertEqual(detail['combustible_recibido_kg'],0.)
        self.assertEqual(detail['altitud_final_m'],14000.)
        self.assertTrue(detail['factible_ascenso'])
        self.assertEqual(detail['estados'][0]['configuracion'],'clean')
        self.assertGreater(detail['alcance_horizontal_m'],0.)
        self.assertLess(detail['alcance_horizontal_m'],v*detail['duracion_s'])

    def test_menos_empuje_menos_caudal_mas_tiempo_no_ahorro_inventado(self):
        _,full=self.run_constant()
        _,partial=self.run_constant(fraccion_empuje=.8)
        self.assertLess(partial['estados'][0]['gasto_combustible_kg_s'],full['estados'][0]['gasto_combustible_kg_s'])
        self.assertGreater(partial['duracion_s'],full['duracion_s'])
        # Con TSFC constante y MISMA V(h), la penalización por drag aumenta
        # T/(T-D): bajar throttle no implica ahorrar combustible integrado.
        self.assertGreater(partial['combustible_consumido_kg'],full['combustible_consumido_kg'])
        self.assertTrue(all(abs(s['ratio_empuje']-.8)<1e-12 for s in partial['estados']))

    def test_energia_con_derivada_isa_y_mach_variable(self):
        mass,detail=integrar_ascenso_energia(10000.,40.,1000.,3000.,.3,.4,self.cfg,self.map,
                                           fraccion_empuje=.9)
        self.assertLess(mass,10000.)
        for st in detail['estados'][::max(1,len(detail['estados'])//12)]:
            h=st['h'];eps=.01
            def speed(alt):return (.3+.1*(alt-1000)/2000)*isa(alt)['a_m_s']
            dvdh=(speed(h+eps)-speed(h-eps))/(2*eps)
            self.assertAlmostEqual(st['dV_dh'],dvdh,places=9)
            hdot=st['dh_dt_m_s'];v=st['velocidad_m_s'];m=st['masa_kg']
            drag=st['q_pa']*40*(st['cd0']+st['k']*st['cl']**2)
            lhs=(st['empuje_requerido_n']-drag)*v/(m*G)
            rhs=hdot+v/G*dvdh*hdot
            self.assertAlmostEqual(lhs,rhs,places=7)
            self.assertLess(abs(st['residuo_energia_n']),1e-8)
            self.assertLessEqual(st['ratio_empuje'],1.)

    def test_schedule_rompe_paso_y_no_teletransporta_mach(self):
        schedule=[{'altitud_m':12000.,'mach':1/3},
                  {'altitud_m':13000.,'mach':.4},
                  {'altitud_m':14000.,'mach':.42}]
        with patch('ecuaciones.ascenso_energia.isa',side_effect=constant_atmosphere),\
             patch('ecuaciones.ascenso_energia.parametros_estado',side_effect=constant_polar):
            _,d=integrar_ascenso_energia(10000.,40.,12000.,14000.,1/3,.42,
                self.cfg,self.map,schedule=schedule)
        at_break=[s for s in d['estados'] if abs(s['h']-13000)<1e-7]
        self.assertTrue(at_break)
        self.assertTrue(all(abs(s['mach']-.4)<1e-12 for s in at_break))
        self.assertAlmostEqual(d['mach_final'],.42)

    def test_oei_aplica_factor_motores_una_vez_y_guarda_drag(self):
        _,d=self.run_constant(motores_operativos=3)
        s=d['estados'][0]
        self.assertAlmostEqual(s['alpha'],.75)
        self.assertAlmostEqual(s['empuje_disponible_n'],15000.)
        self.assertAlmostEqual(s['cd0'],.025)
        self.assertAlmostEqual(s['cd'],s['cd0']+s['k']*s['cl']**2)

    def test_rating_to_no_se_cambia_para_esconder_limite(self):
        self.cfg['propulsion']['limite_tiempo_takeoff_s']=1.
        with self.assertRaises(AscensoInviable) as got:self.run_constant(rating_motor='takeoff')
        self.assertEqual(got.exception.codigo,'limite_rating')
        self.assertEqual(got.exception.estado['rating'],'takeoff')

    def test_acumulacion_rating_entre_tramos(self):
        self.cfg['propulsion']['limite_tiempo_takeoff_s']=300.
        _,d=self.run_constant(rating_motor='takeoff',rating_anterior='takeoff',tiempo_rating_inicial_s=100.)
        self.assertEqual(d['estados'][0]['tiempo_rating_s'],100.)
        self.assertAlmostEqual(d['tiempo_rating_final_s'],100+d['duracion_s'])
        self.assertTrue(all(s['rating_temporal_cumple'] is True for s in d['estados']))
        with self.assertRaisesRegex(AscensoInviable,'limite_rating'):
            self.run_constant(rating_motor='takeoff',rating_anterior='takeoff',tiempo_rating_inicial_s=299.)

    def test_rechaza_sin_exceso_perdida_factor_singular_y_timeout(self):
        with self.assertRaisesRegex(AscensoInviable,'sin_potencia_excedente'):
            self.run_constant(fraccion_empuje=.1)
        with patch('ecuaciones.ascenso_energia.isa',side_effect=constant_atmosphere),\
             patch('ecuaciones.ascenso_energia.parametros_estado',side_effect=constant_polar):
            with self.assertRaisesRegex(AscensoInviable,'perdida'):
                integrar_ascenso_energia(10000.,1.,12000.,14000.,1/3,1/3,self.cfg,self.map)
            with self.assertRaisesRegex(AscensoInviable,'factor_energia'):
                integrar_ascenso_energia(10000.,40.,12000.,12100.,.8,.1,self.cfg,self.map)
        with self.assertRaisesRegex(AscensoInviable,'tiempo_maximo'):
            self.run_constant(tiempo_max_s=10.)

    def test_guardar_false_preserva_balance_extremos_y_tiempo(self):
        m,a=self.run_constant()
        n,b=self.run_constant(guardar=False)
        self.assertEqual(b['estados'],[])
        self.assertEqual(m,n)
        for key in ('duracion_s','combustible_consumido_kg','masa_min_subpasos_kg','masa_max_subpasos_kg'):
            self.assertEqual(a[key],b[key])
        self.assertLessEqual(b['masa_min_subpasos_kg'],n+1e-6)
        self.assertEqual(b['masa_max_subpasos_kg'],10000.)

    def test_refinamiento_no_cambia_tiempo_o_consumo(self):
        _,coarse=self.run_constant()
        self.cfg['mision']['paso_altitud_energia_m']=25.
        _,fine=self.run_constant()
        self.assertAlmostEqual(coarse['duracion_s'],fine['duracion_s'],places=7)
        self.assertAlmostEqual(coarse['combustible_consumido_kg'],fine['combustible_consumido_kg'],places=7)

    def test_cerca_de_techo_no_simula_llegada_al_objetivo(self):
        # Sólo 0.4 N de empuje excedente al inicio: hay ascenso positivo,
        # pero alcanzar 2 km no cabe en el límite declarado de 120 s.
        self.cfg['propulsion']['empuje_motor_sin_instalar_n']=1000.1
        with self.assertRaises(AscensoInviable) as got:self.run_constant(tiempo_max_s=120.)
        self.assertEqual(got.exception.codigo,'tiempo_maximo')
        self.assertLess(got.exception.estado['h'],12001.)

    def test_entradas_imposibles_no_se_recortan(self):
        for frac in (0.,1.1,float('nan')):
            with self.assertRaises(ValueError):self.run_constant(fraccion_empuje=frac)
        with self.assertRaisesRegex(ValueError,'coincide'):
            self.run_constant(schedule=[{'altitud_m':12000.,'mach':.4},{'altitud_m':14000.,'mach':.4}])


if __name__=='__main__':unittest.main()
