"""Contadores del menú y de la cabecera (consultas ligeras por página)."""

from __future__ import annotations

from sqlalchemy import func, select

from app.modelos import Incidencia, Notificacion, Servicio
from app.permisos import DESTINO_DE_ROL, ROLES_GOBERNANZA
from app.web import hoy_local


def menu_de(s) -> dict:
    db = s.db
    m: dict = {"avisos": db.execute(select(func.count()).select_from(Notificacion).where(
        Notificacion.tenant_id == s.tid, Notificacion.usuario_id == s.uid, Notificacion.leida.is_(False))).scalar()}
    hoteles = [h.id for h in s.hoteles()]
    hoy = hoy_local(s.tenant)
    if s.rol in ROLES_GOBERNANZA and hoteles:
        m["revisar"] = db.execute(select(func.count()).select_from(Servicio).where(
            Servicio.tenant_id == s.tid, Servicio.hotel_id.in_(hoteles), Servicio.fecha == hoy, Servicio.estado == "hecha",
            Servicio.revisar.is_(True))).scalar()
        m["sin_asignar"] = db.execute(select(func.count()).select_from(Servicio).where(
            Servicio.tenant_id == s.tid, Servicio.hotel_id.in_(hoteles), Servicio.fecha == hoy, Servicio.asignado_id.is_(None),
            Servicio.estado.in_(("pendiente", "no_molestar", "repasar")))).scalar()
    if s.rol in ROLES_GOBERNANZA:
        from app.modelos import SolicitudAusencia
        m["ausencias"] = db.execute(select(func.count()).select_from(SolicitudAusencia).where(
            SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.estado == "pendiente", SolicitudAusencia.usuario_id != s.uid)).scalar()
    from app.modelos import Intercambio
    m["intercambios"] = db.execute(select(func.count()).select_from(Intercambio).where(
        Intercambio.tenant_id == s.tid, Intercambio.companera_id == s.uid, Intercambio.estado == "propuesto")).scalar()
    if s.rol in ROLES_GOBERNANZA:
        m["intercambios"] += db.execute(select(func.count()).select_from(Intercambio).where(
            Intercambio.tenant_id == s.tid, Intercambio.estado == "aceptado", Intercambio.solicitante_id != s.uid,
            Intercambio.companera_id != s.uid)).scalar()
    m["ausencias"] = (m.get("ausencias") or 0) + m["intercambios"]
    if s.rol == "camarera":
        m["mis_pendientes"] = db.execute(select(func.count()).select_from(Servicio).where(
            Servicio.tenant_id == s.tid, Servicio.asignado_id == s.uid, Servicio.fecha == hoy,
            Servicio.estado.in_(("pendiente", "en_curso", "repasar", "no_molestar")))).scalar()
    q = select(func.count()).select_from(Incidencia).where(Incidencia.tenant_id == s.tid, Incidencia.estado != "resuelta",
                                                           Incidencia.hotel_id.in_(hoteles))
    if s.rol not in ROLES_GOBERNANZA:
        destino = DESTINO_DE_ROL.get(s.rol)
        q = q.where((Incidencia.destino == destino) | (Incidencia.creado_por_id == s.uid)) if destino else q.where(Incidencia.creado_por_id == s.uid)
    m["incidencias"] = db.execute(q).scalar() if hoteles else 0
    from app.servicios import fichajes
    f = fichajes.estado(db, s.tenant, s.usuario)
    if f.get("aplica"):
        f["hoy"] = fichajes.date_local(s.tenant).isoformat()
        f["desde_ts"] = int(f["desde"].timestamp()) if f.get("desde") else 0
        f["base"] = f["trabajado_seg"] - int((fichajes.ahora() - f["desde"]).total_seconds()) if f.get("desde") else f["trabajado_seg"]
        m["fichaje"] = f
    return m
