"""OEW estadístico legado o escalado calibrable por componentes, más VVIP."""
from .componentes import estimar_componentes, obtener_modelo
from .convenciones_masas import aplicar_margen_oew


def masas(m0, cfg, modelo_oew, geometry=None, modelo_componentes=None):
    """Claves de Codigo_3 preservadas; método elegido en masas.metodo_oew.

    'estadistico' conserva el cálculo legado. 'componentes' exige geometry y
    devuelve componentes base, crew y deltas VVIP separados en 'componentes'.
    Las filas suman oew_vvip_kg; no volver a sumar crew al usarlas para CG.
    """
    p=cfg["masas"]
    method=p.get("metodo_oew", "estadistico")
    component_rows=[]
    estimate=None
    if method == "estadistico":
        oew_standard=modelo_oew.evaluar(m0)*p["factor_tecnologia_oew"]
        crew_ref=p["crew_incluido_oew_referencia_kg"]
        empty_no_crew=oew_standard-crew_ref
    elif method == "componentes":
        if geometry is None:
            raise ValueError("El cálculo por componentes requiere geometría actual")
        model=obtener_modelo(cfg, modelo_componentes)
        component_rows=estimar_componentes(m0,cfg,geometry,model)
        empty_no_crew=sum(r["masa_kg"] for r in component_rows)
        crew_ref=model["referencia"]["crew_kg"]
        oew_standard=empty_no_crew+crew_ref
    elif method in ('raymer_historico','fraccion_vacio_manual','vacio_manual'):
        from .raymer import contexto,resolver_parametro
        if method=='vacio_manual':
            estimate=resolver_parametro(cfg,'masas.vacio_sin_crew_kg',contexto(cfg,m0,geometry))
            if estimate is None:raise ValueError('Vacío manual requiere selector manual masas.vacio_sin_crew_kg')
            empty_no_crew=estimate['valor']
        else:
            estimate=resolver_parametro(cfg,'masas.fraccion_vacio',contexto(cfg,m0,geometry))
            if estimate is None:raise ValueError('El método de vacío requiere un selector manual/histórico para masas.fraccion_vacio')
            if not 0<estimate['valor']<1:
                raise ValueError('La fracción vacía seleccionada debe estar entre 0 y 1')
            empty_no_crew=m0*estimate['valor']*p['factor_tecnologia_oew']
        # Raymer We excluye crew: añadirla una sola vez, sin restar crew_ref.
        crew_ref=0.
        oew_standard=empty_no_crew+p['tripulantes']*p['masa_por_tripulante_kg']
    else:
        raise ValueError(f"Método OEW desconocido: {method}")
    crew=p["tripulantes"]*p["masa_por_tripulante_kg"]
    if empty_no_crew <= 0:
        raise ValueError("OEW convencional menor que crew de referencia")
    extra=p["interior_vvip_adicional_kg"]+p["sistemas_adicionales_kg"]+p["redundancia_adicional_kg"]
    breakdown=aplicar_margen_oew(empty_no_crew,crew,extra,p.get('margen_integracion_fraccion_oew_final',0.))
    oew_vvip=breakdown['oew_kg']
    result={"oew_convencional_kg":oew_standard,"vacio_sin_crew_kg":empty_no_crew,
            "crew_referencia_deducido_kg":crew_ref,"crew_real_kg":crew,
            "interior_adicional_kg":p["interior_vvip_adicional_kg"],"sistemas_adicionales_kg":p["sistemas_adicionales_kg"],
            "redundancia_adicional_kg":p["redundancia_adicional_kg"],"oew_vvip_kg":oew_vvip,
            "payload_kg":p["payload_kg"],"metodo_oew":method,'desglose_masas':breakdown,
            'margen_integracion_kg':breakdown['margen_integracion_kg']}
    if estimate is not None:
        result['estimacion_vacio']=estimate
        result['convencion_pesos']='We sin crew; OEW convencional=We+crew indicada; OEW VVIP añade incrementos netos'
    if component_rows:
        lf=geometry["fuselaje"]["longitud_m"]
        st=cfg["estabilidad"]
        for key,station in [("crew_real_kg","x_crew_fraccion_lf"),
                            ("interior_adicional_kg","x_vvip_fraccion_lf"),
                            ("sistemas_adicionales_kg","x_sistemas_fraccion_lf"),
                            ("redundancia_adicional_kg","x_redundancia_fraccion_lf")]:
            component_rows.append({"grupo":key,"masa_kg":result[key],"x_m":st[station]*lf,
                                   "z_m":0.0,"categoria":"crew" if key=="crew_real_kg" else "delta_vvip",
                                   "metodo":"entrada explícita; estación configurable"})
        inventory=cfg.get('_inventario_vvip',[])
        if inventory:
            keys={'interior_vvip_adicional_kg':'interior_adicional_kg',
                  'sistemas_adicionales_kg':'sistemas_adicionales_kg',
                  'redundancia_adicional_kg':'redundancia_adicional_kg'}
            receiver=cfg.get('reabastecimiento',{}).get('masa_sistema_kg',0.) if p.get('sistema_reabastecimiento_incluido',False) else 0.
            component_rows=[r for r in component_rows if r['categoria']!='delta_vvip']
            for inputkey,resultkey in keys.items():
                entries=[r for r in inventory if r['partida']==inputkey]
                total=sum(float(r['masa_kg']) for r in entries)
                target=result[resultkey]-(receiver if inputkey=='sistemas_adicionales_kg' else 0.)
                if total<=0 and target>0: raise ValueError('Inventario VVIP no cubre partida '+inputkey)
                for r in entries:
                    component_rows.append({'grupo':r['grupo'],'masa_kg':float(r['masa_kg'])*target/total if total else 0.,
                        'x_m':float(r['x_fraccion_lf'])*lf,'z_m':0.,'categoria':'delta_vvip','metodo':'inventario neto VVIP; '+r['procedencia']})
            if receiver:
                component_rows.append({'grupo':'Sistema receptor de reabastecimiento','masa_kg':receiver,
                    'x_m':cfg['reabastecimiento'].get('x_sistema_fraccion_lf',.12)*lf,'z_m':0.,'categoria':'delta_vvip',
                    'metodo':'masa y estación hipotéticas del receptor, no incluye cisterna'})
        if breakdown['margen_integracion_kg']:
            component_rows.append({'grupo':'Margen de integración explícito','masa_kg':breakdown['margen_integracion_kg'],
                'x_m':st['x_vacio_fraccion_lf']*lf,'z_m':0.,'categoria':'margen','metodo':'r de OEW final; estación de vacío explícita'})
        result["componentes"]=component_rows
        result["nota_componentes"]=("Modelo híbrido: ecuaciones Raymer 6 en partidas seleccionadas y escalado del ancla en las restantes. Sin renormalización; auxiliares y CG requieren validación." if any(r.get('estimaciones_historicas') for r in component_rows) else "Ancla de OEW; fracciones y exponentes supuestos. No es FLOPS ni validación independiente.")
    return result


def repartir_vacio(pesos, tabla):
    """Asignación contable, NO buildup FLOPS ni estimación independiente.

    Las fracciones editables suman 1 y distribuyen el vacío sin crew;
    no realimentan el cierre MTOW. Los deltas VVIP son partidas separadas.
    """
    if pesos.get("componentes"):
        return [{k:v for k,v in r.items() if k != "ratios"} for r in pesos["componentes"]]
    total=sum(float(r["fraccion"]) for r in tabla)
    if abs(total-1)>1e-8 or any(float(r["fraccion"])<0 for r in tabla):
        raise ValueError("Las fracciones de reparto del vacío deben ser >=0 y sumar 1")
    rows=[{"grupo":r["grupo"],"masa_kg":float(r["fraccion"])*pesos["vacio_sin_crew_kg"],"metodo":"asignación ilustrativa"} for r in tabla]
    for key in ["crew_real_kg","interior_adicional_kg","sistemas_adicionales_kg","redundancia_adicional_kg","margen_integracion_kg"]:
        rows.append({"grupo":key,"masa_kg":pesos[key],"metodo":"entrada explícita"})
    return rows
