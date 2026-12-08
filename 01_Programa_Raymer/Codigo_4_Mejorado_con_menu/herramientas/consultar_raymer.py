"""Consultar métodos documentados, incluso los que no sustituyen el cierre integrado."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from ecuaciones.raymer import cargar_catalogo,estimar

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--edicion',choices=['edicion_6','edicion_7'],default='edicion_6')
    p.add_argument('--listar',action='store_true')
    p.add_argument('--metodo')
    p.add_argument('--clase',default='jet_transport')
    p.add_argument('--entradas',default='{}',help='Objeto JSON con entradas SI; admite @archivo.json')
    args=p.parse_args();cat=cargar_catalogo(ROOT)
    if args.listar:
        data=[dict(id=k,metodo=v['tipo'],unidad=v.get('unidad'),formula=v['formula_id']) for k,v in cat['ediciones'][args.edicion]['correlaciones'].items()]
    else:
        if not args.metodo:p.error('Indicar --metodo o --listar')
        content=Path(args.entradas[1:]).read_text(encoding='utf-8-sig') if args.entradas.startswith('@') else args.entradas
        data=estimar(args.metodo,json.loads(content),args.edicion,args.clase,cat)
    print(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
