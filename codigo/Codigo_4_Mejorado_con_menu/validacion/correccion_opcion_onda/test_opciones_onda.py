"""Prueba original y propuesta sin sustituir archivos del programa instalado."""
from pathlib import Path
from copy import deepcopy
import argparse, importlib.util, json, sys, unittest
HERE=Path(__file__).resolve().parent
CODE=Path(r'C:\Users\<usuario>\Desktop\Memoria_AAFR_redactar\codigo\codigo_5')
sys.path.insert(0,str(CODE))
original_spec=importlib.util.spec_from_file_location('raymer_original_archivado',HERE/'raymer_original.py')
original=importlib.util.module_from_spec(original_spec)
original_spec.loader.exec_module(original)
parser=argparse.ArgumentParser();parser.add_argument('--target',type=Path,default=HERE/'raymer.py');args=parser.parse_args()
spec=importlib.util.spec_from_file_location('raymer_propuesto',args.target)
propuesto=importlib.util.module_from_spec(spec)
spec.loader.exec_module(propuesto)
FLAG='incluir_onda_modelo_actual'

def options(strategy,flag='ausente'):
    cd={'modo':'historico','correlacion':'cd0'}
    if flag!='ausente':cd[FLAG]=flag
    return {'activo':True,'edicion':'edicion_6','clase':'jet_transport',
        'estrategia_aerodinamica':strategy,'parametros':{'aerodinamica.cd0':cd}}

class OpcionesOnda(unittest.TestCase):
    def test_propuesta_conserva_ausente_none_false_true(self):
        for strategy in ('raymer_first_order','raymer_cfe','raymer_ld','por_parametro'):
            for flag in ('ausente',None,False,True):
                with self.subTest(strategy=strategy,flag=flag):
                    opts=options(strategy,flag);before=deepcopy(opts)
                    result=propuesto.expandir_estrategia(opts)
                    selected=result['parametros']['aerodinamica.cd0']
                    self.assertEqual(opts,before,'No mutar opciones del usuario')
                    if flag=='ausente':self.assertNotIn(FLAG,selected)
                    else:self.assertIs(selected[FLAG],flag)
                    self.assertEqual(bool(selected.get(FLAG,False)),flag is True)
                    self.assertEqual(propuesto.expandir_estrategia(result),result,'Expansion idempotente')

    def test_reproduce_bug_original_true(self):
        for strategy in ('raymer_first_order','raymer_cfe','raymer_ld'):
            with self.subTest(strategy=strategy):
                result=original.expandir_estrategia(options(strategy,True))
                self.assertNotIn(FLAG,result['parametros']['aerodinamica.cd0'])

    def test_sin_opcion_resultados_identicos(self):
        for strategy in ('raymer_first_order','raymer_cfe','raymer_ld','por_parametro'):
            with self.subTest(strategy=strategy):
                opts=options(strategy)
                self.assertEqual(original.expandir_estrategia(opts),propuesto.expandir_estrategia(opts))

    def test_opcion_efectiva_solo_true_conserva_onda(self):
        # Valor controlado para comprobar propagacion, no una onda validada.
        cfg0=json.loads((CODE/'datos/casos/revision51/b737_800.json').read_text(encoding='utf-8-sig'))
        cfg0['_raymer_catalogo']=original.cargar_catalogo(CODE)
        polar={'cd0':.020,'k':.045,'cd0_to':.040,'cd0_landing':.060,
            'cd0_approach':.050,'delta_cd_onda':.003}
        for strategy in ('raymer_first_order','raymer_cfe','raymer_ld'):
            for flag in ('ausente',None,False,True):
                with self.subTest(strategy=strategy,flag=flag):
                    cfg=deepcopy(cfg0)
                    cfg['_opciones_estimacion']=propuesto.expandir_estrategia(options(strategy,flag))
                    result=propuesto.aplicar_polar(deepcopy(polar),cfg,h_m=10000.,mach=.78)
                    self.assertEqual(result['delta_cd_onda'],.003 if flag is True else 0.)
                    self.assertAlmostEqual(result['cd0']-result['cd0_base_limpia'],.003 if flag is True else 0.)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(OpcionesOnda))
    rows=[]
    for strategy in ('raymer_first_order','raymer_cfe','raymer_ld','por_parametro'):
        for flag in ('ausente',None,False,True):
            old=original.expandir_estrategia(options(strategy,flag))['parametros']['aerodinamica.cd0']
            new=propuesto.expandir_estrategia(options(strategy,flag))['parametros']['aerodinamica.cd0']
            rows.append({'estrategia':strategy,'solicitada':flag,'original_presente':FLAG in old,'original_valor':old.get(FLAG),'propuesta_presente':FLAG in new,'propuesta_valor':new.get(FLAG),'onda_activada_propuesta':bool(new.get(FLAG,False))})
    (HERE/'RESULTADO_TEST_OPCIONES_ONDA.json').write_text(json.dumps({'exito':result.wasSuccessful(),'metodos_prueba':result.testsRun,'n_combinaciones':len(rows),'combinaciones':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
