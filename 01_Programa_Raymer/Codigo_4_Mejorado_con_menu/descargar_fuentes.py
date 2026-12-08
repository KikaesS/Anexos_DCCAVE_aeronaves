"""Descarga únicamente las fuentes PDF públicas declaradas en datos/fuentes.json.

Verifica cabecera PDF, limita tamaño, escribe de forma atómica y conserva
URL final, tamaño y SHA-256. Las referencias comerciales se registran sin
inventar un PDF. No se ejecuta ningún contenido descargado.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parent


def descargar(root=ROOT,forzar=False):
    root=Path(root)
    catalog=json.loads((root/"datos/fuentes.json").read_text(encoding="utf-8"))
    out=root/"fuentes_pdf";out.mkdir(exist_ok=True)
    def one(source):
        s=dict(source)
        if not s.get("url_pdf"):
            s["estado"]="sin PDF público identificado" if s["acceso"]=="comercial" else "referencia web sin PDF utilizado"
            return s
        name=s["archivo"]
        if Path(name).name!=name or not name.endswith(".pdf") or not s["url_pdf"].startswith("https://"):
            raise ValueError("Nombre/URL de fuente inválido")
        path=out/name
        try:
            if path.exists() and not forzar:
                data=path.read_bytes()
                if b"%PDF-" not in data[:1024]: raise ValueError("El archivo local no es PDF")
                s["estado"]="PDF local verificado"
            else:
                req=Request(s["url_pdf"],headers={"User-Agent":"Mozilla/5.0 ConceptualSizingAcademic/1.0"})
                with urlopen(req,timeout=45) as resp:
                    data=resp.read(60*1024*1024+1)
                    s["url_final"]=resp.url
                if len(data)>60*1024*1024: raise ValueError("PDF supera el límite de 60 MB")
                if b"%PDF-" not in data[:1024]: raise ValueError("Respuesta no es PDF; no se guarda HTML como PDF")
                temp=path.with_suffix(".pdf.part")
                temp.write_bytes(data);temp.replace(path)
                s["estado"]="descargado"
            s.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),verificado_utc=datetime.now(timezone.utc).isoformat())
        except Exception as exc:
            s["estado"]="no descargado";s["error"]=str(exc)
        return s
    with ThreadPoolExecutor(max_workers=4) as ex: results=list(ex.map(one,catalog))
    (out/"manifest_fuentes.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
    lines=["Fuentes de la investigación y uso en el código","","Cada PDF conserva su licencia y derechos originales.",
           "Los libros comerciales sin PDF público no están incluidos; se conserva la referencia editorial.",
           "El PDF CFR es edición anual 2025, contrastada con eCFR actualizado a 2026-10-08 para los gradientes usados.",""]
    for s in results:
        lines += [s["id"]+" — "+s["titulo"],"  "+s["estado"],"  "+(s.get("url_pdf") or s["url"]),"  Uso: "+s["uso"]]
        if "sha256" in s: lines.append("  SHA-256: "+s["sha256"])
        if "error" in s: lines.append("  Error: "+s["error"])
    (out/"INDICE_FUENTES.txt").write_text("\n".join(lines)+"\n",encoding="utf-8-sig")
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forzar",action="store_true",help="Volver a descargar los PDF incluso si existen")
    args=parser.parse_args()
    for item in descargar(forzar=args.forzar): print(item["id"],item["estado"])
