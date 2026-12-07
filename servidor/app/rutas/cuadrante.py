"""Cuadrante del equipo y de cada persona, configuración (turnos, cobertura, festivos), solicitudes de ausencia e Inicio."""

from __future__ import annotations

import io
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import delete, select

from app.ajustes_empresa import ajuste
from app.contexto import Sesion, requiere, sesion
from app.modelos import (
    CODIGOS_DIA, ESTADOS_SOLICITUD, TIPOS_DIA, TIPOS_SOLICITUD, CambioCuadrante, Cobertura, Festivo, SolicitudAusencia, Turno, Usuario,
)
from app.permisos import NOMBRES_ROL
from app.seguridad.sesiones import verificar_csrf
from app.servicios import cuadrante as csvc
from app.servicios.comun import auditar
from app.web import hoy_local, plantillas, redirigir, volver

router = APIRouter(dependencies=[Depends(verificar_csrf)])
ROLES_CUADRANTE = ("direccion", "gobernanta", "subgobernanta")
gestion = requiere(*ROLES_CUADRANTE)
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
# Festivos nacionales de fecha fija (se añaden con un botón; los de Semana Santa, autonómicos y locales, a mano).
NACIONALES_FIJOS = [(1, 1, "Año Nuevo"), (1, 6, "Epifanía del Señor"), (5, 1, "Fiesta del Trabajo"), (8, 15, "Asunción de la Virgen"),
                    (10, 12, "Fiesta Nacional de España"), (11, 1, "Todos los Santos"), (12, 6, "Día de la Constitución"),
                    (12, 8, "Inmaculada Concepción"), (12, 25, "Natividad del Señor")]


def _uuid(v) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except ValueError:
        raise HTTPException(404) from None


def _deptos(s: Sesion) -> dict:
    """Departamentos cuyo cuadrante gestiona: dirección todos; gobernanza, pisos."""
    if s.rol == "direccion":
        return {k: v[0] for k, v in csvc.DEPARTAMENTOS.items()}
    return {"pisos": csvc.DEPARTAMENTOS["pisos"][0]}


def _depto(s: Sesion, valor: str) -> str:
    d = _deptos(s)
    return valor if valor in d else next(iter(d))


def _mes(s: Sesion, valor: str) -> tuple[date, date]:
    try:
        a, m = (int(x) for x in valor.split("-")[:2])
        if 2000 <= a <= 2100 and 1 <= m <= 12:
            return csvc.mes(a, m)
    except ValueError:
        pass
    hoy = hoy_local(s.tenant)
    # Por defecto, el mes que viene a partir del día 20 (es cuando se prepara).
    sig = (hoy.replace(day=28) + timedelta(days=4)).replace(day=1)
    return csvc.mes(sig.year, sig.month) if hoy.day >= 20 else csvc.mes(hoy.year, hoy.month)


def _nombre_mes(d: date) -> str:
    return f"{MESES[d.month - 1].capitalize()} {d.year}"


def _persona(s: Sesion, uid) -> Usuario:
    u = s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid, Usuario.id == _uuid(uid))).scalar_one_or_none()
    if u is None:
        raise HTTPException(404, "Persona no encontrada")
    return u


# ---- Cuadrante del equipo --------------------------------------------------------------------------------------

@router.get("/cuadrante", response_class=HTMLResponse)
def ver(request: Request, hotel: str = "", mes: str = "", depto: str = "", s: Sesion = Depends(gestion)):
    h = s.hotel(hotel)
    depto = _depto(s, depto)
    desde, hasta = _mes(s, mes)
    gente = csvc.personas(s.db, s.tenant, h, depto)
    turnos = csvc.turnos_de(s.db, s.tenant)
    tmap = {t.id: t for t in csvc.turnos_de(s.db, s.tenant, solo_activos=False)}
    celdas = csvc.dias(s.db, s.tid, [u.id for u in gente], desde, hasta)
    fest = csvc.festivos(s.db, s.tid, h.id, desde, hasta)
    cob = csvc.coberturas(s.db, s.tid, h.id)
    dias = csvc.rango(desde, hasta)
    # Pie: personas por turno y día frente al mínimo de cobertura.
    pie = []
    for t in turnos:
        fila = []
        for d in dias:
            hay = sum(1 for u in gente if (x := celdas.get((u.id, d))) is not None and x.tipo == "turno" and x.turno_id == t.id)
            minimo = sum(v for (rol, tid, ds), v in cob.items() if tid == t.id and ds == d.weekday() and rol in csvc.DEPARTAMENTOS[depto][1])
            fila.append((hay, minimo))
        pie.append((t, fila))
    s.db.commit()  # los turnos iniciales, si se acaban de crear
    pub = csvc.publicado(s.db, s.tid, h.id, depto, desde)
    avisos = csvc.comprobar(s.db, s.tenant, h, depto, desde, hasta)
    anterior = (desde - timedelta(days=1)).strftime("%Y-%m")
    siguiente = (hasta + timedelta(days=1)).strftime("%Y-%m")
    return plantillas.respuesta(request, "cuadrante/equipo.html", {
        "hotel": h, "hoteles": s.hoteles(), "depto": depto, "deptos": _deptos(s), "desde": desde, "hasta": hasta, "dias": dias,
        "nombre_mes": _nombre_mes(desde), "mes": desde.strftime("%Y-%m"), "anterior": anterior, "siguiente": siguiente, "gente": gente,
        "turnos": turnos, "tmap": tmap, "celdas": celdas, "fest": fest, "pie": pie, "pub": pub, "avisos": avisos,
        "graves": sum(1 for a in avisos if a.grave), "resumen": {u.id: csvc.resumen_persona(s.db, s.tenant, u, desde, hasta, fest) for u in gente},
        "hoy": hoy_local(s.tenant), "CODIGOS_DIA": CODIGOS_DIA, "TIPOS_DIA": TIPOS_DIA, "NOMBRES_DIA": csvc.NOMBRES_DIA,
        "antelacion": int(ajuste(s.tenant, "dias_antelacion_cuadrante")), "sin_cobertura": not cob})


@router.post("/cuadrante/celda")
async def celda(request: Request, s: Sesion = Depends(gestion)):
    f = await request.form()
    h = s.hotel(str(f.get("hotel", "")))
    persona = _persona(s, f.get("persona"))
    if csvc.departamento_de(persona.rol) not in _deptos(s):
        raise HTTPException(403, "No gestionas el cuadrante de esta persona")
    try:
        fecha = date.fromisoformat(str(f.get("fecha", "")))
        cambio = csvc.poner(s.db, s.tenant, h, persona, fecha, str(f.get("valor", "")), s.usuario, str(f.get("motivo", "")), hoy_local(s.tenant))
    except (ValueError, csvc.ErrorCuadrante) as e:
        return redirigir(volver(request, "/cuadrante"), request, ("aviso", str(e)))
    auditar(s, "cuadrante_celda", "usuario", persona.id, fecha=str(fecha), valor=str(f.get("valor", "")))
    s.db.commit()
    return redirigir(volver(request, "/cuadrante"), request, ("ok", "Cambio publicado y comunicado a " + persona.nombre) if cambio else None)


@router.post("/cuadrante/optimizar")
async def optimizar(request: Request, s: Sesion = Depends(gestion)):
    f = await request.form()
    h = s.hotel(str(f.get("hotel", "")))
    depto = _depto(s, str(f.get("depto", "")))
    desde, hasta = _mes(s, str(f.get("mes", "")))
    url = f"/cuadrante?hotel={h.id}&mes={desde:%Y-%m}&depto={depto}"
    hoy = hoy_local(s.tenant)
    if hasta < hoy:
        return redirigir(url, request, ("aviso", "Ese mes ya ha pasado"))
    desde = max(desde, hoy)
    try:
        r = csvc.optimizar(s.db, s.tenant, h, depto, desde, hasta, respetar_manual=bool(f.get("respetar")))
    except csvc.ErrorCuadrante as e:
        return redirigir(url, request, ("aviso", str(e)))
    # Días ya publicados que el optimizador haya movido: se dejan como estaban (solo cambia lo no publicado).
    auditar(s, "cuadrante_optimizado", "hotel", h.id, desde=str(desde), hasta=str(hasta), cambiadas=r.cambiadas, estado=r.estado)
    s.db.commit()
    texto = f"Cuadrante calculado ({r.estado}, {r.segundos} s): {r.cambiadas} días puestos."
    if r.deseos[1]:
        texto += f" Deseos de librar cumplidos: {r.deseos[0]} de {r.deseos[1]}."
    if r.faltas:
        return redirigir(url, request, ("aviso", texto + " Falta personal: " + "; ".join(r.faltas[:6]) + (" …" if len(r.faltas) > 6 else "")))
    return redirigir(url, request, ("ok", texto + " Cumple la cobertura mínima."))


@router.post("/cuadrante/publicar")
async def publicar(request: Request, s: Sesion = Depends(gestion)):
    f = await request.form()
    h = s.hotel(str(f.get("hotel", "")))
    depto = _depto(s, str(f.get("depto", "")))
    desde, hasta = _mes(s, str(f.get("mes", "")))
    url = f"/cuadrante?hotel={h.id}&mes={desde:%Y-%m}&depto={depto}"
    hoy = hoy_local(s.tenant)
    try:
        p = csvc.publicar(s.db, s.tenant, h, depto, max(desde, hoy), hasta, s.usuario, hoy)
    except csvc.ErrorCuadrante as e:
        return redirigir(url, request, ("aviso", str(e)))
    auditar(s, "cuadrante_publicado", "hotel", h.id, desde=str(p.desde), hasta=str(p.hasta), antelacion=p.antelacion_dias)
    s.db.commit()
    minimo = int(ajuste(s.tenant, "dias_antelacion_cuadrante"))
    if p.antelacion_dias < minimo:
        return redirigir(url, request, ("aviso", f"Publicado con {max(p.antelacion_dias, 0)} días de antelación: tu convenio pide {minimo}"))
    return redirigir(url, request, ("ok", f"Publicado con {p.antelacion_dias} días de antelación. Cada persona tiene un aviso."))


@router.get("/cuadrante/excel")
def excel(hotel: str = "", mes: str = "", depto: str = "", s: Sesion = Depends(gestion)):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    h = s.hotel(hotel)
    depto = _depto(s, depto)
    desde, hasta = _mes(s, mes)
    gente = csvc.personas(s.db, s.tenant, h, depto)
    tmap = {t.id: t for t in csvc.turnos_de(s.db, s.tenant, solo_activos=False)}
    celdas = csvc.dias(s.db, s.tid, [u.id for u in gente], desde, hasta)
    fest = csvc.festivos(s.db, s.tid, h.id, desde, hasta)
    dias = csvc.rango(desde, hasta)
    wb = Workbook()
    ws = wb.active
    ws.title = _nombre_mes(desde)
    ws.append([f"Cuadrante {csvc.DEPARTAMENTOS[depto][0]} · {h.nombre} · {_nombre_mes(desde)}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Persona", "Puesto"] + [f"{csvc.NOMBRES_DIA[d.weekday()][:2]} {d.day}" for d in dias] + ["Horas", "Libres"])
    gris = PatternFill("solid", fgColor="EEEEEE")
    for c in ws[2]:
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal="center")
    for u in gente:
        fila = [u.nombre, NOMBRES_ROL.get(u.rol, u.rol)] + [csvc.etiqueta(celdas.get((u.id, d)), tmap) for d in dias]
        r = csvc.resumen_persona(s.db, s.tenant, u, desde, hasta, fest)
        ws.append(fila + [round(r["horas"], 1), r["libres"]])
    for i, d in enumerate(dias, start=3):
        if d.weekday() >= 5 or d in fest:
            for fila in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=i, max_col=i):
                fila[0].fill = gris
    ws.append([])
    ws.append(["Leyenda: " + ", ".join(f"{t.codigo} = {t.nombre} {t.inicio}-{t.fin}" + (f" y {t.inicio2}-{t.fin2}" if t.inicio2 else "")
                                       for t in tmap.values() if t.activo) + "; " + ", ".join(f"{v} = {TIPOS_DIA[k]}" for k, v in CODIGOS_DIA.items())])
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="cuadrante-{depto}-{desde:%Y-%m}.xlsx"', "Cache-Control": "no-store"})


# ---- Cuadrante de una persona ------------------------------------------------------------------------------------

def _calendario(s: Sesion, persona: Usuario, desde: date, hasta: date) -> dict:
    h = csvc.hotel_de(s.db, s.tenant, persona)
    tmap = {t.id: t for t in csvc.turnos_de(s.db, s.tenant, solo_activos=False)}
    celdas = csvc.dias(s.db, s.tid, [persona.id], desde, hasta)
    fest = csvc.festivos(s.db, s.tid, h.id, desde, hasta) if h else {}
    # Semanas completas de lunes a domingo para dibujar el mes.
    ini = desde - timedelta(days=desde.weekday())
    fin = hasta + timedelta(days=6 - hasta.weekday())
    semanas = [csvc.rango(ini + timedelta(days=7 * i), ini + timedelta(days=7 * i + 6)) for i in range(((fin - ini).days + 1) // 7)]
    cambios = s.db.execute(select(CambioCuadrante).where(CambioCuadrante.tenant_id == s.tid, CambioCuadrante.usuario_id == persona.id,
                                                         CambioCuadrante.fecha >= desde, CambioCuadrante.fecha <= hasta)
                           .order_by(CambioCuadrante.creado.desc())).scalars().all()
    publicado_hasta = None
    if h:
        p = csvc.publicado(s.db, s.tid, h.id, csvc.departamento_de(persona.rol), desde) or csvc.publicado(s.db, s.tid, h.id, csvc.departamento_de(persona.rol), hasta)
        publicado_hasta = p.hasta if p else None
    return {"persona": persona, "semanas": semanas, "celdas": {d: x for (_u, d), x in celdas.items()}, "tmap": tmap, "fest": fest,
            "desde": desde, "hasta": hasta, "nombre_mes": _nombre_mes(desde), "mes": desde.strftime("%Y-%m"),
            "anterior": (desde - timedelta(days=1)).strftime("%Y-%m"), "siguiente": (hasta + timedelta(days=1)).strftime("%Y-%m"),
            "resumen": csvc.resumen_persona(s.db, s.tenant, persona, desde, hasta, fest), "cambios": cambios, "hoy": hoy_local(s.tenant),
            "CODIGOS_DIA": CODIGOS_DIA, "TIPOS_DIA": TIPOS_DIA, "NOMBRES_DIA": csvc.NOMBRES_DIA, "publicado_hasta": publicado_hasta}


@router.get("/cuadrante/mio", response_class=HTMLResponse)
def mio(request: Request, mes: str = "", s: Sesion = Depends(sesion)):
    try:
        a, m = (int(x) for x in mes.split("-")[:2])
        desde, hasta = csvc.mes(a, m)
    except ValueError:
        hoy = hoy_local(s.tenant)
        desde, hasta = csvc.mes(hoy.year, hoy.month)
    ctx = _calendario(s, s.usuario, desde, hasta)
    # La persona solo ve lo publicado (lo que aún se está preparando puede cambiar).
    if ctx["publicado_hasta"] is None:
        ctx["celdas"] = {d: x for d, x in ctx["celdas"].items() if x.tipo in csvc.AUSENCIAS}
    else:
        ctx["celdas"] = {d: x for d, x in ctx["celdas"].items() if d <= ctx["publicado_hasta"] or x.tipo in csvc.AUSENCIAS}
    return plantillas.respuesta(request, "cuadrante/persona.html", ctx | {"propio": True})


@router.get("/cuadrante/persona/{uid}", response_class=HTMLResponse)
def de_persona(uid: str, request: Request, mes: str = "", s: Sesion = Depends(gestion)):
    persona = _persona(s, uid)
    if csvc.departamento_de(persona.rol) not in _deptos(s):
        raise HTTPException(403, "No gestionas el cuadrante de esta persona")
    try:
        a, m = (int(x) for x in mes.split("-")[:2])
        desde, hasta = csvc.mes(a, m)
    except ValueError:
        desde, hasta = _mes(s, "")
    return plantillas.respuesta(request, "cuadrante/persona.html", _calendario(s, persona, desde, hasta) | {"propio": False})


# ---- Configuración: turnos, cobertura y festivos ------------------------------------------------------------------

@router.get("/cuadrante/configuracion", response_class=HTMLResponse)
def configuracion(request: Request, hotel: str = "", depto: str = "", anio: int = 0, s: Sesion = Depends(gestion)):
    h = s.hotel(hotel)
    depto = _depto(s, depto)
    turnos = csvc.turnos_de(s.db, s.tenant, solo_activos=False)
    s.db.commit()
    cob = {(c.rol, c.turno_id, c.dia_semana): c.minimo for c in s.db.execute(select(Cobertura).where(
        Cobertura.tenant_id == s.tid, Cobertura.hotel_id == h.id)).scalars()}
    anio = anio or hoy_local(s.tenant).year
    fest = s.db.execute(select(Festivo).where(Festivo.tenant_id == s.tid, Festivo.hotel_id == h.id, Festivo.fecha >= date(anio, 1, 1),
                                              Festivo.fecha <= date(anio, 12, 31)).order_by(Festivo.fecha)).scalars().all()
    return plantillas.respuesta(request, "cuadrante/configuracion.html", {
        "hotel": h, "hoteles": s.hoteles(), "depto": depto, "deptos": _deptos(s), "turnos": turnos, "cob": cob, "fest": fest, "anio": anio,
        "roles": csvc.DEPARTAMENTOS[depto][1], "NOMBRES_DIA": csvc.NOMBRES_DIA, "colores": csvc.COLORES, "minutos": csvc.minutos})


@router.post("/cuadrante/turnos")
async def turno_guardar(request: Request, s: Sesion = Depends(gestion)):
    f = await request.form()
    datos = {k: str(f.get(k, "")).strip() for k in ("codigo", "nombre", "inicio", "fin", "inicio2", "fin2", "color")}
    datos["codigo"] = datos["codigo"].upper()
    if problema := csvc.validar_turno(datos["codigo"], datos["nombre"], datos["inicio"], datos["fin"], datos["inicio2"], datos["fin2"]):
        return redirigir(volver(request, "/cuadrante/configuracion"), request, ("aviso", problema))
    t = None
    if f.get("id"):
        t = s.db.execute(select(Turno).where(Turno.tenant_id == s.tid, Turno.id == _uuid(f.get("id")))).scalar_one_or_none()
        if t is None:
            raise HTTPException(404)
    otro = s.db.execute(select(Turno).where(Turno.tenant_id == s.tid, Turno.codigo == datos["codigo"])).scalar_one_or_none()
    if otro is not None and (t is None or otro.id != t.id):
        return redirigir(volver(request, "/cuadrante/configuracion"), request, ("aviso", f"Ya hay un turno con el código {datos['codigo']}"))
    if t is None:
        t = Turno(tenant_id=s.tid, orden=99)
        s.db.add(t)
    t.codigo, t.nombre, t.inicio, t.fin = datos["codigo"], datos["nombre"][:40], datos["inicio"], datos["fin"]
    t.inicio2, t.fin2 = datos["inicio2"], datos["fin2"]
    t.color = datos["color"] if datos["color"] in csvc.COLORES else "azul"
    t.activo = bool(f.get("activo")) or not f.get("id")
    s.db.commit()
    return redirigir(volver(request, "/cuadrante/configuracion"), request, ("ok", f"Turno {t.codigo} guardado"))


@router.post("/cuadrante/cobertura")
async def cobertura_guardar(request: Request, s: Sesion = Depends(gestion)):
    f = await request.form()
    h = s.hotel(str(f.get("hotel", "")))
    depto = _depto(s, str(f.get("depto", "")))
    turnos = {t.id: t for t in csvc.turnos_de(s.db, s.tenant, solo_activos=False)}
    roles = csvc.DEPARTAMENTOS[depto][1]
    s.db.execute(delete(Cobertura).where(Cobertura.tenant_id == s.tid, Cobertura.hotel_id == h.id, Cobertura.rol.in_(roles)))
    for clave, valor in f.multi_items():
        if not clave.startswith("c|"):
            continue
        _c, rol, tid, ds = clave.split("|")
        try:
            n = max(0, min(50, int(str(valor) or 0)))
            tid_u, ds_i = uuid.UUID(tid), int(ds)
        except ValueError:
            continue
        if n and rol in roles and tid_u in turnos and 0 <= ds_i <= 6:
            s.db.add(Cobertura(tenant_id=s.tid, hotel_id=h.id, rol=rol, turno_id=tid_u, dia_semana=ds_i, minimo=n))
    auditar(s, "cobertura_guardada", "hotel", h.id, depto=depto)
    s.db.commit()
    return redirigir(f"/cuadrante/configuracion?hotel={h.id}&depto={depto}", request, ("ok", "Cobertura mínima guardada"))


@router.post("/cuadrante/festivos")
async def festivo_nuevo(request: Request, s: Sesion = Depends(gestion)):
    f = await request.form()
    h = s.hotel(str(f.get("hotel", "")))
    url = f"/cuadrante/configuracion?hotel={h.id}"
    existentes = set(s.db.execute(select(Festivo.fecha).where(Festivo.tenant_id == s.tid, Festivo.hotel_id == h.id)).scalars())
    if f.get("nacionales"):
        try:
            anio = int(str(f.get("anio")))
        except ValueError:
            return redirigir(url, request, ("aviso", "Año no válido"))
        n = 0
        for mm, dd, nombre in NACIONALES_FIJOS:
            d = date(anio, mm, dd)
            if d not in existentes:
                s.db.add(Festivo(tenant_id=s.tid, hotel_id=h.id, fecha=d, nombre=nombre))
                n += 1
        s.db.commit()
        return redirigir(url + f"&anio={anio}", request, ("ok", f"{n} festivos nacionales de fecha fija añadidos. Añade a mano Semana Santa, los autonómicos y los locales."))
    try:
        d = date.fromisoformat(str(f.get("fecha", "")))
    except ValueError:
        return redirigir(url, request, ("aviso", "Indica la fecha"))
    nombre = str(f.get("nombre", "")).strip()[:80]
    if not nombre:
        return redirigir(url, request, ("aviso", "Escribe el nombre del festivo"))
    if d in existentes:
        return redirigir(url, request, ("aviso", "Ese día ya es festivo"))
    s.db.add(Festivo(tenant_id=s.tid, hotel_id=h.id, fecha=d, nombre=nombre))
    s.db.commit()
    return redirigir(url + f"&anio={d.year}", request, ("ok", f"Festivo añadido: {nombre}"))


@router.post("/cuadrante/festivos/{fid}/quitar")
def festivo_quitar(fid: str, request: Request, s: Sesion = Depends(gestion)):
    x = s.db.execute(select(Festivo).where(Festivo.tenant_id == s.tid, Festivo.id == _uuid(fid))).scalar_one_or_none()
    if x is None:
        raise HTTPException(404)
    s.db.delete(x)
    s.db.commit()
    return redirigir(volver(request, "/cuadrante/configuracion"), request, ("ok", "Festivo quitado"))


# ---- Solicitudes de ausencia ------------------------------------------------------------------------------------

def _resuelve(s: Sesion, persona: Usuario) -> bool:
    """Pisos: gobernanza; los demás departamentos: dirección. Nadie resuelve lo suyo."""
    if persona.id == s.uid:
        return False
    return s.rol == "direccion" or (s.rol in ROLES_CUADRANTE and csvc.departamento_de(persona.rol) == "pisos")


@router.get("/ausencias", response_class=HTMLResponse)
def ausencias(request: Request, s: Sesion = Depends(sesion)):
    mias = s.db.execute(select(SolicitudAusencia).where(SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.usuario_id == s.uid)
                        .order_by(SolicitudAusencia.creado.desc()).limit(50)).scalars().all()
    pendientes, recientes = [], []
    if s.rol in ROLES_CUADRANTE:
        todas = s.db.execute(select(SolicitudAusencia).where(SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.usuario_id != s.uid)
                             .order_by(SolicitudAusencia.desde).limit(300)).scalars().all()
        gente = {u.id: u for u in s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid)).scalars()}
        for x in todas:
            if not _resuelve(s, gente[x.usuario_id]):
                continue
            (pendientes if x.estado == "pendiente" else recientes).append(x)
        recientes = sorted(recientes, key=lambda x: x.revisado_en or x.creado, reverse=True)[:30]
    nombres = dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())
    from app.modelos import ESTADOS_INTERCAMBIO, Intercambio
    from app.servicios import equipo as esvc
    inter = s.db.execute(select(Intercambio).where(Intercambio.tenant_id == s.tid).order_by(Intercambio.creado.desc()).limit(200)).scalars().all()
    mios_i = [x for x in inter if s.uid in (x.solicitante_id, x.companera_id)][:30]
    aprobar_i = []
    if s.rol in ROLES_CUADRANTE:
        gente_i = {u.id: u for u in s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid)).scalars()}
        for x in inter:
            if x.estado == "aceptado" and s.uid not in (x.solicitante_id, x.companera_id) and _resuelve(s, gente_i[x.solicitante_id]):
                aprobar_i.append((x, esvc.problemas(s.db, s.tenant, x, s.usuario, hoy_local(s.tenant))))
    companeras = [u for u in csvc.personas(s.db, s.tenant, h, csvc.departamento_de(s.rol)) if u.id != s.uid] if (h := csvc.hotel_de(s.db, s.tenant, s.usuario)) else []
    return plantillas.respuesta(request, "cuadrante/ausencias.html", {
        "mios_i": mios_i, "aprobar_i": aprobar_i, "companeras": companeras, "ESTADOS_INTERCAMBIO": ESTADOS_INTERCAMBIO,
        "mias": mias, "pendientes": [(x, csvc.impacto(s.db, s.tenant, x)) for x in pendientes], "recientes": recientes, "nombres": nombres,
        "TIPOS_SOLICITUD": TIPOS_SOLICITUD, "ESTADOS_SOLICITUD": ESTADOS_SOLICITUD, "motivos": ajuste(s.tenant, "motivos_permiso"),
        "hoy": hoy_local(s.tenant)})


@router.post("/ausencias")
async def ausencia_nueva(request: Request, s: Sesion = Depends(sesion)):
    f = await request.form()
    def fecha(v):
        try:
            return date.fromisoformat(str(v)) if v else None
        except ValueError:
            return None
    try:
        x = csvc.pedir_ausencia(s.db, s.tenant, s.usuario, str(f.get("tipo", "")), fecha(f.get("desde")), fecha(f.get("hasta")),
                                str(f.get("motivo", "")), str(f.get("comentario", "")), hoy_local(s.tenant))
    except csvc.ErrorCuadrante as e:
        return redirigir("/ausencias", request, ("aviso", str(e)))
    auditar(s, "ausencia_pedida", "solicitud", x.id, tipo=x.tipo)
    s.db.commit()
    return redirigir("/ausencias", request, ("ok", "Solicitud enviada: te avisaremos cuando la resuelvan"))


@router.post("/ausencias/{sid}/{decision}")
async def ausencia_resolver(sid: str, decision: str, request: Request, s: Sesion = Depends(sesion)):
    x = s.db.execute(select(SolicitudAusencia).where(SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.id == _uuid(sid))).scalar_one_or_none()
    if x is None:
        raise HTTPException(404)
    f = await request.form()
    if decision == "anular":
        if x.usuario_id != s.uid or x.estado != "pendiente":
            raise HTTPException(403, "Solo puedes anular tus solicitudes pendientes")
        x.estado = "anulada"
        s.db.commit()
        return redirigir("/ausencias", request, ("ok", "Solicitud anulada"))
    if decision not in ("aprobar", "rechazar"):
        raise HTTPException(404)
    persona = s.db.get(Usuario, x.usuario_id)
    if not _resuelve(s, persona):
        raise HTTPException(403, "No puedes resolver esta solicitud")
    try:
        csvc.resolver(s.db, s.tenant, x, s.usuario, decision == "aprobar", str(f.get("respuesta", "")), hoy_local(s.tenant))
    except csvc.ErrorCuadrante as e:
        return redirigir("/ausencias", request, ("aviso", str(e)))
    auditar(s, "ausencia_" + ("aprobada" if decision == "aprobar" else "rechazada"), "solicitud", x.id)
    s.db.commit()
    texto = "aprobada y puesta en el cuadrante" if decision == "aprobar" and x.tipo != "librar" else ("aprobada" if decision == "aprobar" else "rechazada")
    return redirigir("/ausencias", request, ("ok", f"Solicitud de {persona.nombre} {texto}"))
