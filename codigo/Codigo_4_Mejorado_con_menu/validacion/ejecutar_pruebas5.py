"""Pruebas de ecuaciones e integración; no equivale a validar el avión."""
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
def main():
    out=ROOT/'validacion/resultados_codigo5/pruebas';out.mkdir(parents=True,exist_ok=True)
    temporary=out/'temporales';temporary.mkdir(exist_ok=True);tempfile.tempdir=str(temporary)
    suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'))
    output=io.StringIO();result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    (out/'pruebas.txt').write_text(output.getvalue(),encoding='utf-8')
    data={'fecha_utc':datetime.now(timezone.utc).isoformat(),'pruebas':result.testsRun,
        'fallos':len(result.failures),'errores':len(result.errors),'omitidas':len(result.skipped),
        'correctas':result.wasSuccessful(),'alcance':'Ecuaciones, selectores, conservación e integración; no validación de avión completo.',
        'sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
            for directory in ['ecuaciones','motor_calculo','tests'] for p in (ROOT/directory).rglob('*.py')}}
    (out/'pruebas.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in data.items() if k!='sha256'},ensure_ascii=False))
    if not result.wasSuccessful():print(output.getvalue())
    return not result.wasSuccessful()
if __name__=='__main__':raise SystemExit(main())
