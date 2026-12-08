"""Selector de caso, modo y estrategia de Código 5; GUI por parámetros compatible.

No ejecuta ni amplía el solver. --listar permite revisar las rutas sin abrir GUI.
Guardar conserva opciones originales y estrategia; no materializa la expansión.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import webbrowser

ROOT=Path(__file__).resolve().parent
CASES=[
    ('5.1 · VVIP Raymer inicial, dos contactos','datos/casos/revision51/vvip_raymer_inicial.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/vvip_raymer'),
    ('5.1 · 737-800, sizing inicial','datos/casos/revision51/b737_800.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/b737_800'),
    ('5.1 · 747-8I, sizing inicial','datos/casos/revision51/b747_8i.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/b747_8i'),
    ('5.1 · 777-300ER, sizing inicial','datos/casos/revision51/b777_300er.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/b777_300er'),
    ('5.1 · 787-8, sizing inicial','datos/casos/revision51/b787_8.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/b787_8'),
    ('5.1 · 737-800, TSFC publicada','datos/casos/revision51/b737_800_motor_publicado.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/motor_publicado/b737_800'),
    ('5.1 · 777-300ER, TSFC publicada','datos/casos/revision51/b777_300er_motor_publicado.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/motor_publicado/b777_300er'),
    ('5.1 · 747-8I, vacío conocido (control de misión)','datos/casos/revision51/b747_8i_vacio_conocido.json','datos/casos/revision51/opciones_inicial6.json','resultados_revision51/vacio_conocido/b747_8i'),
    ('VVIP · dimensionamiento','datos/casos/codigo5/vvip.json','datos/opciones_estimacion.json','resultados_codigo5/vvip'),
    ('747 · verificación de aeronave fijada','datos/casos/codigo5/747_verificacion.json','datos/casos/codigo5/opciones_747_manual.json','resultados_codigo5/747_verificacion'),
    ('747 · dimensionamiento, We manual','datos/casos/codigo5/747_dimensionamiento.json','datos/casos/codigo5/opciones_747_manual.json','resultados_codigo5/747_dimensionamiento'),
    ('747 · dimensionamiento, Raymer 6','datos/casos/codigo5/747_raymer6.json','datos/casos/codigo5/opciones_747_raymer6.json','resultados_codigo5/747_raymer6'),
]
MODES={'Dimensionar el concepto':'dimensionar','Verificar aeronave fijada':'verificar_aeronave'}
STAGES={'Primer orden · balance rápido':'first_order','Inicial · misión y restricciones':'initial_sizing','Integrado · perfil del caso':'integrado'}
CLIMBS={'Tiempo calculado con empuje disponible':'energia_disponible','Duración impuesta por el perfil':'prescrito'}
STRATEGIES={
    'Por parámetro · conservar elecciones individuales':'por_parametro',
    'Modelo actual de resistencia y eficiencia':'actual',
    'Raymer · CD0 desde Cfe y Swet/S':'raymer_cfe',
    'Raymer · CD0 desde L/D máximo':'raymer_ld',
    'Raymer inicial · Cfe y L/D coherentes':'raymer_first_order',
}
NOTES={
    'por_parametro':'Cada fila decide su origen. Revisar las dependencias CD0/Cfe/Swet/KLD y evitar doble suma de métodos.',
    'actual':'Conserva la aerodinámica actual para e, CD0 y factores de forma. No restaura AR ni CLmax elegidos por separado. Actual no significa validado.',
    'raymer_cfe':'Aplica CD0=Cfe·Swet/S y desactiva la ruta L/D y FF. En edición 7, los valores necesarios sin tabla deben elegirse manualmente; no se importan desde 6.',
    'raymer_ld':'Aplica L/D máximo mediante la identidad de polar para CD0. L/D manual desactiva Swet/S y KLD; la estrategia no valida la polar ni el motor.',
    'raymer_first_order':'Estimación inicial: CD0=Cfe·Swet/S y L/Dmáx=KLD·√(AR/(Swet/S)); k y e se deducen de la misma polar. No aplica simultáneamente la fórmula independiente de Oswald. En edición7 faltan tablas aerodinámicas: aportar valores manuales.',
}


def read_json(path):
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict):raise ValueError('Se requiere un objeto JSON: '+str(path))
    return data


def path_from_root(value):
    p=Path(value)
    return p.resolve() if p.is_absolute() else (ROOT/p).resolve()


def options_path(cfg,fallback):
    return path_from_root(cfg.get('estimaciones',{}).get('archivo',fallback))


def permitted_modes(cfg):
    return list(MODES) if isinstance(cfg.get('aeronave_fijada'),dict) and cfg['aeronave_fijada'] else ['Dimensionar el concepto']


def effective_options(cfg,opts):
    result=deepcopy(opts)
    patch=cfg.get('estimaciones',{}).get('opciones',{})
    if isinstance(patch,dict):
        result.update({k:v for k,v in patch.items() if k!='parametros'})
        result.setdefault('parametros',{}).update(patch.get('parametros',{}))
    return result


def save_json(path,data):
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    temp.replace(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path);parser.add_argument('--listar',action='store_true')
    args=parser.parse_args()
    if args.listar:
        print(json.dumps([dict(caso=n,config=c,opciones=o,salida=s,disponible=(ROOT/c).is_file()) for n,c,o,s in CASES],ensure_ascii=False,indent=2))
        return 0
    import tkinter as tk
    from tkinter import ttk,messagebox,filedialog
    from ecuaciones.raymer import cargar_catalogo,validar_opciones,expandir_estrategia
    catalog=cargar_catalogo(ROOT)
    win=tk.Tk();win.title('Código 5.1 · Caso, etapa y estrategia');win.geometry('1040x890')
    frame=ttk.Frame(win,padding=22);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Preparar el estudio conceptual',font=('Segoe UI',18,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Verificar conserva una aeronave fijada. Dimensionar busca una solución del modelo bajo sus requisitos.',wraplength=960).pack(anchor='w',pady=(5,16))
    state={};case=tk.StringVar(value=CASES[0][0]);mode=tk.StringVar();strategy=tk.StringVar();stage=tk.StringVar();climb=tk.StringVar()
    config_label=tk.StringVar();options_label=tk.StringVar();explanation=tk.StringVar();case_note=tk.StringVar()
    selector=ttk.Combobox(frame,textvariable=case,values=[r[0] for r in CASES],state='readonly',width=72);selector.pack(anchor='w')
    ttk.Label(frame,textvariable=config_label,wraplength=960).pack(anchor='w',pady=(10,2))
    ttk.Label(frame,textvariable=options_label,wraplength=960).pack(anchor='w',pady=2)
    ttk.Label(frame,text='Modo del análisis',font=('Segoe UI',11,'bold')).pack(anchor='w',pady=(18,4))
    mode_box=ttk.Combobox(frame,textvariable=mode,state='readonly',width=48);mode_box.pack(anchor='w')
    ttk.Label(frame,text='Etapa y tratamiento del ascenso',font=('Segoe UI',11,'bold')).pack(anchor='w',pady=(10,4))
    ttk.Combobox(frame,textvariable=stage,values=list(STAGES),state='readonly',width=72).pack(anchor='w')
    ttk.Combobox(frame,textvariable=climb,values=list(CLIMBS),state='readonly',width=72).pack(anchor='w',pady=4)
    ttk.Label(frame,text='Primer orden no admite reabastecimiento ni verifica vuelo. La etapa inicial conserva los selectores de pesos y aerodinámica del caso.',wraplength=950).pack(anchor='w')
    ttk.Label(frame,textvariable=case_note,wraplength=950).pack(anchor='w',pady=6)
    ttk.Label(frame,text='Estrategia aerodinámica',font=('Segoe UI',11,'bold')).pack(anchor='w',pady=(14,4))
    strategy_box=ttk.Combobox(frame,textvariable=strategy,values=list(STRATEGIES),state='readonly',width=72);strategy_box.pack(anchor='w')
    ttk.Label(frame,textvariable=explanation,wraplength=950).pack(anchor='w',pady=8)
    ttk.Label(frame,text='Las ventanas por parámetro previsualizan a la masa semilla: no sustituyen la ejecución principal de verificación o dimensionamiento.',wraplength=950).pack(anchor='w',pady=(14,6))
    ttk.Label(frame,text='Guardar modifica el caso y su archivo de opciones. Los casos5.1 comparten opciones_inicial6.json; sus cambios comunes afectan a todos. El JSON de cada caso puede particularizar opciones.',wraplength=950).pack(anchor='w',pady=6)

    def explain(event=None):explanation.set(NOTES[STRATEGIES.get(strategy.get(),'por_parametro')])
    strategy_box.bind('<<ComboboxSelected>>',explain)

    def load(path=None,fallback=None,output=None):
        try:
            if path is None:
                selected=next(r for r in CASES if r[0]==case.get());path=ROOT/selected[1];fallback=selected[2];output=ROOT/selected[3]
            path=Path(path).resolve();cfg=read_json(path)
            opt_path=options_path(cfg,fallback or 'datos/opciones_estimacion.json');opts=read_json(opt_path)
            state.update(path=path,cfg=cfg,options_path=opt_path,opts=opts,output=output)
            config_label.set('Requisitos: '+str(path));options_label.set('Opciones: '+str(opt_path))
            allowed=permitted_modes(cfg);mode_box['values']=allowed
            requested=cfg.get('analisis',{}).get('modo','dimensionar')
            mode.set(next((k for k,v in MODES.items() if v==requested and k in allowed),allowed[0]))
            stage.set(next((k for k,v in STAGES.items() if v==cfg.get('analisis',{}).get('etapa','integrado')),list(STAGES)[-1]))
            climb.set(next((k for k,v in CLIMBS.items() if v==cfg.get('mision',{}).get('perfil_ascenso','prescrito')),list(CLIMBS)[-1]))
            selected_strategy=effective_options(cfg,opts).get('estrategia_aerodinamica','por_parametro')
            strategy.set(next((k for k,v in STRATEGIES.items() if v==selected_strategy),next(iter(STRATEGIES))))
            case_note.set('Aeronave fijada disponible. Revisar qué datos son entradas y cuáles predicciones.' if len(allowed)>1 else 'Este caso no define aeronave_fijada: sólo se permite dimensionar. No se verifica un VVIP hipotético como si fuese una aeronave conocida.')
            explain()
        except (OSError,ValueError,StopIteration) as exc:
            state.clear();config_label.set('Caso no disponible: '+str(path));options_label.set('')
            messagebox.showerror('No se pudo abrir el caso',str(exc),parent=win)
    selector.bind('<<ComboboxSelected>>',lambda e:load())

    def compose():
        if not state:raise ValueError('Abrir primero un caso disponible')
        cfg=deepcopy(state['cfg']);opts=read_json(state['options_path'])
        linked=state['options_path']
        cfg.setdefault('estimaciones',{})['archivo']=str(linked.relative_to(ROOT)) if linked.is_relative_to(ROOT) else str(linked)
        if mode.get() not in permitted_modes(cfg):raise ValueError('Verificación requiere aeronave_fijada explícita')
        cfg.setdefault('analisis',{})['modo']=MODES[mode.get()]
        cfg['analisis']['etapa']=STAGES[stage.get()]
        cfg['mision']['perfil_ascenso']=CLIMBS[climb.get()]
        opts['estrategia_aerodinamica']=STRATEGIES[strategy.get()]
        patch=cfg.get('estimaciones',{}).get('opciones',{})
        if isinstance(patch,dict) and 'estrategia_aerodinamica' in patch:patch['estrategia_aerodinamica']=opts['estrategia_aerodinamica']
        effective=effective_options(cfg,opts);validar_opciones(effective,catalog)
        return cfg,opts,effective

    def save(open_parameters=False):
        try:
            cfg,opts,effective=compose()
            save_json(state['options_path'],opts);save_json(state['path'],cfg)
            state.update(cfg=cfg,opts=opts)
            save_json(ROOT/'ultima_configuracion5.json',{'config':str(state['path']),'salida':str(state.get('output') or ROOT/'resultados_personalizados')})
            if open_parameters:
                flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
                subprocess.Popen([sys.executable,'-B',str(ROOT/'configurar_estimaciones.py'),'--config',str(state['path']),'--archivo',str(state['options_path'])],cwd=ROOT,creationflags=flags)
            else:messagebox.showinfo('Guardado','Caso y estrategia guardados. Ejecute después Ejecutar_codigo_5.bat y elija este mismo caso.',parent=win)
        except (OSError,ValueError,KeyError,TypeError) as exc:messagebox.showerror('Revisar selección',str(exc),parent=win)

    def inspect():
        try:
            cfg,opts,effective=compose();expanded=expandir_estrategia(effective)
            data={'caso':str(state['path']),'modo':cfg['analisis']['modo'],
                  'nota':'Comprobación de opciones; no se ejecutó el solver ni se verificó una aeronave.',
                  'estrategia':expanded.get('estrategia_resuelta',{})}
            popup=tk.Toplevel(win);popup.title('Selecciones efectivas de la estrategia');popup.geometry('920x590')
            text=tk.Text(popup,wrap='word');text.pack(fill='both',expand=True);text.insert('1.0',json.dumps(data,ensure_ascii=False,indent=2));text.configure(state='disabled')
        except (OSError,ValueError,KeyError,TypeError) as exc:messagebox.showerror('Revisar selección',str(exc),parent=win)

    def custom():
        path=filedialog.askopenfilename(parent=win,title='Requisitos del caso',filetypes=[('JSON','*.json')],initialdir=ROOT/'datos')
        if path:case.set('Archivo seleccionado');load(path)

    def open_report():
        output=state.get('output')
        if output is None:messagebox.showinfo('Salida','Caso personalizado: consulte la carpeta indicada con --salida.',parent=win);return
        status_path=output/'estado_ejecucion.json';report=output/'informe.html'
        try:
            status=read_json(status_path)
            if not str(status.get('estado','')).startswith('completado'):raise ValueError('El último intento no consta completado: '+str(status.get('estado')))
            if not report.is_file():raise ValueError('No hay informe.html en la salida del caso')
            if os.name=='nt':os.startfile(str(report))
            else:webbrowser.open(report.as_uri())
        except (OSError,ValueError) as exc:messagebox.showerror('Informe no disponible',str(exc),parent=win)

    buttons=ttk.Frame(frame);buttons.pack(side='bottom',fill='x',pady=(15,0))
    ttk.Button(buttons,text='Otro archivo…',command=custom).pack(side='left')
    ttk.Button(buttons,text='Ver estrategia efectiva',command=inspect).pack(side='left',padx=8)
    ttk.Button(buttons,text='Abrir último informe',command=open_report).pack(side='left')
    ttk.Button(buttons,text='Guardar y abrir parámetros',command=lambda:save(True)).pack(side='right',padx=8)
    ttk.Button(buttons,text='Guardar caso',command=save).pack(side='right')
    if args.config:case.set('Archivo seleccionado');load(args.config)
    else:load()
    win.mainloop();return 0


if __name__=='__main__':raise SystemExit(main())
