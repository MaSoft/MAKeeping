"""Ajustes de cada empresa con sus valores por defecto. Se guardan en ``Tenant.ajustes`` (JSON)."""

from __future__ import annotations

# Lista de revisión por tipo de servicio. Punto de partida tomado de «Revisión de habitaciones en un hotel: pautas y
# protocolos» (Revista Limpiezas, 19/08/2026); cada empresa la cambia en Ajustes.
LISTA_SALIDA = [
    "Habitación y baño limpios",
    "Luces, grifos, teléfono y TV funcionan",
    "Papelería completa y en su sitio",
    "Cama bien hecha, sin manchas ni arrugas",
    "Minibar completo y dentro de fecha",
    "Toallas y amenities correctos y sin abrir",
    "Suelos y rincones aspirados y fregados",
    "Cortinas y orden general",
]
LISTA_CLIENTE = [
    "Sábanas y toallas según el cambio que toca",
    "Amenities repuestos",
    "Papeleras vacías",
    "Ventanas cerradas y cortinas entreabiertas",
    "Suelo limpio",
    "Orden general (sin tocar objetos del cliente)",
]

POR_DEFECTO: dict = {
    # Minutos de REFERENCIA por tipo de servicio, para repartir la carga. No es un cronómetro ni una cuota.
    "minutos": {"salida": 30, "salida_entrada": 30, "cliente": 15, "llegada": 10, "vacia": 5, "fondo": 60},
    # Minutos de una jornada de pisos dedicados a habitaciones (lo demás: office, carro, descansos…).
    "jornada_minutos": 360,
    # Tope de habitaciones por persona y día (0 = sin tope). Algunos convenios obligan a fijarlo (p. ej. Baleares).
    "max_habitaciones": 0,
    # Una vacía se repasa cada N días; si lleva más de M sin uso, aviso de dejar correr el agua (legionela).
    "dias_repaso_vacia": 3,
    "dias_agua_vacia": 5,
    # Habitaciones de cliente que se revisan al azar cada día por camarera (además de salidas y VIP).
    "revision_azar": 1,
    # Salidas: la camarera no puede empezar hasta que recepción confirme la salida del cliente.
    "esperar_salida": True,
    "lista_salida": LISTA_SALIDA,
    "lista_cliente": LISTA_CLIENTE,
    # Días que se guarda un objeto olvidado antes de avisar para decidir qué se hace con él.
    "dias_objetos": 90,
    # Cuadrante. Valores por defecto del convenio de hostelería de S/C de Tenerife 2025-2028 (BOP n.º 154, 22/12/2025):
    # art. 26.3 doce horas entre jornadas (también art. 34.3 ET), art. 26.5 dos días de descanso semanal consecutivos,
    # art. 22 turnos expuestos con una semana de antelación. Cada empresa los ajusta a SU convenio.
    "descanso_entre_jornadas_horas": 12,
    "libres_semana": 2,
    "libres_consecutivos": True,
    # Tope opcional de días seguidos trabajando (0 = no se aplica). NO lo exige el ET ni el convenio de Tenerife (solo
    # dos libres seguidos por semana); con un tope de 6 no se pueden rotar los fines de semana libres.
    "max_dias_seguidos": 0,
    "dias_antelacion_cuadrante": 7,
    # Máximo de personas del mismo puesto de vacaciones a la vez (0 = sin límite): solo avisa al aprobar.
    "cupo_vacaciones": 0,
    "motivos_permiso": ["Matrimonio", "Enfermedad grave u hospitalización de un familiar", "Fallecimiento de un familiar",
                        "Traslado de domicilio", "Deber público", "Exámenes", "Fuerza mayor familiar", "Otro"],
    # Control horario (art. 34.9 ET).
    "control_horario": True,
    "fichaje_aviso_horas": 10,
    # Cierre de sesión por inactividad (minutos; 0 = no se cierra) y aviso previo.
    "inactividad_minutos": 120,
    "inactividad_aviso_minutos": 2,
}


def ajuste(tenant, clave: str):
    valor = (getattr(tenant, "ajustes", None) or {}).get(clave)
    return POR_DEFECTO.get(clave) if valor is None else valor


def minutos_tipo(tenant, tipo: str) -> int:
    tabla = {**POR_DEFECTO["minutos"], **((getattr(tenant, "ajustes", None) or {}).get("minutos") or {})}
    try:
        return max(0, int(tabla.get(tipo, 0)))
    except (TypeError, ValueError):
        return POR_DEFECTO["minutos"].get(tipo, 0)


def inactividad(tenant, rol: str) -> tuple[int, int]:
    """(segundos sin interacción hasta cerrar la sesión, segundos de aviso antes); (0, 0) = no se cierra."""
    try:
        minutos = max(0, int(ajuste(tenant, "inactividad_minutos")))
        aviso = max(0, int(ajuste(tenant, "inactividad_aviso_minutos")))
    except (TypeError, ValueError):
        minutos, aviso = POR_DEFECTO["inactividad_minutos"], POR_DEFECTO["inactividad_aviso_minutos"]
    return minutos * 60, min(aviso, minutos // 2) * 60
