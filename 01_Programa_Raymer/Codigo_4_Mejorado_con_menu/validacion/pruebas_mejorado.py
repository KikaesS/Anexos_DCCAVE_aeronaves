"""Batería reproducible; guarda el resultado real sin escribir en referencias."""
from pathlib import Path
import ast,json,platform,sys,tempfile,unittest

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'resultados_validacion';out.mkdir(exist_ok=True)
    tmp=ROOT/'tmp_pruebas';tmp.mkdir(exist_ok=True);tempfile.tempdir=str(tmp)
    syntax=[]
    for name in ('ecuaciones','motor_calculo','herramientas','validacion','tests'):
        for path in (ROOT/name).rglob('*.py'):
            ast.parse(path.read_text(encoding='utf-8-sig'),filename=str(path));syntax.append(path.relative_to(ROOT).as_posix())
    suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'))
    with (out/'pruebas.log').open('w',encoding='utf-8') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    from validacion.auditar_historicos_mejorado import auditar
    history=auditar(ROOT,out/'historicos')
    report={'python':platform.python_version(),'ejecutable':sys.executable,'pruebas_ejecutadas':result.testsRun,
        'errores':len(result.errors),'fallos':len(result.failures),'omitidas':len(result.skipped),
        'pruebas_cumplen':result.wasSuccessful(),'sintaxis_archivos':len(syntax),
        'historicos_cumple':history['cumple'],'nota':'Verificación de implementación y referencias analíticas; no validación de prestaciones certificadas.'}
    (out/'VALIDACION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if not result.wasSuccessful():print((out/'pruebas.log').read_text(encoding='utf-8')[-18000:])
    return 0 if result.wasSuccessful() and history['cumple'] else 1


if __name__=='__main__':raise SystemExit(main())
