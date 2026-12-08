"""Servidor local, sin dependencias externas ni ejecución de instrucciones JSON."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit,unquote
import gzip,json,mimetypes,secrets,threading

MAX_BODY=25*1024*1024


def json_bytes(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,default=str).encode('utf-8')


def ruta_interna(root,relative):
    if '\x00' in relative:raise ValueError('Ruta no válida')
    root=Path(root).resolve();path=(root/unquote(relative)).resolve()
    if not path.is_relative_to(root):raise ValueError('La ruta debe estar dentro de la carpeta autorizada')
    return path


class Aplicacion:
    def __init__(self,root):
        from .proyectos import AlmacenProyectos
        from .trabajos import GestorTrabajos
        self.root=Path(root).resolve();self.token=secrets.token_urlsafe(32)
        self.proyectos=AlmacenProyectos(self.root)
        self.trabajos=GestorTrabajos(self.root,self.proyectos)

    def bootstrap(self):
        from .catalogo import catalogo,referencias_reales
        from ecuaciones.raymer import PARAMETROS,cargar_catalogo
        raw=cargar_catalogo(self.root)
        editions=[{'id':k,'nombre':v.get('fuente',{}).get('titulo',k)+' · '+k.replace('_',' '),
            'correlaciones':v['correlaciones']} for k,v in raw['ediciones'].items()]
        return {'version':'Codigo_4_Mejorado_con_menu_1.2','plantillas':self.proyectos.plantillas(),
            'catalogo':catalogo(self.root),'parametros':[{'ruta':k,'nombre':v[0],'correlaciones':v[1]} for k,v in PARAMETROS.items()],
            'ediciones':editions,'referencias':referencias_reales(self.root),
            'proyectos':self.proyectos.listar(),'trabajos':self.trabajos.listar()}


class Servidor(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,root,port=0):
        self.app=Aplicacion(root)
        super().__init__(('127.0.0.1',port),Manejador)


class Manejador(BaseHTTPRequestHandler):
    server_version='DMCVA-local/1.0'
    protocol_version='HTTP/1.1'

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self,format,*args):
        # No incluir query strings, tokens ni contenidos de proyectos en el log.
        command=getattr(self,'command',None) or 'PETICION_INVALIDA'
        path=getattr(self,'path','')
        try:path=urlsplit(path).path
        except ValueError:path='ruta_invalida'
        line=self.log_date_time_string()+' '+command+' '+path+'\n'
        with (self.server.app.root/'menu_app/servidor.log').open('a',encoding='utf-8') as f:f.write(line)

    def comprobar_origen(self,mutation=False):
        host=self.headers.get('Host','')
        allowed={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        if host not in allowed:raise PermissionError('Host local no válido')
        origin=self.headers.get('Origin')
        if origin and origin not in {'http://'+h for h in allowed}:raise PermissionError('Origen distinto del menú local')
        if self.headers.get('Sec-Fetch-Site')=='cross-site':raise PermissionError('Acceso externo bloqueado')
        if mutation and not secrets.compare_digest(self.headers.get('X-Menu-Token',''),self.server.app.token):
            raise PermissionError('Sesión del menú no válida; vuelva a abrir su página inicial')

    def enviar(self,data,status=200,ctype='application/json; charset=utf-8',name=None,untrusted=False):
        # Un JSON ya guardado se sirve byte a byte. Volver a serializar bytes
        # convertiría el documento en una cadena y corrompería la descarga.
        payload=bytes(data) if isinstance(data,(bytes,bytearray)) else json_bytes(data) if ctype.startswith('application/json') else data
        compressed = len(payload)>65536 and 'gzip' in self.headers.get('Accept-Encoding','') and (ctype.startswith('application/json') or ctype.startswith('text/'))
        if compressed:payload=gzip.compress(payload,compresslevel=3)
        self.send_response(status);self.send_header('Content-Type',ctype)
        if compressed:self.send_header('Content-Encoding','gzip');self.send_header('Vary','Accept-Encoding')
        self.send_header('Content-Length',str(len(payload)));self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','same-origin')
        self.send_header('X-Frame-Options','SAMEORIGIN')
        if untrusted:
            self.send_header('Content-Security-Policy', "sandbox allow-downloads; default-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; script-src 'none'")
        if name:self.send_header('Content-Disposition','attachment; filename="'+name.replace('"','')+'"')
        self.end_headers();self.wfile.write(payload)

    def fichero(self,path,download=False):
        path=Path(path)
        if not path.is_file():raise FileNotFoundError('No existe el archivo solicitado')
        typ=mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        if typ.startswith('text/') or path.suffix.lower() in ('.js','.svg','.json'):typ+='; charset=utf-8'
        self.enviar(path.read_bytes(),ctype=typ,name=path.name if download else None,untrusted=path.suffix.lower() in {'.html','.svg'} and path.parent != self.server.app.root/'menu_app/web')

    def cuerpo(self):
        if hasattr(self,'_cuerpo_json'):return self._cuerpo_json
        size=int(self.headers.get('Content-Length','0'))
        if not 0<size<=MAX_BODY:raise ValueError('El archivo JSON debe tener entre 1 byte y 25 MB')
        self.connection.settimeout(15)
        def reject(value):raise ValueError('Número no finito en JSON: '+value)
        self._cuerpo_json=json.loads(self.rfile.read(size).decode('utf-8-sig'),parse_constant=reject)
        return self._cuerpo_json

    def do_GET(self):
        try:
            self.comprobar_origen();self.get()
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as exc:self.error(exc)

    def get(self):
        app=self.server.app;path=urlsplit(self.path).path;parts=path.strip('/').split('/')
        if path=='/api/ping':return self.enviar({'aplicacion':'DMCVA_MENU','raiz':str(app.root),'version':1})
        if path in ('/','/index.html'):
            content=(app.root/'menu_app/web/index.html').read_text(encoding='utf-8')
            content=content.replace('</head>','<script>window.MENU_TOKEN='+json.dumps(app.token)+';</script></head>')
            return self.enviar(content.encode('utf-8'),ctype='text/html; charset=utf-8')
        if path in ('/app.js','/estilos.css'):
            return self.fichero(app.root/'menu_app/web'/path[1:])
        if path=='/api/bootstrap':return self.enviar(app.bootstrap())
        if path=='/api/proyectos':return self.enviar(app.proyectos.listar())
        if len(parts)>=3 and parts[:2]==['api','proyectos']:
            project=app.proyectos.cargar(parts[2])
            if len(parts)==3:return self.enviar(project)
            if len(parts)==4 and parts[3]=='descargar':return self.enviar(project,name='proyecto_'+parts[2]+'.json')
        if path=='/api/trabajos':return self.enviar(app.trabajos.listar())
        if len(parts)>=3 and parts[:2]==['api','trabajos']:
            if len(parts)==3:return self.enviar(app.trabajos.obtener(parts[2]))
            if len(parts)==4 and parts[3]=='resultado':return self.enviar(app.trabajos.obtener_resultado(parts[2]))
            if len(parts)==4 and parts[3]=='descargar':
                return self.fichero(app.trabajos.exportar_zip(parts[2]),download=True)
        if len(parts)>=3 and parts[0]=='archivos':
            return self.fichero(app.trabajos.archivo(parts[1],'/'.join(parts[2:])))
        if path.startswith('/biblioteca/'):
            rel=path[len('/biblioteca/'):]
            if not rel.startswith(('documentacion/','fuentes_pdf/','datos/raymer/','datos/menu/')):
                raise PermissionError('Sólo se sirve la biblioteca de esta distribución')
            target=ruta_interna(app.root,rel)
            if target.suffix.lower() not in ('.json','.csv','.md','.txt','.html','.svg','.png','.pdf','.xlsx'):
                raise PermissionError('Tipo de archivo no disponible en la biblioteca')
            return self.fichero(target)
        raise FileNotFoundError('Ruta no disponible')

    def do_POST(self):
        # HTTP/1.1 reutiliza este manejador para varias peticiones. Sólo las
        # llamadas de una misma petición pueden compartir el JSON ya leído.
        # Conservarlo entre POST valida el documento anterior y deja bytes sin
        # consumir, que el servidor interpretaría como otra cabecera HTTP.
        if hasattr(self,'_cuerpo_json'):del self._cuerpo_json
        try:
            # Consumir la petición acotada antes de responder evita un cierre TCP
            # abrupto en Windows al rechazar una sesión u origen no autorizados.
            self.cuerpo()
            self.comprobar_origen(mutation=True);self.post()
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as exc:self.error(exc)

    def post(self):
        app=self.server.app;path=urlsplit(self.path).path;data=self.cuerpo();parts=path.strip('/').split('/')
        if path=='/api/proyectos/nuevo':return self.enviar(app.proyectos.nuevo(data.get('plantilla','zara_inicial'),data.get('nombre','Mi aeronave')))
        if path=='/api/proyectos/perfil':
            from ecuaciones.entradas_mejorado import opciones_perfil,combinar
            project=deepcopy(data['proyecto'])
            validation=app.proyectos.validar(project)
            if not validation['valido']:raise ValueError('; '.join(validation['errores']))
            profile=data['perfil'];cfg=project['configuracion']
            options=opciones_perfil(app.root,cfg,profile)
            if options is not None:
                if profile=='manual':
                    options=deepcopy(project['estimaciones']);options['activo']=True
                    manual=opciones_perfil(app.root,cfg,profile)
                    for key,spec in manual['parametros'].items():
                        if spec.get('modo')=='manual':options.setdefault('parametros',{})[key]=spec
                    if options.get('parametros',{}).get('masas.vacio_sin_crew_kg',{}).get('modo')=='manual':
                        options['parametros']['masas.fraccion_vacio']={'modo':'modelo_actual'}
                project['estimaciones']=options
                if profile=='componentes':
                    cfg['aerodinamica']['metodo']='buildup';cfg['masas']['metodo_oew']='componentes'
                project.setdefault('ejecucion',{})['perfil_estimacion']='conservar'
            return self.enviar(project)
        if path=='/api/proyectos/guardar':return self.enviar(app.proyectos.guardar(data))
        if path=='/api/proyectos/validar':return self.enviar(app.proyectos.validar(data))
        if path=='/api/trabajos':return self.enviar(app.trabajos.iniciar(data['proyecto'],accion=data.get('accion','calcular')),status=202)
        if len(parts)==4 and parts[:2]==['api','trabajos'] and parts[3]=='cancelar':
            return self.enviar(app.trabajos.cancelar(parts[2]))
        if path=='/api/comparar':
            from .comparaciones import comparar
            return self.enviar(comparar(app.root,app.trabajos,data))
        if path=='/api/servidor/cerrar':
            for job in app.trabajos.listar():
                if job.get('estado')=='en_curso':app.trabajos.cancelar(job['id'])
            self.enviar({'estado':'cerrando'})
            threading.Thread(target=self.server.shutdown,daemon=True).start();return
        raise FileNotFoundError('Acción no disponible')

    def error(self,exc):
        status=404 if isinstance(exc,FileNotFoundError) else 403 if isinstance(exc,PermissionError) else 400
        try:self.enviar({'error':str(exc),'tipo':type(exc).__name__},status=status)
        except (BrokenPipeError,ConnectionResetError):pass
