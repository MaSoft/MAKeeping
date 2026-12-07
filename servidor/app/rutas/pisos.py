"""Pisos: panel de habitaciones, preparar el día, reparto, hoja de la camarera, revisión, recepción y ficha de habitación."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.ajustes_empresa import ajuste
from app.contexto import Sesion, requiere
from app.modelos import (
    LIMPIEZA, OCUPACION, TERMINADOS, Habitacion, Incidencia, Revision, Servicio, Usuario,
)
from app.permisos import ROLES_GOBERNANZA, ROLES_RECEPCION, ROLES_REPARTO
from app.seguridad.sesiones import verificar_csrf
from app.servicios import importacion, pisos as psvc
from app.servicios.comun import auditar
from app.web import hoy_local, plantillas, redirigir, volver

router = APIRouter(dependencies=[Depends(verificar_csrf)])
gobernanza = requiere(*ROLES_GOBERNANZA)
recepcion = requiere(*ROLES_RECEPCION)
camarera = requiere(*ROLES_REPARTO, *ROLES_GOBERNANZA)


def _fecha(s: Sesion, valor: str | None) -> date:
    hoy = hoy_local(s.tenant)
    try:
        d = date.fromisoformat(valor) if valor else hoy
    except ValueError:
        return hoy
    return d if hoy - timedelta(days=90) <= d <= hoy + timedelta(days=14) else hoy


def _uuid(valor) -> uuid.UUID:
    try:
        return uuid.UUID(str(valor))
    except ValueError:
        raise HTTPException(404) from None


def _servicio(s: Sesion, sid) -> Servicio:
    x = s.db.execute(select(Servicio).where(Servicio.tenant_id == s.tid, Servicio.id == _uuid(sid))).scalar_one_or_none()
    if x is None or x.hotel_id not in {h.id for h in s.hoteles()}:
        raise HTTPException(404, "No encontrado")
    return x


def _habitacion(s: Sesion, hid) -> Habitacion:
    h = s.db.execute(select(Habitacion).where(Habitacion.tenant_id == s.tid, Habitacion.id == _uuid(hid))).scalar_one_or_none()
    if h is None or h.hotel_id not in {x.id for x in s.hoteles()}:
        raise HTTPException(404, "Habitación no encontrada")
    return h


def _nombres(s: Sesion) -> dict:
    return dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())


def _base(s: Sesion, hotel: str | None, fecha: str | None) -> dict:
    h = s.hotel(hotel)
    if hotel and (s.usuario.preferencias or {}).get("hotel") != str(h.id):
        s.usuario.preferencias = {**(s.usuario.preferencias or {}), "hotel": str(h.id)}
        s.db.commit()
    d = _fecha(s, fecha)
    return {"hotel": h, "hoteles": s.hoteles(), "fecha": d, "hoy": hoy_local(s.tenant), "es_hoy": d == hoy_local(s.tenant)}


# ---- Panel de habitaciones ------------------------------------------------------------------------------------

@router.get("/pisos", response_class=HTMLResponse)
def panel(request: Request, hotel: str = "", fecha: str = "", s: Sesion = Depends(requiere(*ROLES_GOBERNANZA, "recepcion", "mantenimiento"))):
    ctx = _base(s, hotel, fecha)
    p = psvc.plano(s.db, s.tid, ctx["hotel"])
    servs = {x.habitacion_id: x for x in psvc.servicios_dia(s.db, s.tid, ctx["hotel"].id, ctx["fecha"])}
    plantas: list[tuple[str, list]] = []
    for h in p.habitaciones:
        nombre = p.plantas[h.planta_id].nombre if h.planta_id in p.plantas else "Sin planta"
        if not plantas or plantas[-1][0] != nombre:
            plantas.append((nombre, []))
        plantas[-1][1].append((h, servs.get(h.id)))
    lista = list(servs.values())
    cuenta = {
        "salidas": sum(1 for x in lista if x.tipo in psvc.TIPOS_CON_SALIDA),
        "salidas_pend": sum(1 for x in lista if x.tipo in psvc.TIPOS_CON_SALIDA and not x.salida_hecha),
        "llegadas": sum(1 for x in lista if x.tipo in ("llegada", "salida_entrada")),
        "hechas": sum(1 for x in lista if x.estado in TERMINADOS),
        "total": len(lista),
        "revisar": sum(1 for x in lista if x.estado == "hecha" and x.revisar),
        "sin_asignar": sum(1 for x in lista if x.asignado_id is None and x.estado not in TERMINADOS),
        "fuera_orden": sum(1 for h in p.habitaciones if h.bloqueo == "fuera_orden"),
        "listas": sum(1 for h in p.habitaciones if h.ocupacion == "vacia" and h.limpieza == "revisada" and not h.bloqueo),
    }
    return plantillas.respuesta(request, "pisos/panel.html", {**ctx, "plantas": plantas, "cuenta": cuenta, "nombres": _nombres(s),
                                                             "secciones": p.secciones, "tipos": p.tipos})


# ---- Preparar el día ------------------------------------------------------------------------------------------

@router.get("/preparar", response_class=HTMLResponse)
def preparar(request: Request, hotel: str = "", fecha: str = "", s: Sesion = Depends(recepcion)):
    ctx = _base(s, hotel, fecha)
    servs = psvc.servicios_dia(s.db, s.tid, ctx["hotel"].id, ctx["fecha"])
    habs = {h.id: h.numero for h in psvc.plano(s.db, s.tid, ctx["hotel"]).habitaciones}
    previo = {"salidas": ", ".join(sorted((habs[x.habitacion_id] for x in servs if x.tipo in psvc.TIPOS_CON_SALIDA), key=psvc.clave_numero)),
              "llegadas": ", ".join(f"{habs[x.habitacion_id]} {x.hora_llegada}".strip() for x in sorted(
                  (x for x in servs if x.tipo in ("llegada", "salida_entrada")), key=lambda x: psvc.clave_numero(habs[x.habitacion_id]))),
              "vip": ", ".join(sorted((habs[x.habitacion_id] for x in servs if x.vip), key=psvc.clave_numero))}
    resumen = {t: sum(1 for x in servs if x.tipo == t) for t in ("salida", "salida_entrada", "cliente", "llegada", "vacia", "fondo")}
    return plantillas.respuesta(request, "pisos/preparar.html", {**ctx, "previo": previo, "resumen": resumen, "total": len(servs)})


def _tras_preparar(request: Request, s: Sesion, ctx: dict, r: dict, errores: list[str] | None = None):
    texto = f"Día preparado: {r['creados']} nuevas, {r['actualizados']} cambiadas"
    if r["quitados"]:
        texto += f", {r['quitados']} quitadas"
    avisos = [("ok", texto)]
    if r["desconocidos"]:
        avisos.append(("aviso", "Habitaciones que no existen en este hotel: " + ", ".join(r["desconocidos"][:30])))
    for e in (errores or [])[:30]:
        avisos.append(("aviso", e))
    if len(avisos) == 1:
        destino = f"/reparto?hotel={ctx['hotel'].id}&fecha={ctx['fecha'].isoformat()}" if s.rol in ROLES_GOBERNANZA else \
            f"/recepcion?hotel={ctx['hotel'].id}&fecha={ctx['fecha'].isoformat()}"
        return redirigir(destino, request, avisos[0])
    return plantillas.respuesta(request, "pisos/preparado.html", {**ctx, "avisos_pagina": avisos})


@router.post("/preparar")
def preparar_guardar(request: Request, hotel: str = Form(""), fecha: str = Form(""), salidas: str = Form(""), llegadas: str = Form(""),
                     vip: str = Form(""), s: Sesion = Depends(recepcion)):
    ctx = _base(s, hotel, fecha)
    prev = psvc.Previsto.de_textos(salidas[:5000], llegadas[:5000], vip[:2000])
    r = psvc.preparar_dia(s.db, s.tenant, ctx["hotel"], ctx["fecha"], prev)
    auditar(s, "dia_preparado", "hotel", ctx["hotel"].id, fecha=ctx["fecha"].isoformat(), creados=r["creados"])
    s.db.commit()
    return _tras_preparar(request, s, ctx, r)


@router.post("/preparar/importar")
async def preparar_importar(request: Request, archivo: UploadFile, hotel: str = Form(""), fecha: str = Form(""),
                            s: Sesion = Depends(recepcion)):
    ctx = _base(s, hotel, fecha)
    datos = await archivo.read(importacion.MAX_BYTES + 1)
    try:
        prev, errores, filas = importacion.leer(archivo.filename or "", datos)
    except ValueError as e:
        return redirigir(f"/preparar?hotel={ctx['hotel'].id}&fecha={ctx['fecha'].isoformat()}", request, ("peligro", str(e)))
    r = psvc.preparar_dia(s.db, s.tenant, ctx["hotel"], ctx["fecha"], prev)
    auditar(s, "dia_importado", "hotel", ctx["hotel"].id, fecha=ctx["fecha"].isoformat(), filas=filas, errores=len(errores))
    s.db.commit()
    return _tras_preparar(request, s, ctx, r, errores)


# ---- Reparto ----------------------------------------------------------------------------------------------------

@router.get("/reparto", response_class=HTMLResponse)
def reparto(request: Request, hotel: str = "", fecha: str = "", s: Sesion = Depends(gobernanza)):
    ctx = _base(s, hotel, fecha)
    p = psvc.plano(s.db, s.tid, ctx["hotel"])
    servs = sorted(psvc.servicios_dia(s.db, s.tid, ctx["hotel"].id, ctx["fecha"]), key=lambda x: p.orden.get(x.habitacion_id, 0))
    plantilla = list(s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid, Usuario.activo.is_(True), Usuario.rol.in_(ROLES_REPARTO),
                                                        (Usuario.hotel_id == ctx["hotel"].id) | Usuario.hotel_id.is_(None))
                                  .order_by(Usuario.nombre)).scalars())
    dia = {u.id: m for u, m in psvc.personal_dia(s.db, s.tenant, ctx["hotel"], ctx["fecha"])}
    habs = {h.id: h for h in p.habitaciones}
    return plantillas.respuesta(request, "pisos/reparto.html", {
        **ctx, "servicios": servs, "habs": habs, "plantilla": plantilla, "dia": dia, "cargas": psvc.cargas(s.db, s.tenant, ctx["hotel"], ctx["fecha"]),
        "nombres": _nombres(s), "jornada": int(ajuste(s.tenant, "jornada_minutos")), "tope": int(ajuste(s.tenant, "max_habitaciones") or 0),
        "sin_asignar": [x for x in servs if x.asignado_id is None and x.estado not in TERMINADOS], "secciones": p.secciones})


@router.post("/reparto/personal")
async def reparto_personal(request: Request, s: Sesion = Depends(gobernanza)):
    f = await request.form()
    ctx = _base(s, str(f.get("hotel", "")), str(f.get("fecha", "")))
    validos = {u.id for u in s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid, Usuario.activo.is_(True),
                                                                 Usuario.rol.in_(ROLES_REPARTO))).scalars()}
    personas: dict = {}
    for v in f.getlist("persona"):
        uid = _uuid(v)
        if uid not in validos:
            continue
        texto = str(f.get(f"minutos_{uid}", "")).strip()
        try:
            minutos = max(0, min(720, int(texto))) if texto else None
        except ValueError:
            minutos = None
        personas[uid] = minutos
    psvc.fijar_personal(s.db, s.tenant, ctx["hotel"], ctx["fecha"], personas)
    auditar(s, "personal_dia", "hotel", ctx["hotel"].id, fecha=ctx["fecha"].isoformat(), personas=len(personas))
    s.db.commit()
    return redirigir(f"/reparto?hotel={ctx['hotel'].id}&fecha={ctx['fecha'].isoformat()}", request, ("ok", f"{len(personas)} personas trabajan este día"))


@router.post("/reparto/repartir")
def reparto_repartir(request: Request, hotel: str = Form(""), fecha: str = Form(""), rehacer: str = Form(""), s: Sesion = Depends(gobernanza)):
    ctx = _base(s, hotel, fecha)
    url = f"/reparto?hotel={ctx['hotel'].id}&fecha={ctx['fecha'].isoformat()}"
    try:
        r = psvc.repartir(s.db, s.tenant, ctx["hotel"], ctx["fecha"], rehacer=rehacer == "1")
    except psvc.ErrorPisos as e:
        return redirigir(url, request, ("aviso", str(e)))
    auditar(s, "reparto", "hotel", ctx["hotel"].id, fecha=ctx["fecha"].isoformat(), **r)
    s.db.commit()
    if r["sin_sitio"]:
        return redirigir(url, request, ("aviso", f"Repartidas {r['asignados']}. No caben {r['sin_sitio']} habitaciones "
                                                 f"({r['minutos_sin_sitio']} min): añade personal o asígnalas a mano"))
    return redirigir(url, request, ("ok", f"Repartidas {r['asignados']} habitaciones"))


@router.post("/servicios/{sid}/asignar")
def asignar(sid: str, request: Request, usuario: str = Form(""), s: Sesion = Depends(gobernanza)):
    x = _servicio(s, sid)
    uid = None
    if usuario:
        u = s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid, Usuario.id == _uuid(usuario), Usuario.activo.is_(True),
                                               Usuario.rol.in_(ROLES_REPARTO + ROLES_GOBERNANZA))).scalar_one_or_none()
        if u is None:
            raise HTTPException(404, "Persona no encontrada")
        uid = u.id
    try:
        psvc.asignar(s.db, x, uid)
    except psvc.ErrorPisos as e:
        return redirigir(volver(request, "/reparto"), request, ("aviso", str(e)))
    s.db.commit()
    return redirigir(volver(request, "/reparto"), request)


@router.post("/servicios/{sid}/prioridad")
def cambiar_prioridad(sid: str, request: Request, valor: int = Form(0), s: Sesion = Depends(recepcion)):
    x = _servicio(s, sid)
    try:
        psvc.prioridad(x, valor)
    except psvc.ErrorPisos as e:
        return redirigir(volver(request, "/recepcion"), request, ("aviso", str(e)))
    if x.asignado_id and valor == 2:
        from app.servicios.comun import notificar
        h = s.db.get(Habitacion, x.habitacion_id)
        notificar(s.db, s.tenant, s.db.get(Usuario, x.asignado_id), f"Urgente: habitación {h.numero}", "Recepción la necesita cuanto antes",
                  "/mi-hoja", urgente=True)
    s.db.commit()
    return redirigir(volver(request, "/recepcion"), request, ("ok", "Prioridad cambiada"))


# ---- Hoja de la camarera ------------------------------------------------------------------------------------------

@router.get("/mi-hoja", response_class=HTMLResponse)
def mi_hoja(request: Request, s: Sesion = Depends(camarera)):
    hoy = hoy_local(s.tenant)
    servs = list(s.db.execute(select(Servicio).where(Servicio.tenant_id == s.tid, Servicio.asignado_id == s.uid, Servicio.fecha == hoy)).scalars())
    habs = {h.id: h for h in s.db.execute(select(Habitacion).where(Habitacion.id.in_([x.habitacion_id for x in servs]))).scalars()} if servs else {}
    orden = {"en_curso": 0, "repasar": 1, "pendiente": 2, "no_molestar": 3}

    def clave(x: Servicio):
        h = habs.get(x.habitacion_id)
        return (orden.get(x.estado, 9), -x.prioridad, psvc.clave_numero(h.numero) if h else ())

    servs.sort(key=clave)
    hechas = sum(1 for x in servs if x.estado in TERMINADOS)
    return plantillas.respuesta(request, "pisos/mi_hoja.html", {"servicios": servs, "habs": habs, "hechas": hechas, "hoy": hoy,
                                                               "esperar_salida": bool(ajuste(s.tenant, "esperar_salida"))})


ACCIONES = {"empezar", "terminar", "no_molestar", "rechaza", "durmio_fuera", "extra"}


@router.post("/servicios/{sid}/{accion}")
async def accion_servicio(sid: str, accion: str, request: Request, s: Sesion = Depends(camarera)):
    if accion not in ACCIONES:
        raise HTTPException(404)
    x = _servicio(s, sid)
    f = await request.form()
    try:
        if accion == "empezar":
            psvc.empezar(s.db, s.tenant, x, s.usuario)
        elif accion == "terminar":
            psvc.terminar(s.db, s.tenant, x, s.usuario, str(f.get("observaciones", ""))[:500])
        elif accion == "extra":
            try:
                minutos = int(str(f.get("minutos", "0")))
            except ValueError:
                minutos = 0
            psvc.pedir_extra(s.db, s.tenant, x, s.usuario, minutos, str(f.get("motivo", "")))
        else:
            psvc.marcar(s.db, s.tenant, x, s.usuario, accion)
    except psvc.ErrorPisos as e:
        return redirigir(volver(request, "/mi-hoja"), request, ("aviso", str(e)))
    auditar(s, "servicio_" + accion, "servicio", x.id)
    s.db.commit()
    h = s.db.get(Habitacion, x.habitacion_id)
    textos = {"empezar": f"Empezada la {h.numero}", "terminar": f"Hecha la {h.numero}", "extra": "Avisada la gobernanta",
              "no_molestar": f"{h.numero}: no molestar (queda para más tarde)", "rechaza": f"{h.numero}: rechaza el servicio",
              "durmio_fuera": f"{h.numero}: avisada recepción"}
    return redirigir(volver(request, "/mi-hoja"), request, ("ok", textos[accion]))


# ---- Revisión ----------------------------------------------------------------------------------------------------

@router.get("/revision", response_class=HTMLResponse)
def revision(request: Request, hotel: str = "", fecha: str = "", todas: str = "", s: Sesion = Depends(gobernanza)):
    ctx = _base(s, hotel, fecha)
    p = psvc.plano(s.db, s.tid, ctx["hotel"])
    servs = [x for x in psvc.servicios_dia(s.db, s.tid, ctx["hotel"].id, ctx["fecha"]) if x.estado == "hecha" and (x.revisar or todas)]
    servs.sort(key=lambda x: (-x.prioridad, p.orden.get(x.habitacion_id, 0)))
    revisadas = s.db.execute(select(Revision, Servicio).join(Servicio, Servicio.id == Revision.servicio_id).where(
        Servicio.tenant_id == s.tid, Servicio.hotel_id == ctx["hotel"].id, Servicio.fecha == ctx["fecha"]).order_by(Revision.creado.desc())).all()
    habs = {h.id: h for h in p.habitaciones}
    return plantillas.respuesta(request, "pisos/revision.html", {**ctx, "servicios": servs, "habs": habs, "nombres": _nombres(s),
                                                                "revisadas": revisadas, "todas": bool(todas)})


@router.get("/revision/{sid}", response_class=HTMLResponse)
def revisar_form(sid: str, request: Request, s: Sesion = Depends(gobernanza)):
    x = _servicio(s, sid)
    lista = ajuste(s.tenant, "lista_cliente" if x.tipo == "cliente" else "lista_salida")
    return plantillas.respuesta(request, "pisos/revisar.html", {"x": x, "h": s.db.get(Habitacion, x.habitacion_id), "lista": lista,
                                                               "nombres": _nombres(s)})


@router.post("/revision/{sid}")
async def revisar_guardar(sid: str, request: Request, s: Sesion = Depends(gobernanza)):
    x = _servicio(s, sid)
    f = await request.form()
    lista = ajuste(s.tenant, "lista_cliente" if x.tipo == "cliente" else "lista_salida")
    marcados = set(f.getlist("ok"))
    fallos = [punto for i, punto in enumerate(lista) if str(i) not in marcados]
    correcta = str(f.get("resultado")) == "correcta"
    try:
        psvc.revisar(s.db, s.tenant, x, s.usuario, correcta, [] if correcta else fallos, str(f.get("nota", "")))
    except psvc.ErrorPisos as e:
        return redirigir(f"/revision/{x.id}", request, ("aviso", str(e)))
    auditar(s, "revision", "servicio", x.id, resultado="correcta" if correcta else "repasar")
    s.db.commit()
    h = s.db.get(Habitacion, x.habitacion_id)
    return redirigir(f"/revision?hotel={x.hotel_id}&fecha={x.fecha.isoformat()}", request,
                     ("ok", f"{h.numero}: {'revisada y lista' if correcta else 'devuelta para repasar'}"))


# ---- Recepción ---------------------------------------------------------------------------------------------------

@router.get("/recepcion", response_class=HTMLResponse)
def ver_recepcion(request: Request, hotel: str = "", fecha: str = "", s: Sesion = Depends(recepcion)):
    ctx = _base(s, hotel, fecha)
    p = psvc.plano(s.db, s.tid, ctx["hotel"])
    servs = {x.habitacion_id: x for x in psvc.servicios_dia(s.db, s.tid, ctx["hotel"].id, ctx["fecha"])}
    salidas = [(h, servs[h.id]) for h in p.habitaciones if h.id in servs and servs[h.id].tipo in psvc.TIPOS_CON_SALIDA]
    llegadas = [(h, servs[h.id]) for h in p.habitaciones if h.id in servs and servs[h.id].tipo in ("llegada", "salida_entrada")]
    llegadas.sort(key=lambda t: (t[1].hora_llegada or "99", psvc.clave_numero(t[0].numero)))
    listas = [h for h in p.habitaciones if h.ocupacion == "vacia" and h.limpieza == "revisada" and not h.bloqueo]
    return plantillas.respuesta(request, "pisos/recepcion.html", {**ctx, "salidas": salidas, "llegadas": llegadas, "listas": listas,
                                                                 "habitaciones": p.habitaciones, "nombres": _nombres(s)})


@router.post("/recepcion/salida")
def recepcion_salida(request: Request, habitacion: str = Form(""), s: Sesion = Depends(recepcion)):
    h = _habitacion(s, habitacion)
    try:
        psvc.confirmar_salida(s.db, s.tenant, h, hoy_local(s.tenant), s.usuario)
    except psvc.ErrorPisos as e:
        return redirigir(volver(request, "/recepcion"), request, ("aviso", str(e)))
    auditar(s, "salida_confirmada", "habitacion", h.id)
    s.db.commit()
    return redirigir(volver(request, "/recepcion"), request, ("ok", f"Salida de la {h.numero} confirmada: pisos ya puede hacerla"))


@router.post("/recepcion/entrada")
def recepcion_entrada(request: Request, habitacion: str = Form(""), s: Sesion = Depends(recepcion)):
    h = _habitacion(s, habitacion)
    try:
        aviso = psvc.entrada_cliente(s.db, h, s.usuario)
    except psvc.ErrorPisos as e:
        return redirigir(volver(request, "/recepcion"), request, ("aviso", str(e)))
    auditar(s, "entrada_cliente", "habitacion", h.id)
    s.db.commit()
    return redirigir(volver(request, "/recepcion"), request, ("aviso", aviso) if aviso else ("ok", f"Cliente dentro de la {h.numero}"))


# ---- Ficha de habitación ------------------------------------------------------------------------------------------

@router.get("/habitaciones/{hid}", response_class=HTMLResponse)
def ficha(hid: str, request: Request, s: Sesion = Depends(requiere(*ROLES_GOBERNANZA, "recepcion", "mantenimiento"))):
    h = _habitacion(s, hid)
    historial = s.db.execute(select(Servicio).where(Servicio.tenant_id == s.tid, Servicio.habitacion_id == h.id)
                             .order_by(Servicio.fecha.desc()).limit(30)).scalars().all()
    incid = s.db.execute(select(Incidencia).where(Incidencia.tenant_id == s.tid, Incidencia.habitacion_id == h.id)
                         .order_by(Incidencia.creado.desc()).limit(20)).scalars().all()
    revs = dict(s.db.execute(select(Revision.servicio_id, Revision.resultado).where(
        Revision.servicio_id.in_([x.id for x in historial]))).all()) if historial else {}
    return plantillas.respuesta(request, "pisos/habitacion.html", {"h": h, "historial": historial, "incidencias": incid, "revs": revs,
                                                                  "nombres": _nombres(s)})


@router.post("/habitaciones/{hid}/estado")
def cambiar_estado(hid: str, request: Request, ocupacion: str = Form(""), limpieza: str = Form(""), bloqueo: str = Form(""),
                   motivo: str = Form(""), notas: str = Form(""), s: Sesion = Depends(gobernanza)):
    """Corrección manual del estado (lo que se ve en el pasillo manda). Fuera de orden por avería: desde Incidencias."""
    h = _habitacion(s, hid)
    if ocupacion not in OCUPACION or limpieza not in LIMPIEZA or bloqueo not in ("", "fuera_servicio", "fuera_orden"):
        raise HTTPException(400, "Estado no válido")
    if bloqueo and not motivo.strip():
        return redirigir(f"/habitaciones/{h.id}", request, ("aviso", "Indica el motivo del bloqueo"))
    antes = (h.ocupacion, h.limpieza, h.bloqueo)
    h.ocupacion, h.limpieza, h.bloqueo = ocupacion, limpieza, bloqueo
    h.bloqueo_motivo = motivo.strip()[:300] if bloqueo else ""
    h.notas = notas.strip()[:300]
    auditar(s, "habitacion_estado", "habitacion", h.id, antes="/".join(antes), despues=f"{ocupacion}/{limpieza}/{bloqueo}")
    s.db.commit()
    return redirigir(f"/habitaciones/{h.id}", request, ("ok", "Estado guardado"))
