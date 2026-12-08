/* Pruebas del contrato de datos y edición de la interfaz, sin navegador.
 * Ejecutar: node --test tests/test_menu_ui.cjs
 * La inspección visual de la interfaz se documenta por separado.
 */
'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.resolve(__dirname,'..');
const source=fs.readFileSync(path.join(root,'menu_app/web/app.js'),'utf8');
const academics=JSON.parse(fs.readFileSync(path.join(root,'datos/menu/academicos.json'),'utf8'));
const events={};const elements=new Map();let serial=0;let requests=[];let responseFor=async()=>({});
function element(selector) {
  if(elements.has(selector))return elements.get(selector);
  const value={value:'',innerHTML:'',textContent:'',dataset:{},className:'',hidden:false,open:false,isConnected:true,
    attributes:{},classList:{toggle(){}},setAttribute(key,value){this.attributes[key]=value;},removeAttribute(key){delete this.attributes[key];},append(){},focus(){},click(){},remove(){},
    showModal(){this.open=true;},close(){this.open=false;},querySelector:element,querySelectorAll(){return [];}};
  elements.set(selector,value);return value;
}
const context={console,TextEncoder,Blob,Uint8Array,URL,Intl,Number,Math,
  document:{querySelector:element,querySelectorAll(){return [];},addEventListener(name,fn){events[name]=fn;},body:{append(){}},createElement:element},
  location:{hash:'#caso',origin:'http://127.0.0.1:9876'},
  window:{MENU_TOKEN:'local-test-token',addEventListener(){}},
  setTimeout(){return 1;},clearTimeout(){},confirm(){return true;},prompt(){return 'Caso nuevo';},
  crypto:{randomUUID(){return `00000000-0000-4000-8000-${String(++serial).padStart(12,'0')}`;}},
  btoa(value){return Buffer.from(value,'binary').toString('base64');},
  fetch:async(route,options)=>{requests.push({route,options});const data=await responseFor(route,options);return {ok:true,text:async()=>JSON.stringify(data)};},
};
const exposed=source.replace(/pageChange\(\);boot\(\);\s*\}\)\(\);\s*$/,
  'globalThis.menuTest={state,normalized,set,checkJSON,field,parameterBasePath,parameterPriority,renderInitialPoint,methodOptions,render,renderSolver,renderMission,renderParameters,renderComparisons,comparisonTable,comparableJobs,comparisonJobLabel,renderResultSummary,physicalStatusHTML,checksTableHTML,uniquePlotArtifacts,metricDefinitions,editSegment,addFile,actions,chooseStage,applyDraft,parseCSV,validate,saveProject,run,projectLoaded,pageChange,newProject};})();');
assert.notEqual(exposed,source,'La instrumentación de pruebas debe encontrar el arranque explícito');
vm.createContext(context);vm.runInContext(exposed,context,{filename:'app.js'});
const menu=context.menuTest;
function project() {return menu.normalized({formato:'DMCVA_MENU',version:1,id:'proyecto_original',nombre:'Prueba de interfaz',
  configuracion:{masas:{},mision:{alcance_nmi:8000},aerodinamica:{ar:9.1},propulsion:{},solver:{estrategia:'candidato_objetivo'}},
  estimaciones:{edicion:'edicion_6',clase:'jet_transport',parametros:{'aerodinamica.ar':{modo:'modelo_actual'}}},
  mision_tramos:[{nombre:'Ascenso',tipo:'ascenso',grupo:'mision',valor:'',altitud_m:'0',altitud_fin_m:'11000',mach:'0.3',mach_fin:'0.85',configuracion:'clean',rating_motor:'max_continuo',motores_operativos:'3'}],
  ejecucion:{},archivos:{},comparacion:{},referencias_reales:[]});}
function reset() {menu.state.project=project();menu.state.page='caso';menu.state.bootstrap={plantillas:[],proyectos:[],parametros:[{ruta:'aerodinamica.ar',nombre:'Alargamiento',correlaciones:['ar','ar_nuevo']}],ediciones:[{id:'edicion_6',nombre:'Raymer 6',correlaciones:{ar:{}}},{id:'edicion_7',nombre:'Raymer 7',correlaciones:{ar_nuevo:{}}}],catalogo:{solvers:[],academicos:academics,acciones:[],cobertura:[]}};menu.state.jobs=[];menu.state.activeJob=null;menu.state.validation=null;menu.state.context=null;menu.state.advancedDrafts={};menu.state.fieldErrors={};menu.state.revision=0;menu.state.projectEpoch=0;menu.state.tab='formulario';requests=[];responseFor=async()=>({});context.location.hash='#caso';}
function plain(value){return JSON.parse(JSON.stringify(value));}

test('El proyecto conserva configuración completa, misión y archivos al normalizar',()=>{
  reset();const p=project();p.archivos['motor.csv']={tipo:'csv',contenido:'h;M;alpha;tsfc\n0;0;1;0.6'};
  const copy=menu.normalized(JSON.parse(JSON.stringify(p)));
  assert.deepEqual(plain(copy),plain(p));assert.equal(copy.ejecucion.etapa,'initial_sizing');
});
test('Se bloquean campos de prototipo, configuración no objeto y números no finitos',()=>{
  reset();assert.throws(()=>menu.normalized(JSON.parse('{"configuracion":{"__proto__":{"x":1}}}')),/no permitido/);
  assert.throws(()=>menu.normalized({configuracion:[]}),/proyecto completo/);
  assert.throws(()=>menu.checkJSON({valor:Infinity}),/finitos/);
  assert.throws(()=>menu.set({},['__proto__','alterado'],true),/no permitido/);
  assert.equal({}.alterado,undefined);
});
test('El editor avanzado mantiene la identidad del proyecto abierto',()=>{
  reset();const other=project();other.id='otra_identidad';other.nombre='Cambio de datos';
  menu.state.advancedDrafts.project=JSON.stringify(other);menu.applyDraft();
  assert.equal(menu.state.project.id,'proyecto_original');assert.equal(menu.state.project.nombre,'Cambio de datos');
});
test('Importar un JSON genera identidad nueva y no modifica el proyecto guardado',async()=>{
  reset();const original=project();const file={size:1000,text:async()=>JSON.stringify(original)};
  await element('#project-file').onchange({target:{files:[file]}});
  assert.notEqual(menu.state.project.id,original.id);assert.equal(menu.state.dirty,true);assert.equal(original.id,'proyecto_original');
});
test('Duplicar genera una identidad diferente y conserva todas las entradas',()=>{
  reset();const before=plain(menu.state.project);menu.actions['duplicate-project']();
  assert.notEqual(menu.state.project.id,before.id);assert.deepEqual(plain(menu.state.project.configuracion),before.configuracion);
});
test('Las correlaciones sólo proceden de la edición efectiva de la fila',()=>{
  reset();const meta=menu.state.bootstrap.parametros[0];
  assert.deepEqual(plain(menu.methodOptions(meta,'ar').methods),['ar']);
  menu.state.project.estimaciones.parametros['aerodinamica.ar'].edicion='edicion_7';
  assert.deepEqual(plain(menu.methodOptions(meta,'ar').methods),['ar_nuevo']);assert.equal(menu.methodOptions(meta,'ar').unavailable,'ar');
});
test('Cambiar a manual toma el valor numérico del caso cuando no existe propuesta',()=>{
  reset();const input=element('manual-selector');input.dataset={path:encodeURIComponent(JSON.stringify(['estimaciones','parametros','aerodinamica.ar','modo'])),kind:'string'};input.value='manual';
  events.change({target:input});assert.equal(menu.state.project.estimaciones.parametros['aerodinamica.ar'].valor,9.1);
});
test('La etapa desactiva únicamente opciones incompatibles y conserva el caso',()=>{
  reset();const e=menu.state.project.ejecucion;Object.assign(e,{etapa:'integrado',modo:'verificar_aeronave',sensibilidad:true,analisis_adicionales:true,md2:'ambos',omitir_contacto:1});
  menu.chooseStage('first_order');assert.equal(e.modo,'dimensionar');assert.equal(e.sensibilidad,false);assert.equal(e.analisis_adicionales,false);assert.equal(e.md2,'no');assert.equal(e.omitir_contacto,null);assert.equal(menu.state.project.configuracion.aerodinamica.ar,9.1);
});
test('Editar un tramo conserva configuración y rating como texto',async()=>{
  reset();menu.editSegment(0);const body=element('#dialog-body');
  assert.match(body.innerHTML,/type="text" data-segment="configuracion"/);assert.match(body.innerHTML,/type="text" data-segment="rating_motor"/);
  body.querySelectorAll=()=>[{dataset:{segment:'nombre'},type:'text',value:'Ascenso editado'},{dataset:{segment:'configuracion'},type:'text',value:'clean'},{dataset:{segment:'rating_motor'},type:'text',value:'max_continuo'},{dataset:{segment:'motores_operativos'},type:'number',value:'3'}];
  element('#segment-extra').value='{}';await element('#dialog-apply').onclick();
  const row=menu.state.project.mision_tramos[0];assert.equal(row.rating_motor,'max_continuo');assert.equal(row.configuracion,'clean');assert.equal(row.motores_operativos,3);body.querySelectorAll=()=>[];
});
test('La misión CSV conserva comillas, saltos de línea y separador',()=>{
  reset();const rows=menu.parseCSV('nombre;tipo;grupo;valor\n"Tramo; con ""nota""";crucero;mision;1\n');
  assert.equal(rows[1][0],'Tramo; con "nota"');assert.equal(rows[1][3],'1');
});
test('Incorporar Excel usa asset: y conserva el binario en el JSON',async()=>{
  reset();await menu.addFile({name:'comparacion.xlsx',size:4,arrayBuffer:async()=>new Uint8Array([1,2,3,4]).buffer},'excel');
  assert.equal(menu.state.project.comparacion.excel,'asset:comparacion.xlsx');assert.equal(menu.state.project.archivos['comparacion.xlsx'].base64,'AQIDBA==');
});
test('Archivos incompatibles o demasiado grandes no se incorporan',async()=>{
  reset();await assert.rejects(menu.addFile({name:'viejo.xls',size:4},'data'),/XLS/);await assert.rejects(menu.addFile({name:'enorme.xlsx',size:10*1024*1024},'excel'),/demasiado grande/);await assert.rejects(menu.addFile({name:'NUL.csv',size:4},'data'),/nombre/);assert.deepEqual(plain(menu.state.project.archivos),{});
});
test('Una referencia JSON se importa como datos documentados, no como asset ejecutable',async()=>{
  reset();const reference={nombre:'Referencia',fuente:'Documento, p.1',datos:{mtow_kg:100000},roles:{mtow_kg:'limite'}};
  await menu.addFile({name:'real.json',size:500,text:async()=>JSON.stringify(reference)},'reference');assert.deepEqual(plain(menu.state.project.referencias_reales[0]),reference);assert.deepEqual(plain(menu.state.project.archivos),{});
});
test('Todas las páginas se renderizan y el solver ofrece las 18 herramientas y enums reales',()=>{
  reset();for(const page of ['caso','parametros','mision','solver','resultados','comparaciones','datos']){menu.state.page=page;assert.doesNotThrow(()=>menu.render());assert.ok(element('#content').innerHTML.length>100);}
  const html=menu.renderSolver();for(const block of academics)assert.ok(html.includes(`data-id="${block.id}"`),block.id);for(const option of ['historico_6','historico_7','componentes','documento','polar','ambos'])assert.ok(html.includes(`value="${option}"`),option);assert.ok(!html.includes('value="si"'));assert.ok(!html.includes('value="raymer"'));
});
test('El editor de misión distingue las etapas preliminares y la trayectoria integrada',()=>{
  reset();menu.state.project.ejecucion.etapa='first_order';assert.match(menu.renderMission(),/no integra la trayectoria CSV/);
  menu.state.project.ejecucion.etapa='initial_sizing';assert.match(menu.renderMission(),/MD2 es un análisis opcional aparte/);
  menu.state.project.ejecucion.etapa='integrado';assert.match(menu.renderMission(),/La tabla define la trayectoria y los contactos/);
});
test('La estrategia actual identifica los selectores declarados y los auxiliares ignorados',()=>{
  reset();menu.state.project.estimaciones.estrategia_aerodinamica='actual';const html=menu.renderParameters();assert.match(html,/sin aplicarlos a la polar/);assert.match(html,/Origen declarado/);assert.match(html,/selecciones efectivas y las ignoradas/);
});
test('La comparación identifica entradas impuestas y limita la interpretación predictiva',()=>{
  reset();const html=menu.comparisonTable([{magnitud:'MTOW',unidad:'kg',valores:{caso:100000},referencia:100000,diferencia_pct:{caso:0},rol_referencia:'limite',interpretacion:'Desviación respecto a un límite publicado; no error de predicción',entradas_impuestas:['caso']}]);assert.match(html,/ENTRADA IMPUESTA/);assert.match(html,/no error de predicción/);assert.match(html,/no valida una estimación/);
});
test('Escribir y mover un tramo antes de change conserva el nombre nuevo',()=>{
  reset();menu.state.project.mision_tramos.push({nombre:'Crucero 1',tipo:'crucero',grupo:'mision',valor:1});
  menu.actions['duplicate-segment']({dataset:{index:'1'}});
  const input=element('nombre-tramo-3');input.tagName='INPUT';input.dataset={path:encodeURIComponent(JSON.stringify(['mision_tramos',2,'nombre'])),kind:'string'};input.value='Prueba de edición';
  events.input({target:input});menu.actions['move-segment']({dataset:{index:'2',direction:'-1'}});
  assert.equal(menu.state.project.mision_tramos[1].nombre,'Prueba de edición');assert.equal(menu.state.project.mision_tramos[2].nombre,'Crucero 1');
});
test('La edición del alcance nominal actualiza sus alias y destaca el campo efectivo',()=>{
  reset();Object.assign(menu.state.project.configuracion.mision,{alcance_nominal_destino_nmi:5980,alcance_total_destino_nmi:5980,alcance_nmi:5980});
  const input=element('alcance-principal');input.tagName='INPUT';input.dataset={path:encodeURIComponent(JSON.stringify(['configuracion','mision','alcance_nominal_destino_nmi'])),kind:'number'};input.value='6500';events.input({target:input});
  const mission=menu.state.project.configuracion.mision;assert.equal(mission.alcance_nominal_destino_nmi,6500);assert.equal(mission.alcance_nmi,6500);assert.equal(mission.alcance_total_destino_nmi,6500);
  const html=menu.renderMission();assert.match(html,/ALCANCE AL DESTINO SOLICITADO/);assert.match(html,/Alcance al destino solicitado/);assert.match(html,/Cambiar únicamente alcance_nmi no cambia el objetivo/);
});
test('La revisión de formato no promete validación numérica ni física',()=>{
  reset();menu.state.validation={valido:true,errores:[],avisos:[],contexto:{etapa:'initial_sizing'}};menu.render();const html=element('#content').innerHTML;assert.match(html,/Revisión de formato y contexto/);assert.match(html,/Formato y opciones compatibles/);assert.match(html,/validación numérica y las comprobaciones físicas se realizan al calcular/);assert.doesNotMatch(html,/Datos válidos/);
});
test('El resultado distingue ejecución completada de comprobaciones físicas incumplidas',()=>{
  reset();const job={estado:'completado',accion:'calcular',etapa:'integrado',modo:'verificar_aeronave',comprobaciones:{factible_comprobaciones_implementadas:false,filas:[{comprobacion:'Trim lineal',cumple:false,valor:9,limite:0,unidad:'casos'}]}};
  const html=menu.physicalStatusHTML(job);assert.match(html,/Comprobaciones implementadas: NO satisfechas/);assert.match(html,/Estudio integrado/);assert.match(html,/Verificación de avión fijado/);assert.match(html,/no demuestran la factibilidad/);assert.match(html,/1 no satisfechas/);
  job.comprobaciones.factible_comprobaciones_implementadas=null;job.comprobaciones.filas=[];assert.match(menu.physicalStatusHTML(job),/Factibilidad física: no determinada/);
});
test('Las comprobaciones se muestran con valores, límites y balance tabulados',()=>{
  reset();const html=menu.checksTableHTML({comprobaciones:{convergido:true,filas:[{nombre:'Balance',cumple:true,detalle:{residuo_kg:0.001,tolerancia_kg:0.1,balance_cumple:true}},{comprobacion:'Trim lineal',cumple:false,valor:9,limite:0,unidad:'casos no cumplidos'}]}});
  assert.match(html,/<th>Comprobación<\/th>/);assert.match(html,/NO cumple/);assert.match(html,/casos no cumplidos/);assert.match(html,/0,001/);assert.match(html,/0,1/);assert.match(html,/Solver convergido/);assert.doesNotMatch(html,/<pre/);
});
test('La tabla de magnitudes cubre el catálogo canónico del comparador y las unidades',()=>{
  reset();const py=fs.readFileSync(path.join(root,'menu_app/comparaciones.py'),'utf8').split('MAGNITUDES = {')[1].split('\n}')[0];
  const keys=[...py.matchAll(/^\s*"([^"]+)":\s*\(/gm)].map(match=>match[1]);assert.equal(keys.length,24);assert.deepEqual(Object.keys(menu.metricDefinitions),keys);
  const html=menu.renderResultSummary({estado:'completado',resumen:{mtow_kg:369232.3930607538,S_m2:539.025,empuje_motor_n:299800,cd0:0.0193},comprobaciones:{filas:[]}});
  for(const key of keys)assert.ok(html.includes(key),key);assert.match(html,/Superficie alar de referencia/);assert.match(html,/Empuje por motor sin instalar/);assert.match(html,/m²/);assert.match(html,/N\/m²/);assert.match(html,/No calculado/);assert.match(html,/precisión completa/);
});
test('La galería cuenta una figura por pareja PNG/SVG y conserva el PNG',()=>{
  reset();const originals=[{ruta:'resultados/polar.svg'},{ruta:'resultados/polar.png'},{ruta:'resultados/masa.png'},{ruta:'resultados/masa.svg'},{ruta:'otro/polar.svg'}];
  const figures=menu.uniquePlotArtifacts(originals);assert.equal(figures.length,3);assert.equal(figures[0].ruta,'resultados/polar.png');assert.equal(figures[1].ruta,'resultados/masa.png');assert.equal(figures[2].ruta,'otro/polar.svg');assert.equal(originals.length,5);
});
test('La comparación sólo ofrece cálculos de avión completados y los distingue por etapa e ID',()=>{
  reset();menu.state.jobs=[{id:'avion_primero_1234567890',nombre:'Mi proyecto',etapa:'first_order',accion:'calcular',estado:'completado'},{id:'avion_segundo_0987654321',nombre:'Mi proyecto',etapa:'initial_sizing',accion:'calcular',estado:'completado'},{id:'legacy',estado:'completado'},...['auditoria_historicos','galeria_raymer','benchmarks','casos_zara','academicos_solos','pruebas'].map(accion=>({id:'herramienta_'+accion,accion,estado:'completado'})),{id:'error',accion:'calcular',estado:'error'},{id:'curso',accion:'calcular',estado:'en_curso'}];
  assert.deepEqual(plain(menu.comparableJobs(menu.state.jobs).map(job=>job.id)),['avion_primero_1234567890','avion_segundo_0987654321','legacy']);
  const html=menu.renderComparisons();assert.match(html,/Mi proyecto · Primer orden · 1234567890/);assert.match(html,/Mi proyecto · Dimensionado inicial · 0987654321/);assert.match(html,/Los informes de MD2/);
  for(const job of menu.state.jobs.filter(job=>job.id.startsWith('herramienta_')))assert.ok(!html.includes(`value="${job.id}"`),job.id);
});

function typeField(path,kind,value) {const input=element('editing-'+JSON.stringify(path));input.tagName='INPUT';input.dataset={path:encodeURIComponent(JSON.stringify(path)),kind};input.value=value;events.input({target:input});return input;}
test('Un número vacío bloquea comprobar, guardar y calcular también después de navegar',async()=>{
  reset();typeField(['configuracion','aerodinamica','ar'],'number','');
  context.location.hash='#solver';menu.pageChange();assert.equal(menu.state.page,'solver');
  assert.match(element('#content').innerHTML,/aerodinamica.ar/);
  await assert.rejects(menu.validate(false),/Corrige las entradas pendientes/);
  await assert.rejects(menu.saveProject(false),/Corrige las entradas pendientes/);
  await assert.rejects(menu.run('calcular'),/Corrige las entradas pendientes/);
  assert.equal(requests.length,0,'No se envía el valor anterior al servidor');
  typeField(['configuracion','aerodinamica','ar'],'number','12');
  responseFor=async()=>({valido:true,errores:[]});await menu.validate(false);
  assert.equal(JSON.parse(requests[0].options.body).configuracion.aerodinamica.ar,12);
});
test('Un JSON incompleto del formulario permanece pendiente hasta corregirlo',async()=>{
  reset();typeField(['configuracion','solver'],'json','{mal');menu.state.page='parametros';menu.render();
  await assert.rejects(menu.validate(false),/solver/);assert.equal(requests.length,0);
  typeField(['configuracion','solver'],'json','{"estrategia":"malla_completa"}');
  responseFor=async()=>({valido:true,errores:[]});await menu.validate(false);
  assert.equal(JSON.parse(requests[0].options.body).configuracion.solver.estrategia,'malla_completa');
});
test('Salir del JSON aplica el borrador antes de editar otro apartado',()=>{
  reset();const draft=project();draft.configuracion.aerodinamica.ar=10;
  menu.state.advancedDrafts.project=JSON.stringify(draft);context.location.hash='#parametros';menu.pageChange();
  assert.equal(menu.state.project.configuracion.aerodinamica.ar,10);
  typeField(['configuracion','aerodinamica','ar'],'number','12');menu.applyDraft();
  assert.equal(menu.state.project.configuracion.aerodinamica.ar,12);
  assert.equal(menu.state.advancedDrafts.project,undefined);
});
test('Un borrador JSON inválido impide abandonar el editor sin perderlo',()=>{
  reset();menu.state.advancedDrafts.project='{mal';context.location.hash='#solver';
  menu.pageChange();assert.equal(menu.state.page,'caso');assert.equal(context.location.hash,'caso');
  assert.equal(menu.state.advancedDrafts.project,'{mal');assert.equal(menu.state.project.configuracion.aerodinamica.ar,9.1);
});
test('Guardar no sobrescribe una edición realizada durante la respuesta',async()=>{
  reset();let finish;const sent=plain(menu.state.project);
  responseFor=async route=>route==='/api/proyectos/guardar'?await new Promise(resolve=>finish=resolve):[];
  const saving=menu.saveProject(false);typeField(['configuracion','aerodinamica','ar'],'number','12');
  finish(sent);await saving;assert.equal(menu.state.project.configuracion.aerodinamica.ar,12);assert.equal(menu.state.dirty,true);
});
test('Una respuesta de guardar un proyecto anterior no reemplaza el nuevo',async()=>{
  reset();let finish;const sent=plain(menu.state.project);
  responseFor=async route=>route==='/api/proyectos/guardar'?await new Promise(resolve=>finish=resolve):[];
  const saving=menu.saveProject(false);const other=project();other.id='nuevo';other.nombre='Otro estudio';menu.projectLoaded(other);
  finish(sent);await saving;assert.equal(menu.state.project.id,'nuevo');assert.equal(menu.state.project.nombre,'Otro estudio');
});
test('Una edición durante validar impide iniciar una tarea con el snapshot anterior',async()=>{
  reset();let finish;responseFor=async route=>route==='/api/proyectos/validar'?await new Promise(resolve=>finish=resolve):{};
  const running=menu.run('calcular');typeField(['configuracion','aerodinamica','ar'],'number','12');
  finish({valido:true,errores:[]});await assert.rejects(running,/datos cambiaron/);
  assert.deepEqual(requests.map(item=>item.route),['/api/proyectos/validar']);
});
test('Abrir un proyecto limpia la selección de resultados y comparaciones anteriores',()=>{
  reset();menu.state.activeJob={id:'previo',proyecto_id:'otro'};menu.state.result={m0_kg:123};menu.state.comparison={filas:[{}]};menu.state.artifactContent={ruta:'previa'};menu.state.fieldErrors.x={};
  const other=project();other.id='nuevo';menu.projectLoaded(other);
  for(const key of ['activeJob','result','comparison','artifactContent'])assert.equal(menu.state[key],null,key);
  assert.deepEqual(plain(menu.state.fieldErrors),{});
});
test('Los errores de validación aparecen una sola vez en todas las páginas',()=>{
  reset();menu.state.validation={valido:false,errores:['Error concreto de prueba'],avisos:[]};
  for(const page of ['caso','parametros','mision','solver','resultados','comparaciones','datos']){menu.state.page=page;menu.render();const html=element('#content').innerHTML;assert.equal((html.match(/id="validation-summary"/g)||[]).length,1,page);assert.match(html,/Error concreto de prueba/);}
});
test('El fallo al calcular describe los errores concretos sin iniciar un trabajo',async()=>{
  reset();responseFor=async()=>({valido:false,errores:['Falta el valor manual: aerodinamica.ar'],avisos:[]});
  await assert.rejects(menu.run('calcular'),/Falta el valor manual: aerodinamica.ar/);
  assert.equal(requests.length,1);assert.match(element('#content').innerHTML,/Falta el valor manual/);
});
test('Crear un caso utiliza el diálogo propio, avisa de cambios y espera confirmar',async()=>{
  reset();menu.state.dirty=true;const original=menu.state.project.id;let promptCalls=0;context.prompt=()=>{promptCalls++;throw new Error('prompt no disponible');};
  await menu.newProject('pdf2_raymer_v4_initial');assert.equal(promptCalls,0);assert.equal(requests.length,0);assert.equal(menu.state.project.id,original);
  assert.match(element('#dialog-body').innerHTML,/cambios sin guardar/);element('#new-project-name').value='Prueba Raymer';
  responseFor=async route=>route==='/api/proyectos/nuevo'?{...plain(project()),id:'nuevo',nombre:'Prueba Raymer'}:[];
  await element('#dialog-apply').onclick();assert.equal(menu.state.project.id,'nuevo');assert.equal(menu.state.project.nombre,'Prueba Raymer');
  assert.deepEqual(JSON.parse(requests[0].options.body),{plantilla:'pdf2_raymer_v4_initial',nombre:'Prueba Raymer'});
});
test('Caso reserva estimaciones y modo a sus apartados propios sin borrar su JSON',()=>{
  reset();menu.state.project.configuracion.analisis={etapa:'first_order'};menu.state.project.configuracion.estimaciones={archivo:'datos/opciones_estimacion.json'};
  menu.render();const html=element('#content').innerHTML;
  for(const path of [['configuracion','analisis','etapa'],['configuracion','estimaciones','archivo']])assert.ok(!html.includes('data-path="'+encodeURIComponent(JSON.stringify(path))+'"'));
  assert.equal(menu.state.project.configuracion.analisis.etapa,'first_order');assert.match(html,/Solver y análisis/);
});
test('Un perfil pendiente no calcula hasta aplicar y revisar sus selectores',async()=>{
  reset();menu.state.project.ejecucion.perfil_estimacion='historico_6';
  await assert.rejects(menu.run('calcular'),/Aplica el perfil seleccionado/);assert.equal(requests.length,0);
  responseFor=async()=>{const next=plain(menu.state.project);next.ejecucion.perfil_estimacion='conservar';next.estimaciones.parametros['aerodinamica.ar']={modo:'historico',correlacion:'ar'};return next;};
  await menu.actions['apply-profile']();assert.equal(menu.state.project.ejecucion.perfil_estimacion,'conservar');assert.equal(menu.state.project.estimaciones.parametros['aerodinamica.ar'].modo,'historico');
});

test('Caso y Parámetros editan el mismo AR manual sin dos valores impuestos',()=>{
  reset();const p=menu.state.project;p.estimaciones.parametros['aerodinamica.ar']={modo:'manual',valor:10.2};
  const base=['configuracion','aerodinamica','ar'];const effective=['estimaciones','parametros','aerodinamica.ar','valor'];
  const html=menu.field(base,p.configuracion.aerodinamica.ar);
  assert.ok(html.includes(`data-path="${encodeURIComponent(JSON.stringify(effective))}"`));
  assert.match(html,/value="10.2"/);assert.match(html,/Manual compartido/);
  const input=element('AR-compartido');input.tagName='INPUT';input.dataset={path:encodeURIComponent(JSON.stringify(effective)),kind:'number'};input.value='12';events.input({target:input});
  assert.equal(p.estimaciones.parametros['aerodinamica.ar'].valor,12);assert.equal(p.configuracion.aerodinamica.ar,9.1);
  assert.match(menu.renderParameters(),/value="12"/);
});

test('Un origen histórico deja la base de Caso sólo como referencia',()=>{
  reset();menu.state.project.estimaciones.parametros['aerodinamica.ar']={modo:'historico',correlacion:'ar'};
  const html=menu.field(['configuracion','aerodinamica','ar'],9.1);
  assert.match(html,/disabled/);assert.match(html,/Histórico activo/);assert.match(html,/sólo la base del caso/);
});

test('Los selectores desactivados no sustituyen la entrada numérica del caso',()=>{
  reset();menu.state.project.estimaciones.activo=false;menu.state.project.estimaciones.parametros['aerodinamica.ar']={modo:'manual',valor:12};
  const html=menu.field(['configuracion','aerodinamica','ar'],9.1);
  assert.ok(html.includes(encodeURIComponent(JSON.stringify(['configuracion','aerodinamica','ar']))));assert.match(html,/value="9.1"/);
  assert.match(menu.renderParameters(),/selecciones están desactivadas/);
});

test('Los alias TSFC de las etapas enlazan el mismo selector y conservan su base correcta',()=>{
  reset();const p=menu.state.project;p.configuracion.initial_sizing={tsfc_crucero_h_inv:.5};p.configuracion.primer_orden={tsfc_crucero_h_inv:.6};
  p.estimaciones.parametros['propulsion.tsfc_crucero_h_inv']={modo:'manual',valor:.55};
  const effective=encodeURIComponent(JSON.stringify(['estimaciones','parametros','propulsion.tsfc_crucero_h_inv','valor']));
  for(const block of ['initial_sizing','primer_orden']){const html=menu.field(['configuracion',block,'tsfc_crucero_h_inv'],p.configuracion[block].tsfc_crucero_h_inv);assert.ok(html.includes(effective));assert.match(html,/value="0.55"/);}
  p.ejecucion.etapa='first_order';assert.deepEqual(plain(menu.parameterBasePath('propulsion.tsfc_crucero_h_inv')),['configuracion','primer_orden','tsfc_crucero_h_inv']);
  p.ejecucion.etapa='integrado';assert.equal(menu.parameterBasePath('propulsion.tsfc_crucero_h_inv'),null);
});

test('Cambiar TSFC a Manual toma el alias de la etapa y no inventa otro valor',()=>{
  reset();const p=menu.state.project;p.configuracion.initial_sizing={tsfc_crucero_h_inv:.57};
  const el=element('selector-tsfc');el.dataset={path:encodeURIComponent(JSON.stringify(['estimaciones','parametros','propulsion.tsfc_crucero_h_inv','modo'])),kind:'string'};el.value='manual';events.change({target:el});
  assert.equal(p.estimaciones.parametros['propulsion.tsfc_crucero_h_inv'].valor,.57);
});

test('Los campos derivados y la política de vacío explican por qué otra entrada no se aplica',()=>{
  reset();const p=menu.state.project;p.ejecucion.etapa='first_order';p.configuracion.primer_orden={metodo_vacio:'refinado'};
  p.estimaciones.parametros['aerodinamica.e']={modo:'manual',valor:.8};
  const html=menu.field(['configuracion','aerodinamica','e'],.7);
  assert.match(html,/disabled/);assert.match(html,/infiere e/);assert.match(menu.parameterPriority('masas.fraccion_vacio'),/metodo_vacio=refinado/);
  p.ejecucion.etapa='initial_sizing';p.estimaciones.estrategia_aerodinamica='raymer_cfe';
  assert.match(menu.parameterPriority('aerodinamica.cd0'),/Cfe·Swet\/S/);
  p.estimaciones.estrategia_aerodinamica='actual';p.estimaciones.parametros['aerodinamica.cd0']={modo:'manual',valor:.02};
  assert.match(menu.field(['configuracion','aerodinamica','cd0'],.016),/sin aplicarla/);
});

test('Una entrada manual ausente se muestra vacía en Caso y punto de diseño',()=>{
  reset();const p=menu.state.project;p.estimaciones.parametros['aerodinamica.ar']={modo:'manual'};
  assert.match(menu.field(['configuracion','aerodinamica','ar'],9.1),/data-kind="number" value=""/);
  p.configuracion.seleccion={ws_objetivo_n_m2:5883.99,tw_min:.3};p.estimaciones.parametros['seleccion.tw_min']={modo:'manual'};
  assert.match(menu.renderInitialPoint(),/aria-label="T\/W manual del caso \(1\)"[^>]*data-kind="number" value=""/);
});

test('La fuente explícita del catálogo de motor advierte que sustituye TSFC manual',()=>{
  reset();const p=menu.state.project;p.configuracion.propulsion.fuente_tsfc='catalogo_motor';p.estimaciones.parametros['propulsion.tsfc_crucero_h_inv']={modo:'manual',valor:.5};
  const html=menu.field(['configuracion','initial_sizing','tsfc_crucero_h_inv'],.5);
  assert.match(html,/disabled/);assert.match(html,/catálogo de motor prevalece/);
});
