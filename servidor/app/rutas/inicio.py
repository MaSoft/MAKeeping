"""Inicio de cada puesto (como el de MASupport): saludo, cifras que llevan a la lista ya filtrada y lo que toca hoy."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select

from app.ajustes_empresa import ajuste
from app.contexto import Sesion, sesion
from app.modelos import TERMINADOS, Habitacion, Incidencia, Servicio, SolicitudAusencia, Usuario
from app.permisos import DESTINO_DE_ROL, ROLES_GOBERNANZA
from app.servicios import cuadrante as csvc, pisos as psvc
from app.web import hoy_local, plantillas

router = APIRouter()


def _mi_semana(s: Sesion, hoy) -> list:
    """Los próximos 7 días de mi cuadrante (solo lo publicado, y las ausencias)."""
    h = csvc.hotel_de(s.db, s.tenant, s.usuario)
    tmap = {t.id: t for t in csvc.turnos_de(s.db, s.tenant, solo_activos=False)}
    celdas = csvc.dias(s.db, s.tid, [s.uid], hoy, hoy + timedelta(days=6))
    pub = csvc.publicado(s.db, s.tid, h.id, csvc.departamento_de(s.rol), hoy) if h else None
    fest = csvc.festivos(s.db, s.tid, h.id, hoy, hoy + timedelta(days=6)) if h else {}
    res = []
    for d in csvc.rango(hoy, hoy + timedelta(days=6)):
        x = celdas.get((s.uid, d))
        visible = x is not None and (x.tipo in csvc.AUSENCIAS or (pub is not None and d <= pub.hasta))
        res.append((d, x if visible else None, fest.get(d)))
    return res, tmap


@router.get("/inicio", response_class=HTMLResponse)
def inicio(request: Request, s: Sesion = Depends(sesion)):
    hoy = hoy_local(s.tenant)
    ctx: dict = {"hoy": hoy, "NOMBRES_DIA": csvc.NOMBRES_DIA, "CODIGOS_DIA": csvc.CODIGOS_DIA}
    semana, tmap = _mi_semana(s, hoy)
    ctx |= {"semana": semana, "tmap": tmap}
    hoteles = s.hoteles()
    hotel = s.hotel() if hoteles else None
    ctx["hotel"] = hotel
    ids_hoteles = [h.id for h in hoteles]
    if s.rol in ROLES_GOBERNANZA and hotel:
        servs = psvc.servicios_dia(s.db, s.tid, hotel.id, hoy)
        habs = s.db.execute(select(Habitacion).where(Habitacion.hotel_id == hotel.id, Habitacion.activa.is_(True))).scalars().all()
        ctx["k"] = {
            "hechas": sum(1 for x in servs if x.estado in TERMINADOS), "total": len(servs),
            "revisar": sum(1 for x in servs if x.estado == "hecha" and x.revisar),
            "sin_asignar": sum(1 for x in servs if x.asignado_id is None and x.estado not in TERMINADOS),
            "salidas_pend": sum(1 for x in servs if x.tipo in psvc.TIPOS_CON_SALIDA and not x.salida_hecha),
            "fuera_orden": sum(1 for h in habs if h.bloqueo == "fuera_orden"),
            "incidencias": s.db.execute(select(func.count()).select_from(Incidencia).where(
                Incidencia.tenant_id == s.tid, Incidencia.hotel_id.in_(ids_hoteles), Incidencia.estado != "resuelta")).scalar(),
            "ausencias": s.db.execute(select(func.count()).select_from(SolicitudAusencia).where(
                SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.estado == "pendiente", SolicitudAusencia.usuario_id != s.uid)).scalar(),
        }
        ctx["cargas"] = psvc.cargas(s.db, s.tenant, hotel, hoy)
        # Quién trabaja hoy según el cuadrante, por turno.
        gente = csvc.personas(s.db, s.tenant, hotel, "pisos")
        hoy_celdas = csvc.dias(s.db, s.tid, [u.id for u in gente], hoy, hoy)
        por_turno: dict = {}
        fuera = []
        for u in gente:
            x = hoy_celdas.get((u.id, hoy))
            if x is not None and x.tipo == "turno" and x.turno_id in tmap:
                por_turno.setdefault(tmap[x.turno_id], []).append(u)
            elif x is not None and x.tipo in csvc.AUSENCIAS:
                fuera.append((u, x))
        ctx["por_turno"] = sorted(por_turno.items(), key=lambda kv: (kv[0].orden, kv[0].codigo))
        ctx["fuera"] = fuera
        # Próximas ausencias aprobadas (14 días).
        nombres = dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())
        ctx["proximas"] = [(nombres.get(x.usuario_id, "?"), x) for x in s.db.execute(select(SolicitudAusencia).where(
            SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.estado == "aprobada", SolicitudAusencia.tipo != "librar",
            SolicitudAusencia.hasta >= hoy, SolicitudAusencia.desde <= hoy + timedelta(days=14))
            .order_by(SolicitudAusencia.desde)).scalars()]
        # ¿Está publicado el cuadrante del mes que viene? Aviso de la antelación del convenio.
        sig = (hoy.replace(day=28) + timedelta(days=4)).replace(day=1)
        antelacion = int(ajuste(s.tenant, "dias_antelacion_cuadrante"))
        if not csvc.publicado(s.db, s.tid, hotel.id, "pisos", sig):
            quedan = (sig - hoy).days - antelacion
            if quedan <= 10:
                ctx["aviso_cuadrante"] = (sig, quedan)
    if s.rol == "camarera":
        mias = s.db.execute(select(Servicio).where(Servicio.tenant_id == s.tid, Servicio.asignado_id == s.uid, Servicio.fecha == hoy)).scalars().all()
        ctx["mias"] = {"total": len(mias), "hechas": sum(1 for x in mias if x.estado in TERMINADOS),
                       "repasar": sum(1 for x in mias if x.estado == "repasar"), "urgentes": sum(1 for x in mias if x.prioridad == 2 and x.estado not in TERMINADOS)}
    if s.rol == "recepcion" and hotel:
        servs = psvc.servicios_dia(s.db, s.tid, hotel.id, hoy)
        habs = s.db.execute(select(Habitacion).where(Habitacion.hotel_id == hotel.id, Habitacion.activa.is_(True))).scalars().all()
        ctx["rec"] = {"salidas_pend": sum(1 for x in servs if x.tipo in psvc.TIPOS_CON_SALIDA and not x.salida_hecha),
                      "llegadas": sum(1 for x in servs if x.tipo in ("llegada", "salida_entrada")),
                      "listas": sum(1 for h in habs if h.ocupacion == "vacia" and h.limpieza == "revisada" and not h.bloqueo)}
    destino = DESTINO_DE_ROL.get(s.rol)
    if destino and ids_hoteles:
        ctx["para_mi"] = s.db.execute(select(Incidencia).where(Incidencia.tenant_id == s.tid, Incidencia.hotel_id.in_(ids_hoteles),
                                                               Incidencia.destino == destino, Incidencia.estado != "resuelta")
                                      .order_by(Incidencia.urgente.desc(), Incidencia.creado).limit(8)).scalars().all()
        ctx["habs_num"] = dict(s.db.execute(select(Habitacion.id, Habitacion.numero).where(Habitacion.tenant_id == s.tid)).all())
    ctx["mis_solicitudes"] = s.db.execute(select(SolicitudAusencia).where(SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.usuario_id == s.uid,
                                                                          SolicitudAusencia.hasta >= hoy).order_by(SolicitudAusencia.desde).limit(5)).scalars().all()
    from app.modelos import ESTADOS_SOLICITUD, TIPOS_SOLICITUD
    ctx |= {"TIPOS_SOLICITUD": TIPOS_SOLICITUD, "ESTADOS_SOLICITUD": ESTADOS_SOLICITUD}
    return plantillas.respuesta(request, "inicio.html", ctx)
