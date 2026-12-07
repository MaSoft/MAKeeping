"""Historial de trabajo, plan de vacaciones y un cambio de turno para la demostración: python -m scripts.demo_equipo <dominio>

Datos ficticios y FIJOS (sin azar): 45 días de habitaciones hechas con tiempos de inicio y fin para que el informe de carga
y la medición de tiempos tengan contenido; plan de vacaciones del año siguiente abierto con tramos y algunas preferencias;
y una propuesta de cambio de turno esperando respuesta. Si ya hay historial, no hace nada.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from app.bd import fijar_tenant, nueva_sesion
from app.modelos import Dominio, Habitacion, Hotel, Intercambio, Servicio, Tenant, Usuario
from app.servicios import cuadrante as csvc, equipo as esvc

# Minutos reales de cada tipo (patrón fijo que se repite) para la medición de tiempos.
DURACIONES = {"salida": [34, 31, 38, 33, 36, 35, 32], "cliente": [16, 18, 15, 17, 19, 16, 14], "llegada": [11, 9, 12, 10, 11, 10, 13]}
PATRON = ["salida", "cliente", "cliente", "salida", "cliente", "llegada", "cliente", "cliente", "salida", "cliente"]


def cargar(db, t: Tenant, h: Hotel, hoy: date) -> None:
    if db.execute(select(Servicio).where(Servicio.tenant_id == t.id, Servicio.fecha < hoy - timedelta(days=2))).first():
        print("La demo ya tiene historial: no se toca nada.")
        return
    camareras = list(db.execute(select(Usuario).where(Usuario.tenant_id == t.id, Usuario.rol == "camarera").order_by(Usuario.nombre)).scalars())
    habs = list(db.execute(select(Habitacion).where(Habitacion.hotel_id == h.id).order_by(Habitacion.numero)).scalars())
    for dia in range(45, 2, -1):
        fecha = hoy - timedelta(days=dia)
        usadas = 0  # habitaciones distintas cada día (una habitación, un servicio al día)
        for i, u in enumerate(camareras):
            if (dia + i) % 7 in (0, 1):  # dos libres seguidos por semana
                continue
            n = min(8 + (i + dia) % 3, len(habs) - usadas)  # entre 8 y 10 habitaciones
            reloj = datetime.combine(fecha, time(8, 30), timezone.utc)
            for k in range(n):
                tipo = PATRON[(k + i) % len(PATRON)]
                dur = DURACIONES[tipo][(k + dia) % 7]
                hab = habs[(usadas + dia) % len(habs)]
                usadas += 1
                db.add(Servicio(tenant_id=t.id, hotel_id=h.id, habitacion_id=hab.id, fecha=fecha, tipo=tipo, estado="revisada" if tipo != "cliente" else "hecha",
                                minutos=csvc_minutos(t, tipo), minutos_extra=20 if (k == 3 and (dia + i) % 9 == 0) else 0,
                                motivo_extra="Habitación con muchos restos" if (k == 3 and (dia + i) % 9 == 0) else "",
                                asignado_id=u.id, hecho_por_id=u.id, inicio=reloj, fin=reloj + timedelta(minutes=dur)))
                reloj += timedelta(minutes=dur + 4)
    # Plan de vacaciones del año que viene, abierto, con tramos de verano y dos preferencias ya marcadas.
    anio = hoy.year + 1
    plan = esvc.plan_de(db, t, h, "pisos", anio, crear=True)
    tramos = [esvc.anadir_tramo(db, t, plan, date(anio, m, d1), date(anio, m, d2), plazas) for m, d1, d2, plazas in
              ((6, 1, 15, 2), (6, 16, 30, 2), (7, 1, 15, 1), (7, 16, 31, 1), (8, 1, 15, 1), (8, 16, 31, 2))]
    plan.estado = "abierto"
    db.flush()
    esvc.elegir(db, t, plan, camareras[0], [tramos[4].id, tramos[3].id])
    esvc.elegir(db, t, plan, camareras[1], [tramos[4].id, tramos[5].id, tramos[0].id])
    # Cambio de turno propuesto entre dos camareras (un día publicado en que una trabaja y la otra libra).
    for d in csvc.rango(hoy + timedelta(days=1), hoy + timedelta(days=10)):
        celdas = csvc.dias(db, t.id, [u.id for u in camareras], d, d)
        trabaja = [u for u in camareras if getattr(celdas.get((u.id, d)), "tipo", "") == "turno"]
        libra = [u for u in camareras if getattr(celdas.get((u.id, d)), "tipo", "") == "libre"]
        if trabaja and libra:
            db.add(Intercambio(tenant_id=t.id, solicitante_id=trabaja[0].id, companera_id=libra[0].id, fecha=d, comentario="Tengo cita médica por la mañana"))
            break
    db.commit()
    print("Historial, plan de vacaciones y cambio de turno de la demo cargados.")


def csvc_minutos(t: Tenant, tipo: str) -> int:
    from app.ajustes_empresa import minutos_tipo
    return minutos_tipo(t, tipo)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Uso: python -m scripts.demo_equipo <dominio>")
    with nueva_sesion() as db:
        d = db.execute(select(Dominio).where(Dominio.host == sys.argv[1].strip().lower())).scalar_one_or_none()
        if d is None:
            sys.exit("No hay ninguna empresa con ese dominio")
        fijar_tenant(db, d.tenant_id)
        t = db.get(Tenant, d.tenant_id)
        h = db.execute(select(Hotel).where(Hotel.tenant_id == t.id)).scalars().first()
        from app.web import hoy_local
        cargar(db, t, h, hoy_local(t))


if __name__ == "__main__":
    main()
