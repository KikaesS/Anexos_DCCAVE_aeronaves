"""Convenciones únicas de We, tripulación, equipos y margen (todas en kg)."""
import math


def aplicar_margen_oew(we_base_kg, crew_kg, extras_kg, margen_fraccion=0.):
    vals=(we_base_kg,crew_kg,extras_kg,margen_fraccion)
    if any(not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 for x in vals):
        raise ValueError('Masas y margen deben ser finitos y no negativos')
    if margen_fraccion>=1:raise ValueError('El margen sobre OEW final debe ser menor que uno')
    subtotal=we_base_kg+crew_kg+extras_kg
    oew=subtotal/(1-margen_fraccion)
    return dict(we_base_kg=we_base_kg,crew_kg=crew_kg,extras_kg=extras_kg,
                margen_integracion_kg=oew-subtotal,margen_fraccion_oew_final=margen_fraccion,
                oew_kg=oew,formula='OEW=(We_base+crew+extras)/(1-r)',
                convencion='We excluye tripulación, payload, combustible y margen; OEW los incorpora salvo payload y combustible')
