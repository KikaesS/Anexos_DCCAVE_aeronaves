from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
from ecuaciones import mision as mission
from motor_calculo import integrado5 as solver
from ecuaciones.ascenso_energia import AscensoInviable
from ecuaciones.atmosfera import G
from ecuaciones.propulsion import empuje_referencia_n
CORE=Path(__file__).resolve().parents[1]

class RecoveryProposal(unittest.TestCase):
    def setUp(self):
        self.cfg={'analisis':{'modo':'dimensionar'},
            'solver':{'semilla_mtow_kg':358000.,'semilla_tw':.265,
                'max_iteraciones':12,'relajacion':1.,'tolerancia_relativa':1e-8},
            'seleccion':{'tw_min':.265,'tw_max':.6,'margen_tw':.05},
            'geometria':{'vh':.8,'vv':.08},
            'mision':{'perfil_ascenso':'energia_disponible'},
            'propulsion':{'modo_empuje':'dimensionado'}}
        self.calls=[];self.final_calls=[]

    def error(self,code='perdida',typed=True):
        physical=AscensoInviable(code,'oráculo independiente',{'cl':1.6,'clmax':1.5})
        if not typed:return physical
        return mission.DisparoInviable('Bracket físico agotado',causa=physical,
            intervalo_combustible_kg=(74000.,74000.02),residuo_combustible_kg=-4.,
            ensayos=[{'causa':code}])

    def run_candidate(self,mission_fn):
        def geometry(c,m,ws,tw,*args):
            return ({'ala':{'superficie_m2':m*G/ws},
                     'propulsion':{'empuje_total_neto_n':empuje_referencia_n(c,m,tw)}},
                    {'oew_vvip_kg':220000.,'payload_kg':55000.},{},{})
        def calculate(m,*args,**kwargs):
            self.calls.append(m)
            return mission_fn(m)
        def finalize(*args):
            self.final_calls.append(args)
            return {'mtow_kg':args[8],'advertencias':[],'comprobaciones':['finales']}
        class Constraints:
            def __init__(self,*args):pass
            def curvas(self,*args):return {'envolvente_tw':[.25]}
        with ExitStack() as stack:
            for name,value in [('mapa_del_caso',lambda *a:None),
                    ('geometria_y_pesos',geometry),('calcular_mision_4',calculate),
                    ('Restricciones',Constraints),('comprobar',lambda *a:{}),
                    ('_ajustar_colas',lambda *a:False),('_finalizar',finalize)]:
                stack.enter_context(patch.object(solver,name,value))
            return solver._candidato(self.cfg,{}, {}, [], [], [], CORE,8000.)

    def good(self,m):
        return {'masa_despegue_requerida_kg':440000.,'combustible_vuelo_kg':165000.}

    def test_recupera_geometria_sin_recalibrar_tw_y_conserva_finalizacion(self):
        def trial(m):
            if m<410000.:raise self.error()
            return self.good(m)
        result=self.run_candidate(trial)
        self.assertEqual(self.calls[:3],[358000.,393800.00000000006,433180.0000000001])
        self.assertEqual(self.calls[-1],440000.)
        retries=result['recuperacion_semilla_geometria']['intentos']
        self.assertEqual(len(retries),2)
        for event in retries:
            self.assertEqual(event['tw_anterior'],.265)
            self.assertEqual(event['tw_nuevo'],.265)
            self.assertAlmostEqual(event['superficie_nueva_m2']/event['superficie_anterior_m2'],1.1)
            self.assertAlmostEqual(event['empuje_total_nuevo_n']/event['empuje_total_anterior_n'],1.1)
            self.assertEqual(event['estado_fallo']['cl'],1.6)
        self.assertEqual(result['comprobaciones'],['finales'])
        self.assertEqual(len(self.final_calls),1)
        self.assertEqual(self.cfg['solver']['semilla_mtow_kg'],358000.)
        self.assertEqual(result['recuperacion_semilla_geometria']['semilla_original_kg'],358000.)
        self.assertTrue(result['advertencias'])

    def test_motor_fijo_nunca_crece_empuje_absoluto(self):
        self.cfg['propulsion']={'modo_empuje':'fijo','numero_motores':4,
            'empuje_motor_sin_instalar_n':299800.,'eta_instalacion_sl':.97}
        def trial(m):
            if m<410000.:raise self.error(typed=False)
            return self.good(m)
        result=self.run_candidate(trial)
        expected=4*299800*.97
        for event in result['recuperacion_semilla_geometria']['intentos']:
            self.assertAlmostEqual(event['empuje_total_anterior_n'],expected,places=8)
            self.assertAlmostEqual(event['empuje_total_nuevo_n'],expected,places=8)
            self.assertLess(event['tw_nuevo'],event['tw_anterior'])

    def test_no_reintenta_sin_potencia_excedente(self):
        with self.assertRaises(mission.DisparoInviable):
            self.run_candidate(lambda m:(_ for _ in ()).throw(self.error('sin_potencia_excedente')))
        self.assertEqual(len(self.calls),1)
        self.assertFalse(self.final_calls)

    def test_verificacion_fija_prescrita_y_politica_desactivada_no_recuperan(self):
        cases=[{'analisis':{'modo':'verificar_aeronave'}},
               {'mision':{'perfil_ascenso':'prescrito'}},
               {'solver':{**self.cfg['solver'],'recuperacion_semilla_geometria':{'activo':False}}}]
        for change in cases:
            c=deepcopy(self.cfg);c.update(change)
            self.assertIsNone(solver._proponer_semilla_recuperada(c,358000.,358000.,0,self.error()))

    def test_fallo_persistente_termina_en_tres_reintentos_y_no_finaliza(self):
        with self.assertRaisesRegex(ValueError,'agotada tras 3 intentos.*No demuestra inviabilidad global'):
            self.run_candidate(lambda m:(_ for _ in ()).throw(self.error()))
        self.assertEqual(len(self.calls),4)
        self.assertLessEqual(self.calls[-1],358000.*1.35)
        self.assertFalse(self.final_calls)

    def test_no_recupera_fallo_posterior_a_una_mision_resuelta(self):
        def trial(m):
            if len(self.calls)>1:raise self.error()
            return self.good(m)
        with self.assertRaises(mission.DisparoInviable):self.run_candidate(trial)
        self.assertEqual(len(self.calls),2)
        self.assertFalse(self.final_calls)

    def test_recuperacion_no_es_obligatoria_para_semilla_ya_valida(self):
        self.cfg['solver']['semilla_mtow_kg']=440000.
        result=self.run_candidate(self.good)
        self.assertEqual(self.calls,[440000.])
        self.assertEqual(result['recuperacion_semilla_geometria']['intentos'],[])
        self.assertEqual(result['advertencias'],[])

    def test_respetar_tope_total_mas_estricto_y_contador(self):
        self.cfg['solver']['recuperacion_semilla_geometria']={'factor_max_total':1.05,'max_intentos':2}
        self.assertAlmostEqual(solver._proponer_semilla_recuperada(self.cfg,358000.,358000.,0,self.error()),375900.)
        self.assertIsNone(solver._proponer_semilla_recuperada(self.cfg,375900.,358000.,1,self.error()))
        self.assertIsNone(solver._proponer_semilla_recuperada(self.cfg,358000.,358000.,2,self.error()))

    def test_excepcion_tipificada_preserva_causa_y_no_comparte_estado_mutable(self):
        physical=AscensoInviable('perdida','mensaje',{'cl':1.8})
        error=mission.DisparoInviable('mensaje',causa=physical,intervalo_combustible_kg=(10.,11.),ensayos=[{'x':1}])
        physical.estado['cl']=2.
        self.assertEqual(error.causa_codigo,'perdida')
        self.assertEqual(error.estado['cl'],1.8)
        self.assertEqual(error.intervalo_combustible_kg,(10.,11.))
        self.assertIsInstance(error,ValueError)

    def test_disparo_real_sin_reserva_admisible_devuelve_estado_y_bracket(self):
        class ConstantMap:
            def evaluar(self,h,mach):return 1.,.5
        cfg={'version_modelo':'5.1','propulsion':{'numero_motores':4,'modo_empuje':'fijo',
            'empuje_motor_sin_instalar_n':5000.,'eta_instalacion_sl':1.,'factor_max_continuo':1.},
            'seleccion':{'tw_min':.2},'aeropuerto':{'altitud_m':0.},
            'mision':{'paso_integracion_s':60.,'paso_altitud_energia_m':100.,
                'perfil_ascenso':'energia_disponible','fraccion_empuje_ascenso':.94,
                'alcance_nmi':1.,'mach_crucero':.3,'reserva_final_kg':1000.},
            'reabastecimiento':{'delta_cd0_receptor':0.,'cd0_contacto_adicional':0.},
            'aerodinamica':{'ar':8.,'e':.8,'cd0':.02,'cd0_to':.04,'cd0_approach':.05,
                'cd0_landing':.06,'clmax_clean':.28,'clmax_to':3.,'clmax_approach':3.,
                'clmax_landing':3.,'metodo':'prescrito'}}
        rows=[dict(nombre='Subida',tipo='ascenso',grupo='mision',altitud_m=0.,
                altitud_fin_m=100.,mach=.3,mach_fin=.3),
            dict(nombre='Cruise',tipo='crucero',grupo='mision',altitud_m=100.,mach=.3,valor=1.)]
        with self.assertRaises(mission.DisparoInviable) as caught:
            mission.calcular_mision_4(10000.,10000.*G/40.,cfg,rows,ConstantMap(),masa_seca_kg=7000.,comprobar_limites=False)
        error=caught.exception
        self.assertEqual(error.causa_codigo,'perdida')
        self.assertLess(error.residuo_combustible_kg,0.)
        self.assertGreater(error.estado['cl'],error.estado['clmax'])
        self.assertLessEqual(error.intervalo_combustible_kg[1]-error.intervalo_combustible_kg[0],.05)
        self.assertTrue(error.ensayos)
        self.assertIsInstance(error.__cause__,AscensoInviable)


if __name__=="__main__":unittest.main()
