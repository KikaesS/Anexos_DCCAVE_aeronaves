"""Contratos del menú: portabilidad, contextos, aislamiento y acceso local."""
from copy import deepcopy
import json
import http.client
from pathlib import Path
import tempfile
import threading
import unittest

from menu_app.proyectos import AlmacenProyectos
from menu_app.trabajos import GestorTrabajos
from menu_app.servidor import Servidor

ROOT = Path(__file__).resolve().parents[1]
TEMPS = ROOT/'tmp_pruebas'
TEMPS.mkdir(exist_ok=True)


class Proyectos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=TEMPS)
        self.store = AlmacenProyectos(ROOT, Path(self.tmp.name))
        self.p = self.store.nuevo()

    def tearDown(self):
        self.tmp.cleanup()

    def test_plantillas_y_casos_contextuales(self):
        for spec in self.store.plantillas():
            with self.subTest(spec=spec['id']):
                self.assertTrue(self.store.validar(self.store.nuevo(spec['id']))['valido'])

    def test_json_roundtrip_y_duplicacion_independiente(self):
        self.p['configuracion']['mision']['alcance_nominal_destino_nmi'] = 4000.25
        self.store.guardar(self.p)
        copy = self.store.importar(self.store.exportar_json(self.p['id']))
        self.assertNotEqual(self.p['id'], copy['id'])
        self.assertEqual(self.p['configuracion'], copy['configuracion'])
        self.assertEqual(len(self.store.listar()), 2)

    def test_lecturas_y_guardados_concurrentes_no_corrompen_json(self):
        self.store.guardar(self.p)
        failures=[]
        def reader():
            try:
                for _ in range(70):self.assertEqual(self.store.cargar(self.p['id'])['id'],self.p['id'])
            except Exception as exc:failures.append(str(exc))
        threads=[threading.Thread(target=reader) for _ in range(3)]
        for t in threads:t.start()
        for _ in range(40):self.store.guardar(self.p)
        for t in threads:t.join()
        self.assertEqual(failures,[])

    def test_snapshot_completo_no_activa_auxiliares_heredados(self):
        manager=GestorTrabajos(ROOT,self.store)
        folder=Path(self.tmp.name)/'snapshot';folder.mkdir()
        entries,_,_=manager._materializar(self.p,folder)
        self.assertEqual(json.loads((entries/'estimaciones.json').read_text())['parametros'],{})
        self.p['estimaciones']['parametros']['aerodinamica.cd0']={'modo':'manual','valor':0.018}
        other=Path(self.tmp.name)/'modificado';other.mkdir()
        entries,_,_=manager._materializar(self.p,other)
        self.assertEqual(set(json.loads((entries/'estimaciones.json').read_text())['parametros']),{'aerodinamica.cd0'})

    def test_temporales_no_se_enumeran_ni_exportan(self):
        manager=GestorTrabajos(ROOT,self.store)
        manager.storage=Path(self.tmp.name)/'jobs';folder=manager._folder('caso');folder.mkdir(parents=True)
        manager._save({'id':'caso','estado':'completado'})
        temp=folder/'temporales'/'caso_en_pruebas';temp.mkdir(parents=True)
        (temp/'carga.csv').write_text('archivo temporal',encoding='utf-8')
        (folder/'resultado.csv').write_text('resultado conservado',encoding='utf-8')
        record=manager.obtener('caso')
        self.assertIn('resultado.csv',[r['ruta'] for r in record['artefactos']])
        self.assertFalse(any('temporales' in r['ruta'] for r in record['artefactos']))
        with self.assertRaises(ValueError):manager.archivo('caso','temporales/caso_en_pruebas/carga.csv')

    def test_nan_y_directorio_externo_rechazados(self):
        for path in ('C:/Windows/win.ini', '../fuera.csv', 'datos/../../fuera.csv'):
            p = deepcopy(self.p)
            p['configuracion']['propulsion']['archivo_mapa_motor'] = path
            self.assertFalse(self.store.validar(p)['valido'])
        self.p['configuracion']['aerodinamica']['cd0'] = float('nan')
        self.assertFalse(self.store.validar(self.p)['valido'])

    def test_no_redireccion_ni_claves_internas(self):
        for key, value in (('carpeta_base_datos', '../fuera'), ('_modelo_componentes', {})):
            p = deepcopy(self.p);p['configuracion'][key] = value
            self.assertFalse(self.store.validar(p)['valido'])

    def test_archivo_motor_secundario_tambien_protegido(self):
        self.p['configuracion']['propulsion']['archivo_catalogo_tsfc'] = 'C:/otro.csv'
        self.assertFalse(self.store.validar(self.p)['valido'])

    def test_reservas_siempre_al_final(self):
        self.p['mision_tramos'][0]['grupo'] = 'reserva'
        self.assertFalse(self.store.validar(self.p)['valido'])

    def test_aar_no_se_ignora_en_preliminar(self):
        self.p['mision_tramos'].insert(1, {'nombre':'contacto', 'tipo':'reabastecimiento', 'grupo':'mision'})
        self.assertFalse(self.store.validar(self.p)['valido'])

    def test_opciones_fuera_de_contexto_no_se_ignoran(self):
        for key, value in (('modo','verificar_aeronave'), ('sensibilidad',True), ('analisis_adicionales',True)):
            p=deepcopy(self.p);p['ejecucion'][key]=value
            self.assertFalse(self.store.validar(p)['valido'])
        self.p['ejecucion'].update(etapa='integrado', md2='ambos')
        self.assertFalse(self.store.validar(self.p)['valido'])

    def test_selectores_incompatibles_se_muestran_antes_de_calcular(self):
        p=self.store.nuevo('pdf2_raymer_v4_first_order_refinado')
        p['estimaciones']['parametros']['aerodinamica.ar']={
            'modo':'historico','correlacion':'tabla_inexistente','edicion':'edicion_7'}
        answer=self.store.validar(p)
        self.assertFalse(answer['valido'])
        self.assertTrue(any('tabla_inexistente' in error for error in answer['errores']))
        p=self.store.nuevo('pdf2_raymer_v4_first_order_refinado')
        p['estimaciones']['activo']=False
        self.assertTrue(any('selectores activos' in error for error in self.store.validar(p)['errores']))

    def test_todos_los_casos_del_catalogo_conservan_compatibilidad(self):
        from menu_app.catalogo import SOLVERS
        ids={item['id'] for item in self.store.plantillas()}
        ids.update(item['id'] for item in SOLVERS if (ROOT/item['ruta_config']).is_file())
        for name in sorted(ids):
            with self.subTest(caso=name):
                answer=self.store.validar(self.store.nuevo(name))
                self.assertTrue(answer['valido'],answer['errores'])

    def test_asset_csv_json_y_materializacion_sin_mutacion(self):
        self.p['archivos'] = {'carga.csv': {'tipo':'csv','contenido':'cantidad;masa_unitaria_kg;x_fraccion_lf\n2;80;0.45\n'},
                             'modelo.json': {'tipo':'json','contenido':{'referencia': {'crew_kg':0}}}}
        self.p['configuracion']['masas']['archivo_payload']='asset:carga.csv'
        self.p['configuracion']['archivo_modelo_componentes']='asset:modelo.json'
        self.assertTrue(self.store.validar(self.p)['valido'])
        manager = GestorTrabajos(ROOT, self.store)
        folder = Path(self.tmp.name)/'run';folder.mkdir()
        entries, mission, excel=manager._materializar(self.p,folder)
        emitted=json.loads((entries/'configuracion.json').read_text(encoding='utf-8'))
        self.assertTrue(Path(emitted['masas']['archivo_payload']).is_file())
        self.assertTrue(Path(emitted['archivo_modelo_componentes']).is_file())
        self.assertTrue(mission.is_file())
        self.assertEqual(self.p['configuracion']['masas']['archivo_payload'],'asset:carga.csv')

    def test_extension_y_asset_inexistente_rechazados(self):
        self.p['archivos']={'ejecutable.py':{'tipo':'csv','contenido':'print(1)'}}
        self.assertFalse(self.store.validar(self.p)['valido'])
        self.p['archivos']={}
        self.p['configuracion']['masas']['archivo_payload']='asset:perdido.csv'
        self.assertFalse(self.store.validar(self.p)['valido'])


class HTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(dir=TEMPS)
        cls.server=Servidor(ROOT)
        cls.server.app.proyectos=AlmacenProyectos(ROOT,cls.tmp.name)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url='http://127.0.0.1:'+str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()

    def request(self,path,payload=None,headers=None):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        connection.request('GET' if payload is None else 'POST',path,body=json.dumps(payload).encode() if payload is not None else None,headers={'Content-Type':'application/json',**(headers or {})})
        response=connection.getresponse();content=response.read();status=response.status;connection.close()
        return status,content

    def post(self,path,payload,headers=None):
        status,content=self.request(path,payload,headers)
        self.assertEqual(status,200,content.decode())
        return json.loads(content)

    def test_sesion_y_post_sin_token(self):
        self.assertIn(b'window.MENU_TOKEN=',self.request('/')[1])
        self.assertEqual(self.request('/api/proyectos/nuevo',{})[0],403)

    def test_origen_externo_rechazado(self):
        self.assertEqual(self.request('/api/proyectos/nuevo',{}, {'X-Menu-Token': self.server.app.token,'Origin':'http://externo.example'})[0],403)

    def test_nuevo_guardar_cargar_y_descargar(self):
        h={'X-Menu-Token':self.server.app.token}
        p=self.post('/api/proyectos/nuevo',{},h)
        saved=self.post('/api/proyectos/guardar',p,h)
        self.assertEqual(json.loads(self.request('/api/proyectos/'+p['id']+'/descargar')[1])['configuracion'],saved['configuracion'])

    def test_keep_alive_usa_el_cuerpo_de_cada_peticion(self):
        # El navegador reutiliza la conexión al elegir, validar y guardar.
        # Ambas llamadas a cuerpo() dentro de un POST deben compartir su
        # lectura, pero nunca el documento de una petición anterior.
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        headers={'Content-Type':'application/json','X-Menu-Token':self.server.app.token}
        def send(path,payload=None):
            connection.request('GET' if payload is None else 'POST',path,
                body=None if payload is None else json.dumps(payload).encode(),headers=headers)
            reply=connection.getresponse();content=reply.read()
            self.assertEqual(reply.status,200,content.decode())
            return json.loads(content)
        try:
            p=send('/api/proyectos/nuevo',{'plantilla':'pdf2_raymer_v4_first_order_refinado','nombre':'Raymer keep alive'})
            socket=connection.sock
            self.assertTrue(send('/api/proyectos/validar',p)['valido'])
            self.assertIs(connection.sock,socket)
            invalid=deepcopy(p);invalid['ejecucion']['sensibilidad']=True
            self.assertFalse(send('/api/proyectos/validar',invalid)['valido'])
            self.assertEqual(send('/api/ping')['aplicacion'],'DMCVA_MENU')
            p['nombre']='Raymer corregido entre peticiones'
            self.assertEqual(send('/api/proyectos/guardar',p)['nombre'],p['nombre'])
            self.assertTrue(send('/api/proyectos/validar',p)['valido'])
        finally:connection.close()

    def test_perfil_historico_realmente_modifica_selectores(self):
        p=self.server.app.proyectos.nuevo()
        answer=self.post('/api/proyectos/perfil',{'proyecto':p,'perfil':'historico_6'},{'X-Menu-Token':self.server.app.token})
        self.assertEqual(answer['estimaciones']['parametros']['aerodinamica.ar']['modo'],'historico')
        self.assertEqual(answer['ejecucion']['perfil_estimacion'],'conservar')

    def test_traversal_y_tipos_no_expuestos(self):
        for path in ('/biblioteca/documentacion/../../main.py','/biblioteca/../main.py','/biblioteca/main.py'):
            self.assertIn(self.request(path)[0],(400,403,404))

    def test_descarga_json_conserva_bytes_y_objeto(self):
        status,body=self.request('/biblioteca/datos/menu/esquema_proyecto.json')
        self.assertEqual(status,200)
        self.assertIsInstance(json.loads(body),dict)
        self.assertEqual(body,(ROOT/'datos/menu/esquema_proyecto.json').read_bytes())

    def test_peticion_http_invalida_no_rompe_el_servidor(self):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        connection.connect()
        connection.sock.sendall(b'GET / HTTP/no-valido\r\n\r\n')
        reply=connection.sock.recv(4096)
        connection.close()
        self.assertIn(b'400',reply)
        self.assertEqual(self.request('/api/ping')[0],200)


if __name__=='__main__':unittest.main()
