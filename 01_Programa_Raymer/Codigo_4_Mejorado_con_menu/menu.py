"""Abrir el menú local. No requiere instalar servicios ni paquetes web."""
from pathlib import Path
import argparse,json,threading,http.client,webbrowser
from menu_app.servidor import Servidor

ROOT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--puerto',type=int,default=0,help='Puerto local;0 elige uno libre')
    parser.add_argument('--sin-abrir',action='store_true',help='Iniciar sin abrir navegador (pruebas)')
    parser.add_argument('--abrir',action='store_true',help='Abrir navegador, comportamiento por defecto')
    args=parser.parse_args();record=ROOT/'menu_app/sesion_local.json'
    if not args.puerto and record.exists():
        try:
            port=int(json.loads(record.read_text(encoding='utf-8'))['puerto'])
            if not 1024<=port<=65535:raise ValueError('Puerto inválido')
            url=f'http://127.0.0.1:{port}'
            connection=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
            try:
                connection.request('GET','/api/ping')
                existing=json.loads(connection.getresponse().read())
            finally:connection.close()
            if existing.get('aplicacion')=='DMCVA_MENU' and Path(existing['raiz']).resolve()==ROOT:
                if not args.sin_abrir:webbrowser.open(url)
                print('Menú ya disponible: '+url,flush=True);return 0
        except Exception:pass
    server=Servidor(ROOT,args.puerto);port=server.server_port;url=f'http://127.0.0.1:{port}'
    record.write_text(json.dumps({'puerto':port,'url':url,'raiz':str(ROOT)},ensure_ascii=False,indent=2),encoding='utf-8')
    print('Menú disponible: '+url,flush=True)
    if not args.sin_abrir:threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try:server.serve_forever(poll_interval=.3)
    except KeyboardInterrupt:pass
    finally:
        for key in list(server.app.trabajos._processes):
            server.app.trabajos.cancelar(key)
        server.server_close()
    return 0


if __name__=='__main__':raise SystemExit(main())
