"""Incidencias (averías, faltas, encargos a valet o lencería) y objetos olvidados."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import select

from app.config import ajustes
from app.contexto import Sesion, requiere, sesion
from app.modelos import DESTINOS, Habitacion, Incidencia, ObjetoOlvidado, Usuario
from app.permisos import DESTINO_DE_ROL, ROLES_GOBERNANZA
from app.seguridad.sesiones import verificar_csrf
from app.servicios import pisos as psvc
from app.servicios import incidencias as isvc
from app.servicios.comun import auditar, con_rol, notificar_varios, siguiente_numero
from app.web import plantillas, redirigir, volver

router = APIRouter(dependencies=[Depends(verificar_csrf)])

FOTO_MAX = isvc.FOTO_MAX


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _uuid(v) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except ValueError:
        raise HTTPException(404) from None


def _visible(s: Sesion, i: Incidencia) -> bool:
    """Gobernanza y dirección ven todo; cada departamento, lo suyo; cualquiera, lo que ha abierto."""
    if i.hotel_id not in {h.id for h in s.hoteles()}:
        return False
    return s.rol in ROLES_GOBERNANZA or DESTINO_DE_ROL.get(s.rol) == i.destino or i.creado_por_id == s.uid


def puede_atender(s: Sesion, i: Incidencia) -> bool:
    return s.rol in ROLES_GOBERNANZA or DESTINO_DE_ROL.get(s.rol) == i.destino


@router.get("/incidencias", response_class=HTMLResponse)
def lista(request: Request, estado: str = "abiertas", s: Sesion = Depends(sesion)):
    hoteles = {h.id: h for h in s.hoteles()}
    q = select(Incidencia).where(Incidencia.tenant_id == s.tid, Incidencia.hotel_id.in_(list(hoteles)))
    if s.rol not in ROLES_GOBERNANZA:
        destino = DESTINO_DE_ROL.get(s.rol)
        q = q.where((Incidencia.destino == destino) | (Incidencia.creado_por_id == s.uid)) if destino else q.where(Incidencia.creado_por_id == s.uid)
    q = q.where(Incidencia.estado != "resuelta") if estado != "resueltas" else q.where(Incidencia.estado == "resuelta")
    filas = s.db.execute(q.order_by(Incidencia.urgente.desc(), Incidencia.creado.desc()).limit(300)).scalars().all()
    habs = dict(s.db.execute(select(Habitacion.id, Habitacion.numero).where(Habitacion.tenant_id == s.tid)).all())
    nombres = dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())
    return plantillas.respuesta(request, "incidencias/lista.html", {"filas": filas, "habs": habs, "nombres": nombres, "hoteles": hoteles,
                                                                   "estado": estado, "puede_atender": lambda i: puede_atender(s, i)})


@router.get("/incidencias/nueva", response_class=HTMLResponse)
def nueva(request: Request, habitacion: str = "", destino: str = "mantenimiento", s: Sesion = Depends(sesion)):
    hotel = s.hotel()
    habs = psvc.plano(s.db, s.tid, hotel).habitaciones
    return plantillas.respuesta(request, "incidencias/nueva.html", {"hotel": hotel, "hoteles": s.hoteles(), "habs": habs,
                                                                   "habitacion": habitacion, "destino": destino if destino in DESTINOS else "mantenimiento"})


@router.post("/incidencias/nueva")
async def crear(request: Request, s: Sesion = Depends(sesion)):
    f = await request.form()
    hotel = s.hotel(str(f.get("hotel", "")))
    destino = str(f.get("destino", ""))
    descripcion = str(f.get("descripcion", "")).strip()
    hab = None
    if f.get("habitacion"):
        hab = s.db.execute(select(Habitacion).where(Habitacion.tenant_id == s.tid, Habitacion.hotel_id == hotel.id,
                                                    Habitacion.id == _uuid(f.get("habitacion")))).scalar_one_or_none()
        if hab is None:
            raise HTTPException(404, "Habitación no encontrada")
    lugar = str(f.get("lugar", "")).strip()[:120]
    archivo = f.get("foto")
    foto = await archivo.read(FOTO_MAX + 1) if archivo is not None and getattr(archivo, "filename", "") else None
    try:
        i = isvc.crear(s, hotel, hab, lugar, destino, descripcion, bool(f.get("urgente")), bool(f.get("bloquea")), foto)
    except isvc.ErrorIncidencia as e:
        return redirigir("/incidencias/nueva", request, ("aviso", str(e)))
    s.db.commit()
    return redirigir("/mi-hoja" if s.rol == "camarera" else "/incidencias", request,
                     ("ok", f"Incidencia {i.numero} enviada a {DESTINOS[destino].lower()}"))


def _incidencia(s: Sesion, iid: str) -> Incidencia:
    i = s.db.execute(select(Incidencia).where(Incidencia.tenant_id == s.tid, Incidencia.id == _uuid(iid))).scalar_one_or_none()
    if i is None or not _visible(s, i):
        raise HTTPException(404, "Incidencia no encontrada")
    return i


@router.get("/incidencias/{iid}", response_class=HTMLResponse)
def ficha(iid: str, request: Request, s: Sesion = Depends(sesion)):
    i = _incidencia(s, iid)
    nombres = dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())
    hab = s.db.get(Habitacion, i.habitacion_id) if i.habitacion_id else None
    return plantillas.respuesta(request, "incidencias/ficha.html", {"i": i, "hab": hab, "nombres": nombres, "puede": puede_atender(s, i)})


@router.get("/incidencias/{iid}/foto")
def foto(iid: str, s: Sesion = Depends(sesion)):
    i = _incidencia(s, iid)
    if not i.foto_ruta:
        raise HTTPException(404)
    ruta = (ajustes().almacen_ruta / i.foto_ruta).resolve()
    if not str(ruta).startswith(str(ajustes().almacen_ruta.resolve())) or not ruta.is_file():
        raise HTTPException(404)
    return FileResponse(ruta, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/incidencias/{iid}/estado")
async def cambiar(iid: str, request: Request, s: Sesion = Depends(sesion)):
    i = _incidencia(s, iid)
    if not puede_atender(s, i):
        raise HTTPException(403, "No tienes permiso para esto")
    f = await request.form()
    nuevo = str(f.get("estado", ""))
    if nuevo not in ("abierta", "en_curso", "resuelta"):
        raise HTTPException(400)
    i.estado = nuevo
    if nuevo == "en_curso" and i.asignado_id is None:
        i.asignado_id = s.uid
    if nuevo == "resuelta":
        i.resuelta_por_id, i.resuelta_en = s.uid, ahora()
        i.nota_resolucion = str(f.get("nota", "")).strip()[:500]
        if i.creado_por_id and i.creado_por_id != s.uid:
            from app.servicios.comun import notificar
            notificar(s.db, s.tenant, s.db.get(Usuario, i.creado_por_id), f"Incidencia {i.numero} resuelta", i.nota_resolucion, f"/incidencias/{i.id}")
    else:
        i.resuelta_por_id, i.resuelta_en = None, None
    s.db.flush()
    if i.habitacion_id and i.bloquea:
        psvc.actualizar_bloqueo(s.db, s.tenant, s.db.get(Habitacion, i.habitacion_id))
    auditar(s, "incidencia_" + nuevo, "incidencia", i.id, numero=i.numero)
    s.db.commit()
    return redirigir(f"/incidencias/{i.id}", request, ("ok", "Incidencia actualizada"))


# ---- Objetos olvidados ----------------------------------------------------------------------------------------

@router.get("/objetos", response_class=HTMLResponse)
def objetos(request: Request, estado: str = "guardado", s: Sesion = Depends(sesion)):
    hoteles = {h.id: h for h in s.hoteles()}
    q = select(ObjetoOlvidado).where(ObjetoOlvidado.tenant_id == s.tid, ObjetoOlvidado.hotel_id.in_(list(hoteles)))
    q = q.where(ObjetoOlvidado.estado == "guardado") if estado == "guardado" else q.where(ObjetoOlvidado.estado != "guardado")
    filas = s.db.execute(q.order_by(ObjetoOlvidado.encontrado_en.desc()).limit(300)).scalars().all()
    habs = dict(s.db.execute(select(Habitacion.id, Habitacion.numero).where(Habitacion.tenant_id == s.tid)).all())
    nombres = dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())
    from app.ajustes_empresa import ajuste
    return plantillas.respuesta(request, "incidencias/objetos.html", {
        "filas": filas, "habs": habs, "nombres": nombres, "estado": estado, "hotel": s.hotel(), "hoteles": s.hoteles(),
        "todas_habs": psvc.plano(s.db, s.tid, s.hotel()).habitaciones, "dias": int(ajuste(s.tenant, "dias_objetos")),
        "gestiona": s.rol in (*ROLES_GOBERNANZA, "recepcion")})


@router.post("/objetos")
async def objeto_nuevo(request: Request, s: Sesion = Depends(sesion)):
    f = await request.form()
    hotel = s.hotel(str(f.get("hotel", "")))
    descripcion = str(f.get("descripcion", "")).strip()
    if len(descripcion) < 3:
        return redirigir("/objetos", request, ("aviso", "Describe el objeto"))
    hab = None
    if f.get("habitacion"):
        hab = s.db.execute(select(Habitacion).where(Habitacion.tenant_id == s.tid, Habitacion.hotel_id == hotel.id,
                                                    Habitacion.id == _uuid(f.get("habitacion")))).scalar_one_or_none()
    o = ObjetoOlvidado(tenant_id=s.tid, numero=siguiente_numero(s.db, s.tid, "objeto"), hotel_id=hotel.id, habitacion_id=hab.id if hab else None,
                       lugar=str(f.get("lugar", "")).strip()[:120], descripcion=descripcion[:500], valor=bool(f.get("valor")),
                       encontrado_por_id=s.uid, guardado_en=str(f.get("guardado_en", "")).strip()[:120])
    s.db.add(o)
    s.db.flush()
    if o.valor:
        notificar_varios(s.db, s.tenant, con_rol(s.db, s.tid, ("gobernanta", "recepcion"), hotel.id), f"Objeto de valor {o.numero}",
                         descripcion[:200], "/objetos", excepto=s.uid, urgente=True)
    auditar(s, "objeto_nuevo", "objeto", o.id, numero=o.numero)
    s.db.commit()
    texto = f"Objeto {o.numero} registrado" + (": entrégalo ya a la gobernanta o a recepción" if o.valor else "")
    return redirigir(volver(request, "/objetos"), request, ("ok", texto))


@router.post("/objetos/{oid}/cerrar")
async def objeto_cerrar(oid: str, request: Request, s: Sesion = Depends(requiere(*ROLES_GOBERNANZA, "recepcion"))):
    o = s.db.execute(select(ObjetoOlvidado).where(ObjetoOlvidado.tenant_id == s.tid, ObjetoOlvidado.id == _uuid(oid))).scalar_one_or_none()
    if o is None or o.hotel_id not in {h.id for h in s.hoteles()}:
        raise HTTPException(404)
    f = await request.form()
    estado = str(f.get("estado", ""))
    if estado not in ("entregado", "desechado"):
        raise HTTPException(400)
    a_quien = str(f.get("entregado_a", "")).strip()
    if estado == "entregado" and not a_quien:
        return redirigir("/objetos", request, ("aviso", "Indica a quién se entrega"))
    o.estado, o.entregado_a, o.cerrado_en, o.cerrado_por_id = estado, a_quien[:200], ahora(), s.uid
    o.nota = str(f.get("nota", "")).strip()[:500]
    auditar(s, "objeto_" + estado, "objeto", o.id, numero=o.numero)
    s.db.commit()
    return redirigir("/objetos", request, ("ok", f"Objeto {o.numero} {estado}"))
