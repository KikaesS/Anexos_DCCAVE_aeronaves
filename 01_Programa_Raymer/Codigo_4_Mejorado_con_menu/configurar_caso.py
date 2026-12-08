"""Ventana para cargar archivos y escoger métodos; las ecuaciones no se editan."""
from pathlib import Path
import json,subprocess,sys
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from ecuaciones.entradas_mejorado import cargar_entradas,guardar_entradas
from motor_calculo.solver import cargar

ROOT=Path(__file__).resolve().parent


def main():
    window=tk.Tk();window.title('Código4 mejorado · cargar requisitos y métodos');window.geometry('950x650')
    frame=ttk.Frame(window,padding=18);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Requisitos de misión y parámetros de cálculo',font=('Segoe UI',16,'bold')).pack(anchor='w',pady=(0,12))
    entries={}
    default=ROOT/'datos/casos_zara/initial_calibrado.json'
    def field(label,key,default='',directory=False):
        row=ttk.Frame(frame);row.pack(fill='x',pady=5)
        ttk.Label(row,text=label,width=29).pack(side='left')
        value=tk.StringVar(value=str(default));entries[key]=value
        ttk.Entry(row,textvariable=value).pack(side='left',fill='x',expand=True)
        def choose():
            result=filedialog.askdirectory() if directory else filedialog.askopenfilename(filetypes=[('Archivos de entrada','*.json *.csv *.xlsx'),('Todos','*.*')])
            if result:value.set(result)
        ttk.Button(row,text='Examinar',command=choose).pack(side='left',padx=6)
    field('Caso base JSON','base',default)
    field('Requisitos parciales JSON','requisitos')
    field('Selectores de parámetros JSON','parametros')
    field('Misión detallada CSV','mision')
    field('Excel para comparación','excel',ROOT/'datos/referencia/A-C_Preliminary_Sizing.xlsx')
    field('Carpeta nueva de resultados','salida',ROOT/'resultados_usuario',directory=True)
    row=ttk.Frame(frame);row.pack(fill='x',pady=12)
    profile=tk.StringVar(value='conservar');stage=tk.StringVar(value='del archivo')
    ttk.Label(row,text='Origen de las estimaciones:').pack(side='left')
    ttk.Combobox(row,textvariable=profile,state='readonly',values=['conservar','manual','historico_6','historico_7','componentes'],width=18).pack(side='left',padx=8)
    ttk.Label(row,text='Etapa:').pack(side='left')
    ttk.Combobox(row,textvariable=stage,state='readonly',values=['del archivo','first_order','initial_sizing','integrado'],width=18).pack(side='left',padx=8)
    row_md2=ttk.Frame(frame);row_md2.pack(fill='x',pady=6)
    md2=tk.StringVar(value='no')
    ttk.Label(row_md2,text='MD2 sobre avión de initial sizing:').pack(side='left')
    ttk.Combobox(row_md2,textvariable=md2,state='readonly',values=['no','documento','polar','ambos'],width=18).pack(side='left',padx=8)
    ttk.Label(frame,text='Manual: dato indicado. Histórico: tabla/correlación y edición. Componentes: necesita layout y datos propios.\nMás detalle no garantiza más precisión. El CSV de tramos se simula en la etapa integrada.',wraplength=880).pack(anchor='w',pady=8)
    status=tk.StringVar(value='Seleccione los archivos. Los originales se leen; no se modifican al calcular.')
    ttk.Label(frame,textvariable=status,wraplength=870).pack(anchor='w',pady=10)
    process={'value':None,'stream':None}
    def load():
        get=lambda key:entries[key].get().strip() or None
        cfg=cargar_entradas(ROOT,base=get('base'),requisitos=get('requisitos'),parametros=get('parametros'),
            perfil=profile.get(),mision_csv=get('mision'))
        selected=None if stage.get()=='del archivo' else stage.get()
        if selected:cfg.setdefault('analisis',{})['etapa']=selected
        cargar(ROOT,get('base'),configuracion=cfg,etapa=selected)
        return cfg
    def validate():
        try:load();status.set('Entradas cargadas y selectores válidos. Las comprobaciones de vuelo se hacen al calcular.')
        except Exception as exc:messagebox.showerror('Revisar entradas',str(exc))
    def save():
        try:
            cfg=load();p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Caso reproducible','*.json')])
            if p:guardar_entradas(cfg,p);status.set('Configuración guardada: '+p)
        except Exception as exc:messagebox.showerror('No se pudo guardar',str(exc))
    def poll():
        proc=process['value']
        if proc is None:return
        code=proc.poll()
        if code is None:window.after(700,poll);return
        process['stream'].close();process['value']=None
        status.set('Cálculo terminado (salida '+str(code)+'). Revise estado_ejecucion.json, informe_mejorado.html y ejecucion.log en la carpeta elegida.')
    def run():
        if process['value'] is not None:return
        try:
            load();folder=Path(entries['salida'].get()).expanduser().resolve();folder.mkdir(parents=True,exist_ok=True)
            args=[sys.executable,str(ROOT/'main.py'),'--salida',str(folder),'--sin-sensibilidad','--perfil-estimacion',profile.get()]
            for key,flag in [('base','--config'),('requisitos','--requisitos'),('parametros','--parametros'),('mision','--mision-csv'),('excel','--comparar-excel')]:
                value=entries[key].get().strip()
                if value:args.extend([flag,value])
            if stage.get()!='del archivo':args.extend(['--etapa',stage.get()])
            if md2.get()!='no':args.extend(['--md2',md2.get()])
            process['stream']=(folder/'ejecucion.log').open('w',encoding='utf-8')
            process['value']=subprocess.Popen(args,cwd=ROOT,stdout=process['stream'],stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            status.set('Calculando. El registro se guarda en ejecucion.log. Puede seguir consultando los archivos.');window.after(700,poll)
        except Exception as exc:messagebox.showerror('No se pudo iniciar',str(exc))
    buttons=ttk.Frame(frame);buttons.pack(fill='x',pady=10)
    for label,command in [('Validar entradas',validate),('Guardar configuración',save),('Calcular',run)]:
        ttk.Button(buttons,text=label,command=command).pack(side='left',padx=7)
    window.mainloop()


if __name__=='__main__':main()
