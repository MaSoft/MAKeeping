"""Cuadrante de la demostración: python -m scripts.demo_cuadrante <dominio>

Sobre la empresa de demostración ya creada (scripts.demo): cobertura mínima, festivos, solicitudes de ausencia, el mes
actual y el siguiente optimizados y el actual publicado. Si ya tiene cobertura, no hace nada (no borra datos).
"""

from __future__ import annotations

import sys
from datetime import date, timedelta

from sqlalchemy import select

from app.bd import fijar_tenant, nueva_sesion
from app.modelos import Cobertura, Dominio, Festivo, Hotel, SolicitudAusencia, Tenant, Usuario
from app.servicios import cuadrante as csvc

# Festivos de 2026 que se ponen en la demo: los nacionales de fecha fija y el Día de Canarias (30 de mayo).
FESTIVOS_EXTRA = [(5, 30, "Día de Canarias")]


def cargar(db, t: Tenant, h: Hotel, hoy: date) -> None:
    if db.execute(select(Cobertura).where(Cobertura.tenant_id == t.id)).first():
        print("La demo ya tiene cuadrante: no se toca nada.")
        return
    turnos = {x.codigo: x for x in csvc.turnos_de(db, t)}
    for ds in range(7):
        db.add(Cobertura(tenant_id=t.id, hotel_id=h.id, rol="camarera", turno_id=turnos["M"].id, dia_semana=ds, minimo=3 if ds < 5 else 2))
        db.add(Cobertura(tenant_id=t.id, hotel_id=h.id, rol="valet", turno_id=turnos["M"].id, dia_semana=ds, minimo=1 if ds < 5 else 0))
        db.add(Cobertura(tenant_id=t.id, hotel_id=h.id, rol="recepcion", turno_id=turnos["M"].id, dia_semana=ds, minimo=1))
    for anio in (hoy.year, hoy.year + 1):
        for mm, dd, nombre in [(1, 1, "Año Nuevo"), (1, 6, "Epifanía del Señor"), (5, 1, "Fiesta del Trabajo"), (8, 15, "Asunción de la Virgen"),
                               (10, 12, "Fiesta Nacional de España"), (11, 1, "Todos los Santos"), (12, 6, "Día de la Constitución"),
                               (12, 8, "Inmaculada Concepción"), (12, 25, "Natividad del Señor")] + FESTIVOS_EXTRA:
            db.add(Festivo(tenant_id=t.id, hotel_id=h.id, fecha=date(anio, mm, dd), nombre=nombre))
    db.flush()
    gente = {u.email.split("@")[0]: u for u in db.execute(select(Usuario).where(Usuario.tenant_id == t.id)).scalars()}
    gob = gente["gobernanta"]
    sig = (hoy.replace(day=28) + timedelta(days=4)).replace(day=1)
    # Solicitudes: una aprobada (pasa al cuadrante), una pendiente para resolver y un deseo de librar.
    lucia = SolicitudAusencia(tenant_id=t.id, usuario_id=gente["lucia"].id, tipo="permiso", motivo="Traslado de domicilio",
                              desde=sig + timedelta(days=9), hasta=sig + timedelta(days=9), comentario="Me cambio de casa")
    db.add(lucia)
    db.add(SolicitudAusencia(tenant_id=t.id, usuario_id=gente["ana"].id, tipo="vacaciones", desde=sig + timedelta(days=14),
                             hasta=sig + timedelta(days=20), comentario="Viaje familiar"))
    db.add(SolicitudAusencia(tenant_id=t.id, usuario_id=gente["elena"].id, tipo="librar", desde=sig + timedelta(days=4),
                             hasta=sig + timedelta(days=4), comentario="Cumpleaños de mi hija"))
    db.flush()
    csvc.resolver(db, t, lucia, gob, True, "Aprobado", hoy)
    for depto in ("pisos", "recepcion"):
        desde, hasta = csvc.mes(hoy.year, hoy.month)
        csvc.optimizar(db, t, h, depto, max(desde, hoy - timedelta(days=hoy.weekday())), hasta, segundos=20)
        csvc.optimizar(db, t, h, depto, *csvc.mes(sig.year, sig.month), segundos=20)
        csvc.publicar(db, t, h, depto, max(desde, hoy - timedelta(days=hoy.weekday())), hasta, gob, hoy)
    db.commit()
    print("Cuadrante de la demo cargado.")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Uso: python -m scripts.demo_cuadrante <dominio>")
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
