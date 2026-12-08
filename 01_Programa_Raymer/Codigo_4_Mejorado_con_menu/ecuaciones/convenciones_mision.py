"""Separar alcance nominal, reserva por tiempo, alternativo y combustible."""
import math


def alcance_preliminar(mision):
    """La equivalencia tiempo-distancia sólo se usa en etapas preliminares."""
    fraction=float(mision.get('reserva_tiempo_fraccion',0.))
    if not math.isfinite(fraction) or not 0<=fraction<=.3:raise ValueError('Reserva por tiempo debe estar entre0y0.3')
    nominal=mision.get('alcance_nominal_destino_nmi')
    if nominal is None:
        if fraction:raise ValueError('Para reserva_tiempo_fraccion debe definir alcance_nominal_destino_nmi; no se infiere si el alcance ya contiene reservas')
        key=next((k for k in ('alcance_total_destino_nmi','alcance_transporte_objetivo_nmi','alcance_nmi') if mision.get(k) is not None),None)
        if key is None:raise ValueError('Falta el alcance requerido')
        principal=float(mision[key]);nominal=principal
    else:
        nominal=float(nominal);principal=nominal*(1+fraction);key='alcance_nominal_destino_nmi'
    alternate=float(mision.get('alternativo_nmi',0.))
    if min(nominal,principal)<=0 or alternate<0 or not all(math.isfinite(x) for x in (nominal,principal,alternate)):
        raise ValueError('Alcances deben ser finitos y positivos; alternativo no negativo')
    return {'nominal_nmi':nominal,'principal_equivalente_nmi':principal,'alternativo_nmi':alternate,
            'reserva_tiempo_fraccion':fraction,'campo_origen':key,
            'nota':'R_equivalente=R_nominal*(1+fracción_tiempo); el alternativo se suma una vez. En misión integrada se calcula la duración real del segmento reserva_tiempo.'}
