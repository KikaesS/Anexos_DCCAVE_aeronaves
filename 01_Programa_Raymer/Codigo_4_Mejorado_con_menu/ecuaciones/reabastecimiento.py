"""Eventos de transferencia del receptor, sin modelo ni optimización del cisterna."""
import math


def numero(fila, clave, defecto=0.0):
    valor = fila.get(clave)
    n = defecto if valor in (None, "") else float(valor)
    if not math.isfinite(n):
        raise ValueError(f"{clave} debe ser finito")
    return n


def plan_contacto(fila, cfg):
    """Tasa bruta del cisterna; eficiencia entrega masa neta al receptor.

    El objetivo bruto corta la transferencia antes del final del contacto,
    pero la aeronave consume combustible durante toda su duración. No se
    recorta la entrega para esconder sobrecapacidad o exceso de masa.
    """
    duration = numero(fila, "duracion_s")
    rate = numero(fila, "tasa_transferencia_kg_s")
    efficiency = numero(fila, "eficiencia_transferencia", 1.0)
    target = numero(fila, "combustible_objetivo_bruto_kg", duration*rate)
    minimum = numero(fila, "reserva_min_precontacto_kg", cfg.get("reabastecimiento", {}).get("reserva_min_precontacto_kg", 0.0))
    success = str(fila.get("contacto_exitoso", "1")).lower() not in {"0", "false", "no", "fallo"}
    if fila.get("nombre") in cfg.get("reabastecimiento", {}).get("contactos_fallidos", []):
        success = False
    if duration <= 0 or min(rate, target, minimum) < 0 or not 0 < efficiency <= 1:
        raise ValueError("Contacto: duración positiva, tasa/objetivo/reserva >=0 y eficiencia en (0,1]")
    if target > duration*rate+1e-6:
        raise ValueError("Contacto: objetivo bruto excede tasa por duración disponible")
    if not success:
        delivered = 0.0
        transfer_duration = 0.0
    else:
        delivered = target
        transfer_duration = target/rate if rate else 0.0
    return {"duracion_s": duration, "tasa_bruta_kg_s": rate,
            "tasa_neta_kg_s": rate*efficiency if success else 0.0,
            "eficiencia": efficiency, "bruto_kg": delivered,
            "neto_kg": delivered*efficiency, "duracion_transferencia_s": transfer_duration,
            "reserva_min_precontacto_kg": minimum, "contacto_exitoso": success,
            "estado": "contacto exitoso" if success else "fallo de contacto: sin transferencia"}
