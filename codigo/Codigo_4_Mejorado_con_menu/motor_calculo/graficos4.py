"""Figuras Codigo4 con masas y transferencia explícitas; PNG y SVG."""
import math
from pathlib import Path
import textwrap


def generar(result, cfg, audit, models, sens, tables, out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.grid': True, 'grid.alpha': .18, 'figure.facecolor': 'white', 'savefig.dpi': 160})
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    def save(fig, name):
        fig.savefig(out/(name+'.png'), bbox_inches='tight')
        fig.savefig(out/(name+'.svg'), bbox_inches='tight')
        plt.close(fig)
        paths.append(out/(name+'.png'))
    def finite(v):
        return v if isinstance(v, (float, int)) and math.isfinite(v) else float('nan')
    d = result.get('diagnostico5',{}).get('matching') or result['diagrama']
    p = result['punto_diseno']
    x = d['ws_n_m2']
    fig, ax = plt.subplots(figsize=(11, 6.8), layout='constrained')
    labels = {'crucero_y_reservas': 'Vuelo nivelado y reservas', 'ascenso_aeo': 'Ascenso AEO',
              'ascenso_oei_2_segmento': 'OEI segundo segmento', 'oei_final_to': 'OEI final despegue',
              'techo_roc': 'Techo y ROC', 'go_around_oei': 'Aproximación OEI',
              'despegue_pista': 'Pista despegue AEO', 'campo_compensado': 'Campo compensado conceptual'}
    for key, vals in d['curvas_tw'].items():
        if len(vals) == len(x):
            ax.plot(x, [finite(v) for v in vals], label=labels.get(key, key.replace('_', ' ')), lw=1.4,
                    marker='o' if len(x)==1 else None)
    selection = cfg['seleccion']
    ymax = selection['tw_max']
    env = [max(selection['tw_min'], finite(v)*(1+selection['margen_tw'])) for v in d['envolvente_tw']]
    limits = [v for v in d.get('limites_ws_max', {}).values() if isinstance(v, (int, float)) and math.isfinite(v)]
    xmax = d.get('limite_ws_max_con_margen',min(limits)/(1+selection['margen_ws']) if limits else max(x))
    xmin = d.get('limite_ws_min_envergadura', min(x))
    ax.fill_between(x, env, ymax, where=[xmin <= v <= xmax and math.isfinite(e) and e <= ymax for v, e in zip(x, env)],
                    color='#5c9e81', alpha=.15, label='Región de actuaciones con márgenes')
    ax.axvline(xmax, color='#aa6554', ls='--', label='Límite superior W/S con margen')
    ax.axvline(xmin, color='#72618e', ls=':', label='Envergadura máxima')
    ax.scatter([p['ws_n_m2']], [p['tw']], marker='*', s=180, c='#18394e', zorder=6, label='Punto calculado')
    xpad=max(100.,abs(x[0])*.05) if len(x)==1 else 0.
    ax.set(xlabel='W₀/S [N/m²]', ylabel='T_SL/W₀ neto instalado', title='Restricciones del caso · modelo integrado',
           xlim=(min(x)-xpad, max(x)+xpad), ylim=(0, max(ymax, p['tw'])*1.07))
    if len(x)==1:
        ax.text(.02,.98,'Sólo un W/S evaluado; los marcadores no constituyen una curva completa.',
                transform=ax.transAxes,va='top',fontsize=9,color='#9f4849')
    ax.legend(loc='upper center', bbox_to_anchor=(.5, -.12), ncol=3, fontsize=8, frameon=False)
    save(fig, '01_restricciones')

    hist = result['historial']
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), layout='constrained')
    iterations = [r['iteracion'] for r in hist]
    axes[0].plot(iterations, [r['mtow_kg']/1000 for r in hist], color='#285c73', label='MTOW')
    if all('oew_kg' in r for r in hist):
        axes[0].plot(iterations, [r['oew_kg']/1000 for r in hist], color='#6f8b6a', label='OEW VVIP')
    axes[0].set(xlabel='Iteración', ylabel='Masa [t]', title='Cierre acoplado de masas')
    axes[0].legend(frameon=False)
    axes[1].semilogy(iterations, [max(abs(r['residuo_relativo']), 1e-15) for r in hist], color='#ab7145')
    axes[1].axhline(cfg['solver']['tolerancia_relativa'], ls='--', color='gray', label='Tolerancia')
    axes[1].set(xlabel='Iteración', ylabel='Residuo relativo absoluto', title='Convergencia numérica')
    axes[1].legend(frameon=False)
    save(fig, '02_convergencia')

    mission = result['mision']
    states = mission.get('estados_trayectoria', [])
    if states:
        times = [r['tiempo_s']/3600 for r in states]
        mass = [r['masa_kg']/1000 for r in states]
        fuel = [r.get('combustible_kg', r['masa_kg']-mission['masa_seca_kg'])/1000 for r in states]
    else:
        logs = mission['segmentos']
        elapsed = 0
        times, mass, fuel = [0], [logs[0]['masa_inicio_kg']/1000], [mission['combustible_vuelo_kg']/1000]
        for row in logs:
            elapsed += row.get('duracion_s', 0)
            times.append(elapsed/3600)
            mass.append(row['masa_fin_kg']/1000)
            fuel.append(row.get('combustible_fin_kg', row['masa_fin_kg']-mission['masa_seca_kg'])/1000)
    fig, axes = plt.subplots(2, 1, figsize=(11, 7.2), layout='constrained', sharex=True)
    axes[0].plot(times, mass, color='#285c73', lw=1.8)
    axes[0].set(ylabel='Masa total [t]', title='Masa y combustible a lo largo de misión y reservas')
    axes[1].plot(times, fuel, color='#ae7745', lw=1.8, label='Combustible a bordo')
    axes[1].axhline(mission.get('reserva_final_exigida_kg', 0)/1000, color='#81718e', ls='--', label='Reserva final + contingencia exigidas')
    for i, event in enumerate(mission.get('eventos_reabastecimiento', [])):
        start = event.get('tiempo_inicio_s', 0)/3600
        end = start+event.get('duracion_s', 0)/3600
        color = '#73a48b' if event.get('contacto_exitoso', True) else '#b35a4a'
        for ax in axes:
            ax.axvspan(start, end, color=color, alpha=.22, label='Contacto receptor' if i == 0 else None)
        axes[1].annotate(f"Recibido {event.get('neto_kg', 0)/1000:.1f} t", (start, event.get('combustible_despues_kg', 0)/1000),
                         xytext=(5, 7), textcoords='offset points', fontsize=8)
    axes[1].set(xlabel='Tiempo desde inicio de misión [h]', ylabel='Combustible a bordo [t]')
    axes[1].legend(frameon=False, fontsize=8)
    fig.suptitle(f"Inicial {mission.get('combustible_inicial_kg', mission['combustible_vuelo_kg'])/1000:.1f} t · recibido {mission.get('combustible_recibido_kg', 0)/1000:.1f} t · consumido {mission.get('combustible_consumido_kg', 0)/1000:.1f} t · final {mission.get('combustible_final_kg', 0)/1000:.1f} t", fontsize=10)
    save(fig, '03_mision_transferencia')

    components = result['pesos'].get('componentes', result.get('reparto_vacio', []))
    fig, ax = plt.subplots(figsize=(10, max(5, .30*len(components)+1.5)), layout='constrained')
    labels_c = [textwrap.fill(str(row.get('grupo', 'Componente')).replace('_', ' '), 32) for row in components]
    vals = [row['masa_kg']/1000 for row in components]
    bars = ax.barh(labels_c, vals, color=['#a9794c' if row.get('categoria') in {'delta_vvip', 'crew'} else '#375f78' for row in components])
    ax.bar_label(bars, fmt='%.2f', padding=3, fontsize=8)
    ax.invert_yaxis()
    ax.set(xlabel='Masa [t]', title=f"Componentes del OEW VVIP · {result['pesos']['oew_vvip_kg']/1000:.1f} t",
           xlim=(0, max(vals, default=1)*1.19))
    save(fig, '04_componentes')

    stability = result['estabilidad']
    cases = stability.get('casos_cg', [])
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5), layout='constrained')
    if cases:
        xs = [r['x_cg_mac']*100 for r in cases]
        axes[0].scatter(xs, [r.get('masa_kg', result['mtow_kg'])/1000 for r in cases], s=12, color='#315e78', alpha=.65)
        axes[0].axvline(stability['x_np_mac']*100, color='#a5724c', label='Punto neutro')
        axes[0].axvline((stability['x_np_mac']-cfg['estabilidad']['margen_estatico_min'])*100, color='#a5724c', ls='--', label='CG trasero por SM mínimo')
        axes[0].legend(frameon=False, fontsize=8)
        axes[0].set(xlabel='CG [% MAC]', ylabel='Masa del caso [t]', title=f'Envolvente calculada · {len(cases)} casos')
    trims = stability.get('trim', [])
    phases = sorted({r['fase'] for r in trims})
    if phases:
        maxima = [max(abs(r['elevador_deg']) for r in trims if r['fase'] == phase) for phase in phases]
        axes[1].bar(phases, maxima, color='#5c8478')
        limit = cfg.get('control', {}).get('elevador_max_deg')
        if limit is not None:
            axes[1].axhline(limit, ls='--', color='#ac6550', label='Límite de elevador')
        failures = [sum(not r['cumple'] for r in trims if r['fase'] == phase) for phase in phases]
        for i, (value, failed) in enumerate(zip(maxima, failures)):
            axes[1].annotate(f'{value:.1f}°\n{failed} fuera de límites', (i, value), xytext=(0, 5), textcoords='offset points', ha='center', fontsize=8)
        axes[1].set(ylabel='Máximo |δ elevador| [°]', title='Trim lineal de condiciones extremas', ylim=(0, max(maxima+[limit or 0])*1.3+1))
        axes[1].legend(frameon=False, fontsize=8)
    else:
        axes[1].text(.5, .5, 'Trim no calculado en esta configuración', ha='center', va='center', transform=axes[1].transAxes)
    save(fig, '05_cg_trim')

    if sens:
        params = list(dict.fromkeys(r.get('parametro', 'caso') for r in sens))
        fig, axes = plt.subplots(1, len(params), figsize=(max(7, 4*len(params)), 4.5), layout='constrained', squeeze=False)
        for ax, param in zip(axes[0], params):
            all_rows=[r for r in sens if r.get('parametro','caso')==param]
            scale=1000 if param=='interior_vvip_adicional_kg' else 1
            rows = [r for r in sens if r.get('parametro', 'caso') == param and isinstance(r.get('mtow_kg'), (int, float))]
            rows = sorted(rows, key=lambda r: r.get('valor', 0))
            for key, label, style in [('mtow_kg', 'MTOW', 'o-'), ('combustible_kg', 'Fuel inicial', 's--'), ('combustible_recibido_kg', 'Fuel recibido', '^:')]:
                ax.plot([r.get('valor', 0)/scale for r in rows], [r.get(key, 0)/1000 for r in rows], style, label=label)
            labels={'alcance_nmi':'Alcance de crucero [nmi]','interior_vvip_adicional_kg':'Interior adicional [t]','factor_tsfc':'Factor TSFC'}
            ax.set(xlabel=labels.get(param,param.replace('_',' ')), ylabel='Masa [t]')
            values=[r['valor']/scale for r in all_rows]
            if values:
                pad=max((max(values)-min(values))*.05,.01)
                ax.set_xlim(min(values)-pad,max(values)+pad)
            for r in all_rows:
                if r.get('factible') is not True:
                    v=r['valor']/scale
                    ax.axvline(v,color='#8c6c63',ls=':',lw=1)
                    ax.text(v,.12,'Sin solución en malla local',rotation=90,ha='right',va='bottom',fontsize=8,color='#795c54',transform=ax.get_xaxis_transform())
            ax.legend(frameon=False, fontsize=8)
            failed = sum(1 for r in sens if r.get('parametro','caso')==param and (r.get('factible') is not True or bool(r.get('error'))))
            if failed:
                ax.set_title(f'{failed} casos fallidos/no factibles', fontsize=9)
        fig.suptitle('Sensibilidad con redimensionamiento en malla local; casos sin solución identificados')
        save(fig, '06_sensibilidad_integrada')
    return paths
