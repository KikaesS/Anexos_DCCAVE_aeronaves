#!/usr/bin/env python
"""Estudio de estabilidad estática, dinámica y control de un avión convencional."""
from __future__ import annotations

import argparse
import copy
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from xml.etree.ElementTree import ParseError

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT/".dependencias"
if LOCAL.is_dir():
    sys.path.insert(0,str(LOCAL))
try:
    import numpy as np
except ModuleNotFoundError as e:
    raise SystemExit("Se necesita NumPy. En Windows ejecute INSTALAR_NUMPY.bat.") from e
from importar_alas import import_alas
from report import json_file, publish
from study import case_list, evaluate, robustify, scissors, size


def read_project(path):
    def check_constant(x):
        raise ValueError(f"JSON: constante no válida: {x}.")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:
                raise ValueError(f"JSON: clave duplicada: {k}.")
            d[k]=v
        return d
    with Path(path).open(encoding="utf-8-sig") as io:
        d=json.load(io, parse_constant=check_constant, object_pairs_hook=unique)
    if not isinstance(d,dict):
        raise ValueError("La entrada debe ser un objeto JSON.")
    return d


def output_dir(label, cmd):
    repo = ROOT/"resultados"
    if repo.resolve() != repo or ROOT not in repo.resolve().parents:
        raise ValueError("La carpeta resultados debe estar dentro de este programa.")
    if label is None:
        label=f"{cmd}_{datetime.now():%Y%m%d_%H%M%S_%f}"
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}",label) or label.endswith("."):
        raise ValueError("--salida: nombre simple de carpeta, sin rutas.")
    if re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",label.split(".")[0]):
        raise ValueError("--salida: nombre reservado por Windows.")
    path=repo/label
    path.mkdir(parents=True,exist_ok=False)
    return path


def sweep(p, args):
    if p.get("model")!="geometry":
        raise ValueError("El barrido necesita el modelo de geometría; no se extrapolan derivadas tabuladas.")
    candidates=[x for x in case_list(p) if x["id"]==args.caso]
    if not candidates:
        c=", ".join(x["id"] for x in case_list(p))
        raise ValueError(f"Caso no encontrado. Disponibles: {c}.")
    ref=candidates[0]
    def grid(triplet, field):
        if not triplet:
            return [None]
        a,b,n=triplet
        if not (.999<=n<=100 and n==int(n) and (a<=b if n>1 else a==b)):
            raise ValueError(f"{field}: use el formato mínimo máximo N, con N entero entre 1 y 100.")
        return np.linspace(a,b,num=int(n)).tolist()
    cgs=grid(args.cg,"cg")
    speeds=grid(args.velocidad,"velocidad")
    if cgs==[None] and speeds==[None]:
        raise ValueError("Indique un intervalo con --cg o --velocidad.")
    if len(cgs)*len(speeds)>100:
        raise ValueError("El barrido admite hasta 100 combinaciones.")
    q=copy.deepcopy(p)
    q["name"]=f"Barrido: {p.get('name','Estudio')} · {args.caso}"
    q["cases"]=[]
    for cg in cgs:
        for speed in speeds:
            case={**ref}
            tags=[]
            if cg is not None:
                case["cg_override_mac"]=cg
                tags.append(f"CG={cg:.5g} MAC")
            if speed is not None:
                case.pop("Mach",None)
                case["V_m_s"]=speed
                tags.append(f"V={speed:.6g} m/s")
            case["id"]=ref["id"]+" / "+", ".join(tags)
            case["source"]="Barrido local con parámetros de configuración congelados; límites e inercias del caso base."
            q["cases"].append(case)
    q["uncertainty"]=[]
    q["responses"]=[]
    q["scissors"]={"enabled":False}
    return q


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(title="operaciones",dest="cmd",required=True)
    alas=subs.add_parser("importar-alas",help="extraer insumos de una corrida de ALAS")
    alas.add_argument("entrada",type=Path,help="carpeta de resultados o design_database.json")
    alas.add_argument("--cpacs",type=Path,help="CPACS exportado, si está en otra ubicación")
    alas.add_argument("--salida",help="nombre de nueva carpeta dentro de resultados")
    for cmd,msg in [
        ("analizar","verificar avión definido por geometría o derivadas"),
        ("dimensionar","buscar superficies, brazos, mandos y ganancia para cumplir objetivos"),
        ("barrido","mapear una configuración geométrica en CG o velocidad")]:
        s=subs.add_parser(cmd,help=msg)
        s.add_argument("entrada",type=Path,help="archivo JSON")
        s.add_argument("--salida",help="nombre de nueva carpeta dentro de resultados")
        s.add_argument("--sin-tijera",action="store_true",help="omitir el cálculo de curvas de áreas")
        s.add_argument("--estricto",action="store_true",help="retornar código 2 si se incumple algún criterio")
        if cmd=="barrido":
            s.add_argument("--caso",required=True,help="id exacto del caso de referencia")
            s.add_argument("--cg",nargs=3,type=float,metavar=("MIN_MAC","MAX_MAC","N"))
            s.add_argument("--velocidad",nargs=3,type=float,metavar=("MIN_M_S","MAX_M_S","N"))
    return p


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        if args.cmd=="importar-alas":
            path=args.entrada
            if path.is_dir():
                path=path/"design_database.json"
            inputs=import_alas(path,read_project(path),args.cpacs)
            out=output_dir(args.salida,args.cmd)
            json_file(out/"insumos_alas.json",inputs)
            print(f"Datos recuperados de ALAS: {out/'insumos_alas.json'}")
            print("Pendiente del equilibrio y los derivados requeridos por cada caso.")
            return 0
        project=read_project(args.entrada)
        opt=None
        if args.cmd=="dimensionar":
            opt,project=size(project)
        elif args.cmd=="barrido":
            project=sweep(project,args)
        else:
            project=robustify(project)
        result=evaluate(project)
        if opt:
            result["dimensionado"]=opt
        tj=[] if args.sin_tijera else scissors(project)
        out=output_dir(args.salida,args.cmd)
        publish(out,project,result,tj)
        n=len(result["casos"])
        passed=sum(r["cumple_criterios"] for r in result["casos"])
        print(f"{passed}/{n} casos satisfacen los criterios configurados.")
        if opt:
            print(f"Dimensionado: {opt['estado']} ({opt['evaluaciones']} evaluaciones).")
        print(f"Informe: {out/'informe.html'}")
        return 0 if not args.estricto or result["cumple_criterios"] else 2
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, ParseError, np.linalg.LinAlgError) as e:
        print(f"Error: {e}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
