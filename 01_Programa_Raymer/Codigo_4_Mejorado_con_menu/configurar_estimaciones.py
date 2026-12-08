"""Editor de selectores. No modifica requisitos físicos, tablas ni resultados."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from ecuaciones.raymer import PARAMETROS,cargar_catalogo,validar_opciones

# USO: lea COMO_USAR_CODIGO_4.txt antes de editar los datos.
# Las rutas de datos se resuelven desde la carpeta de este programa.
ROOT=Path(__file__).resolve().parent
# Actual conserva el método existente; Manual usa valor; Raymer evalúa la
# correlacion disponible en la edición seleccionada. Son opciones por fila.
MODES={'Actual':'modelo_actual','Manual':'manual','Raymer':'historico'}


def cargar_previsualizacion(config_path,options_path,choices,root=ROOT):
    """Leer el caso elegido, aplicando opciones pendientes sólo en memoria."""
    from motor_calculo.solver import cargar
    cfg=json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
    cfg['estimaciones']={'archivo':str(Path(options_path).resolve()),'opciones':deepcopy(choices)}
    return cargar(root,configuracion=cfg)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archivo',type=Path,default=ROOT/'datos/opciones_estimacion.json')
    parser.add_argument('--config',type=Path,default=ROOT/'datos/requisitos.json',help='Requisitos del caso que se previsualiza')
    parser.add_argument('--comprobar',action='store_true',help='Verificar el archivo sin abrir ventana')
    args=parser.parse_args()
    opts=json.loads(args.archivo.read_text(encoding='utf-8-sig'))
    catalog=cargar_catalogo(ROOT)
    validar_opciones(opts,catalog)
    if args.comprobar:
        print('Opciones compatibles; las entradas de cada fórmula se comprueban al previsualizar o calcular.')
        return 0
    win=tk.Tk();win.title('Código 4 · Elegir valores y estimaciones');win.geometry('1140x760')
    win.title('Código 4 · '+args.config.stem+' · Elegir valores y estimaciones')
    top=ttk.Frame(win,padding=16);top.pack(fill='x')
    ttk.Label(top,text='Elegir el origen de cada parámetro',font=('Segoe UI',16,'bold')).pack(anchor='w')
    ttk.Label(top,text='Actual conserva el método existente. Manual usa el campo numérico. Raymer consulta sólo la edición seleccionada.').pack(anchor='w')
    bar=ttk.Frame(top);bar.pack(fill='x',pady=10)
    edition=tk.StringVar(value=opts['edicion']);family=tk.StringVar(value=opts['clase'])
    ttk.Label(bar,text='Edición:').pack(side='left')
    ed=ttk.Combobox(bar,textvariable=edition,values=['edicion_6','edicion_7'],state='readonly',width=15);ed.pack(side='left',padx=8)
    ttk.Label(bar,text='Clase histórica:').pack(side='left')
    ttk.Entry(bar,textvariable=family,width=22).pack(side='left',padx=8)
    ttk.Label(bar,text='Reactor de transporte: jet_transport · no se completan tablas ausentes de la 7.ª.').pack(side='left')
    middle=ttk.Frame(win);middle.pack(fill='both',expand=True,padx=16)
    canvas=tk.Canvas(middle,highlightthickness=0);scroll=ttk.Scrollbar(middle,orient='vertical',command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
    frame=ttk.Frame(canvas);item=canvas.create_window((0,0),window=frame,anchor='nw')
    frame.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(item,width=e.width))
    canvas.bind_all('<MouseWheel>',lambda e:canvas.yview_scroll(int(-e.delta/120),'units'))
    for col,label in enumerate(['Parámetro','Origen','Valor manual','Método histórico','Entradas / clase']):
        ttk.Label(frame,text=label,font=('Segoe UI',10,'bold')).grid(row=0,column=col,sticky='w',padx=5,pady=5)
    frame.columnconfigure(0,weight=1);frame.columnconfigure(3,weight=1)
    fields={};specs=deepcopy(opts.get('parametros',{}))

    # Editar sirve para auxiliares de UNA fórmula. Hipótesis auxiliares,
    # más abajo, modifica las entradas comunes. No invente unidades ni clases.
    def edit_inputs(path):
        current=specs.setdefault(path,{})
        data={key:current[key] for key in ('entradas','clase','posicion_rango') if key in current}
        answer=simpledialog.askstring('Entradas de '+path,
            'JSON con entradas, clase o posicion_rango (0 a 1).\nEjemplo: {"clase":"jet_transport","entradas":{}}',
            initialvalue=json.dumps(data,ensure_ascii=False),parent=win)
        if answer is None:return
        try:
            parsed=json.loads(answer)
            if not isinstance(parsed,dict) or set(parsed)-{'entradas','clase','posicion_rango'}:raise ValueError('Claves admitidas: entradas, clase, posicion_rango')
            for key in ('entradas','clase','posicion_rango'):current.pop(key,None)
            current.update(parsed)
        except (ValueError,TypeError) as exc:messagebox.showerror('Revisar datos',str(exc),parent=win)

    for row,(path,(label,methods)) in enumerate(PARAMETROS.items(),1):
        spec=specs.get(path,{})
        mode=tk.StringVar(value=next((k for k,v in MODES.items() if v==spec.get('modo','modelo_actual')),'Actual'))
        value=tk.StringVar(value=str(spec.get('valor','')));method=tk.StringVar(value=spec.get('correlacion',methods[0] if methods else ''))
        ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w',padx=5,pady=4)
        ttk.Combobox(frame,textvariable=mode,values=list(MODES),state='readonly',width=9).grid(row=row,column=1,padx=5)
        ttk.Entry(frame,textvariable=value,width=12).grid(row=row,column=2,padx=5)
        combo=ttk.Combobox(frame,textvariable=method,state='readonly',width=27);combo.grid(row=row,column=3,sticky='ew',padx=5)
        ttk.Button(frame,text='Editar',command=lambda p=path:edit_inputs(p)).grid(row=row,column=4,padx=5)
        fields[path]=(mode,value,method,combo,methods)

    # Cambiar edición filtra los métodos disponibles: no completa tablas
    # ausentes de la edición 7 con tablas de la edición 6.
    def refresh(event=None):
        available=catalog['ediciones'][edition.get()]['correlaciones']
        for path,(mode,value,method,combo,methods) in fields.items():
            permitted=[m for m in methods if m in available]
            combo['values']=permitted
            if method.get() not in permitted:method.set(permitted[0] if permitted else '')
    ed.bind('<<ComboboxSelected>>',refresh);refresh()

    # La ventana activa el sistema de selectores al guardar/previsualizar.
    # Un valor manual visible sólo se aplica si su modo es Manual.
    def compose():
        result=deepcopy(opts);result.update(activo=True,edicion=edition.get(),clase=family.get().strip())
        result['parametros']=deepcopy(specs)
        for path,(mode,value,method,_,_) in fields.items():
            spec=result['parametros'].setdefault(path,{})
            spec['modo']=MODES[mode.get()]
            if value.get().strip():spec['valor']=float(value.get().replace(',','.'))
            else:spec.pop('valor',None)
            if method.get():spec['correlacion']=method.get()
            elif spec['modo']=='historico':raise ValueError('No hay método documentado en esta edición para '+path)
        validar_opciones(result,catalog)
        return result

    def auxiliary():
        answer=simpledialog.askstring('Hipótesis auxiliares de las fórmulas','Entradas comunes en JSON (SI). No proceden automáticamente de una tabla histórica.',
            initialvalue=json.dumps(opts.get('entradas',{}),ensure_ascii=False),parent=win)
        if answer is None:return
        try:
            parsed=json.loads(answer)
            if not isinstance(parsed,dict):raise ValueError('Se requiere un objeto JSON')
            opts['entradas']=parsed
        except ValueError as exc:messagebox.showerror('Revisar entradas',str(exc),parent=win)

    def preview(save=False):
        try:
            result=compose()
            # Guardar escribe sólo las opciones; después hay que ejecutar
            # Ejecutar_programa.bat para obtener un nuevo diseño cerrado.
            if save:
                temp=args.archivo.with_suffix('.json.tmp')
                temp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                temp.replace(args.archivo)
                messagebox.showinfo('Guardado','Opciones guardadas. Ejecuta el programa para cerrar la aeronave con estas elecciones.',parent=win)
                return
            # Misma carga de datos/selecciones que main; todo queda en memoria.
            from ecuaciones.geometria import dimensionar
            from ecuaciones.aerodinamica import parametros_estado
            from ecuaciones.pesos import masas
            c,t,models,audit,segments,zones,allocation=cargar_previsualizacion(args.config,args.archivo,result)
            mass=c['solver']['semilla_mtow_kg'];point={'ws_n_m2':c['seleccion']['ws_objetivo_n_m2'],'tw':c['seleccion']['tw_min']}
            geo=dimensionar(mass,point,c,zones,models['longitud'])
            polar=parametros_estado(c,11000,c['mision']['mach_crucero'],geo)
            weight=masas(mass,c,models['oew'],geo,c.get('_modelo_componentes'))
            selected={**c.get('estimaciones_resueltas',{}),**polar.get('estimaciones_aplicadas',{})}
            selected.update({'factor_forma.'+key:value for key,value in polar.get('estimaciones_factores_forma',{}).items()})
            if weight.get('estimacion_vacio'):selected['masas.vacio']=weight['estimacion_vacio']
            if geo['fuselaje'].get('estimacion_longitud'):selected['geometria.longitud_fuselaje_m']=geo['fuselaje']['estimacion_longitud']
            for row in weight.get('componentes',[]):
                for item in row.get('estimaciones_historicas',[]):selected['componentes.'+item['componente']]=item
            info={'nota':'Evaluación a la masa semilla; no es el diseño cerrado ni una prueba de factibilidad.',
                  'masa_semilla_kg':mass,'CD0':polar['cd0'],'k':polar['k'],'We_kg':weight['vacio_sin_crew_kg'],
                  'selecciones':selected}
            dialog=tk.Toplevel(win);dialog.title('Previsualización a la masa semilla');dialog.geometry('900x600')
            text=tk.Text(dialog,wrap='word');text.pack(fill='both',expand=True);text.insert('1.0',json.dumps(info,ensure_ascii=False,indent=2));text.configure(state='disabled')
        except (ValueError,KeyError,TypeError,OSError) as exc:messagebox.showerror('Revisar selección',str(exc),parent=win)

    bottom=ttk.Frame(win,padding=16);bottom.pack(fill='x')
    ttk.Label(bottom,text='Pesos por componentes y opciones avanzadas: editar el JSON. Las tablas históricas están en datos/raymer/.').pack(anchor='w')
    ttk.Button(bottom,text='Hipótesis auxiliares',command=auxiliary).pack(side='left',pady=8)
    ttk.Button(bottom,text='Previsualizar',command=preview).pack(side='left',padx=8)
    ttk.Button(bottom,text='Guardar opciones',command=lambda:preview(True)).pack(side='right',pady=8)
    win.mainloop()
    return 0


if __name__=='__main__':raise SystemExit(main())
