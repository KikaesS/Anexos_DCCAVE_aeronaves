"""Integridad de resultados y figuras entregados; no valida la física del avión."""
from pathlib import Path
from datetime import datetime,timezone
import base64,hashlib,io,json,re
from xml.etree import ElementTree
from PIL import Image,ImageOps,ImageDraw
ROOT=Path(__file__).resolve().parents[1]

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))

def main():
 report=read(ROOT/'RESUMEN_REVISION_5_1.json');checks=[]
 assert len(report['corridas'])==11
 for row in report['corridas']:
  directory=ROOT/'resultados_revision51/final'/row['grupo']/row['avion']
  if row['codigo_salida']!=0:
   checks.append({'caso':str(directory.relative_to(ROOT)),'error_registrado':row['error']});continue
  data=read(directory/'resultados.json')
  failed=[r['comprobacion'] for r in data['comprobaciones'] if not r['cumple']]
  assert data['factible_comprobaciones_implementadas']==(not failed)
  assert failed==row['fallos']
  assert abs(row['residuo_balance_kg'])<.1
  if row['residuo_alcance_m'] is not None:assert abs(row['residuo_alcance_m'])<.5
  checks.append({'caso':str(directory.relative_to(ROOT)),'conservacion_correcta':True,
                 'limites_incumplidos_preservados':failed})
 figures=[];out=ROOT/'validacion/resultados_revision51/qa_entrega';out.mkdir(exist_ok=True)
 for rel in ('historico/b747_8i','vacio_conocido/b747_8i','vvip/vvip_raymer'):
  directory=ROOT/'resultados_revision51/final'/rel
  if read(directory/'resumen_corrida.json')['codigo_salida']!=0:continue
  paths=sorted((directory/'graficos').glob('*.png'));assert len(paths)==20,(rel,len(paths))
  for path in paths:
   with Image.open(path) as im:im.verify()
   ElementTree.parse(path.with_suffix('.svg'))
  page=(directory/'informe.html').read_text(encoding='utf-8')
  embeds=re.findall(r'<img[^>]+src="([^"]+)"',page)
  assert len(embeds)==20 and all(p.startswith('data:image/png;base64,') for p in embeds)
  for encoded in embeds:
   with Image.open(io.BytesIO(base64.b64decode(encoded.split(',',1)[1]))) as im:im.verify()
  sheet=Image.new('RGB',(1440,1200),'white');draw=ImageDraw.Draw(sheet)
  for i,path in enumerate(paths):
   with Image.open(path) as im:thumb=ImageOps.contain(im.convert('RGB'),(354,216))
   x=(i%4)*360;y=(i//4)*240;sheet.paste(thumb,(x,y));draw.text((x+4,y+218),path.stem,fill='black')
  sheet.save(out/(rel.replace('/','_')+'.png'))
  figures.append({'caso':rel,'figuras_png_svg':len(paths),'imagenes_html':len(embeds),'correctas':True})
 for filename in ('RESUMEN_REVISION_5_1.html','RESUMEN_VALIDACION_CODIGO_5.html'):
  page=(ROOT/filename).read_text(encoding='utf-8')
  for link in re.findall(r'(?:href|src)="([^"]+)"',page):
   if link.startswith(('http:','https:','data:','#')):continue
   assert (ROOT/link).is_file(),(filename,link)
 summary={'fecha_utc':datetime.now(timezone.utc).isoformat(),'corridas':checks,'qa_graficos':figures,
          'software_pruebas':report['software']['pruebas'],'validacion_fisica':False,
          'enlaces_locales_correctos':True,
          'sha256_resumen_json':hashlib.sha256((ROOT/'RESUMEN_REVISION_5_1.json').read_bytes()).hexdigest()}
 (out/'verificacion_entrega.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
 print(json.dumps({'corridas':len(checks),'figuras_png_svg':sum(r['figuras_png_svg'] for r in figures),'enlaces_correctos':True}))
if __name__=='__main__':main()
