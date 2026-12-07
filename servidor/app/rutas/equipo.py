"""Cambios de turno, plan de vacaciones e informe de carga de trabajo."""

from __future__ import annotations

import io
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select

from app.contexto import Sesion, requiere, sesion
from app.modelos import ESTADOS_PLAN, TIPOS_SERVICIO, Hotel, PlanVacaciones, TramoVacaciones, Usuario
from app.permisos import ROLES_CARGA
from app.seguridad.sesiones import verificar_csrf
from app.servicios import cuadrante as csvc, equipo as esvc
from app.servicios.comun import auditar
from app.web import hoy_local, plantillas, redirigir

router = APIRouter(dependencies=[Depends(verificar_csrf)])
ROLES_CUADRANTE = ("direccion", "gobernanta", "subgobernanta")


def _uuid(v) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except ValueError:
        raise HTTPException(404) from None


def _fecha(v) -> date | None:
    try:
        return date.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


# ---- Cambios de turno --------------------------------------------------------------------------------------------

@router.post("/intercambios")
async def intercambio_nuevo(request: Request, s: Sesion = Depends(sesion)):
    f = await request.form()
    fecha, vuelta = _fecha(f.get("fecha")), _fecha(f.get("fecha_vuelta"))
    if fecha is None:
        return redirigir("/ausencias", request, ("aviso", "Indica el día que quieres cambiar"))
    b = s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid, Usuario.id == _uuid(f.get("companera")))).scalar_one_or_none()
    if b is None:
        return redirigir("/ausencias", request, ("aviso", "Elige a una compañera"))
    try:
        x = esvc.pedir(s.db, s.tenant, s.usuario, b, fecha, vuelta, str(f.get("comentario", "")).strip(), hoy_local(s.tenant))
    except esvc.ErrorEquipo as e:
        return redirigir("/ausencias", request, ("aviso", str(e)))
    auditar(s, "intercambio_pedido", "intercambio", x.id)
    s.db.commit()
    return redirigir("/ausencias", request, ("ok", f"Propuesta enviada a {b.nombre}"))


@router.post("/intercambios/{iid}/{accion}")
async def intercambio_accion(iid: str, accion: str, request: Request, s: Sesion = Depends(sesion)):
    from app.modelos import Intercambio
    x = s.db.execute(select(Intercambio).where(Intercambio.tenant_id == s.tid, Intercambio.id == _uuid(iid))).scalar_one_or_none()
    if x is None:
        raise HTTPException(404)
    if accion in ("aprobar", "denegar"):
        a = s.db.get(Usuario, x.solicitante_id)
        puede = s.rol == "direccion" or (s.rol in ROLES_CUADRANTE and csvc.departamento_de(a.rol) == "pisos")
        if not puede:
            raise HTTPException(403, "No puedes resolver este cambio")
    f = await request.form()
    try:
        esvc.responder(s.db, s.tenant, x, s.usuario, accion, str(f.get("respuesta", "")), hoy_local(s.tenant))
    except esvc.ErrorEquipo as e:
        return redirigir("/ausencias", request, ("aviso", str(e)))
    auditar(s, "intercambio_" + accion, "intercambio", x.id)
    s.db.commit()
    textos = {"aceptar": "Aceptado: falta que lo apruebe gobernanza", "rechazar": "Propuesta rechazada", "aprobar": "Cambio aprobado y puesto en el cuadrante",
              "denegar": "Cambio denegado", "anular": "Propuesta anulada"}
    return redirigir("/ausencias", request, ("ok", textos.get(accion, "Hecho")))


# ---- Plan de vacaciones ------------------------------------------------------------------------------------------

def _deptos(s: Sesion) -> dict:
    if s.rol == "direccion":
        return {k: v[0] for k, v in csvc.DEPARTAMENTOS.items()}
    if s.rol in ROLES_CUADRANTE:
        return {"pisos": csvc.DEPARTAMENTOS["pisos"][0]}
    d = csvc.departamento_de(s.rol)
    return {d: csvc.DEPARTAMENTOS[d][0]}


@router.get("/vacaciones", response_class=HTMLResponse)
def vacaciones(request: Request, anio: int = 0, depto: str = "", hotel: str = "", s: Sesion = Depends(sesion)):
    hoy = hoy_local(s.tenant)
    anio = anio or (hoy.year + 1 if hoy.month >= 10 else hoy.year)
    deptos = _deptos(s)
    depto = depto if depto in deptos else next(iter(deptos))
    h = s.hotel(hotel) if s.rol in ROLES_CUADRANTE else csvc.hotel_de(s.db, s.tenant, s.usuario)
    if h is None:
        raise HTTPException(404, "No hay hotel")
    gestiona = s.rol in ROLES_CUADRANTE and depto in _deptos(s)
    plan = esvc.plan_de(s.db, s.tenant, h, depto, anio)
    ctx = {"anio": anio, "depto": depto, "deptos": deptos, "hotel": h, "plan": plan, "gestiona": gestiona, "ESTADOS_PLAN": ESTADOS_PLAN,
           "max_pref": esvc.MAX_PREFERENCIAS, "hoy": hoy}
    if plan is not None:
        trs = esvc.tramos(s.db, plan)
        prefs = esvc.preferencias(s.db, plan)
        nombres = dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())
        ocupadas = {t.id: sum(1 for p in prefs if p.tramo_id == t.id and p.adjudicada) for t in trs}
        pedidas = {t.id: sum(1 for p in prefs if p.tramo_id == t.id) for t in trs}
        mias = [p for p in prefs if p.usuario_id == s.uid]
        gente = csvc.personas(s.db, s.tenant, h, depto)
        ctx |= {"tramos": trs, "tmap": {t.id: t for t in trs}, "prefs": prefs, "mias": {p.orden: p.tramo_id for p in mias},
                "mi_adjudicada": next((p for p in mias if p.adjudicada), None), "ocupadas": ocupadas, "pedidas": pedidas,
                "nombres": nombres, "gente": gente, "con_prefs": {p.usuario_id for p in prefs},
                "orden": [uuid.UUID(u) for u in (plan.orden or [])], "adjudicadas": {p.usuario_id: p.tramo_id for p in prefs if p.adjudicada},
                "participa": any(u.id == s.uid for u in gente)}
    return plantillas.respuesta(request, "equipo/vacaciones.html", ctx)


def _plan(s: Sesion, pid) -> PlanVacaciones:
    p = s.db.execute(select(PlanVacaciones).where(PlanVacaciones.tenant_id == s.tid, PlanVacaciones.id == _uuid(pid))).scalar_one_or_none()
    if p is None:
        raise HTTPException(404)
    return p


def _url(p: PlanVacaciones) -> str:
    return f"/vacaciones?anio={p.anio}&depto={p.departamento}&hotel={p.hotel_id}"


@router.post("/vacaciones/plan")
async def plan_crear(request: Request, s: Sesion = Depends(requiere(*ROLES_CUADRANTE))):
    f = await request.form()
    h = s.hotel(str(f.get("hotel", "")))
    depto = str(f.get("depto", ""))
    if depto not in _deptos(s):
        raise HTTPException(403)
    try:
        anio = int(str(f.get("anio")))
    except ValueError:
        raise HTTPException(400) from None
    p = esvc.plan_de(s.db, s.tenant, h, depto, anio, crear=True)
    s.db.commit()
    return redirigir(_url(p), request, ("ok", f"Plan de vacaciones {anio} creado: añade los tramos y sus plazas"))


@router.post("/vacaciones/{pid}/{accion}")
async def plan_accion(pid: str, accion: str, request: Request, s: Sesion = Depends(sesion)):
    p = _plan(s, pid)
    f = await request.form()
    hoy = hoy_local(s.tenant)
    try:
        if accion == "preferencias":
            persona_ok = any(u.id == s.uid for u in csvc.personas(s.db, s.tenant, s.db.get(Hotel, p.hotel_id), p.departamento))
            if not persona_ok:
                raise HTTPException(403, "Este plan no es de tu departamento")
            elegidos = [_uuid(f.get(f"pref{i}")) for i in range(1, esvc.MAX_PREFERENCIAS + 1) if f.get(f"pref{i}")]
            esvc.elegir(s.db, s.tenant, p, s.usuario, elegidos)
            texto = "Preferencias guardadas"
        else:
            if s.rol not in ROLES_CUADRANTE or p.departamento not in _deptos(s):
                raise HTTPException(403)
            if accion == "tramo":
                desde, hasta = _fecha(f.get("desde")), _fecha(f.get("hasta"))
                if not desde or not hasta:
                    raise esvc.ErrorEquipo("Indica las fechas del tramo")
                esvc.anadir_tramo(s.db, s.tenant, p, desde, hasta, int(str(f.get("plazas") or 1)))
                texto = "Tramo añadido"
            elif accion == "quitar-tramo":
                t = s.db.execute(select(TramoVacaciones).where(TramoVacaciones.plan_id == p.id, TramoVacaciones.id == _uuid(f.get("tramo")))).scalar_one_or_none()
                if t is None or p.estado not in ("borrador", "abierto"):
                    raise esvc.ErrorEquipo("No se puede quitar")
                s.db.delete(t)
                texto = "Tramo quitado"
            elif accion == "abrir":
                if p.estado != "borrador" or not esvc.tramos(s.db, p):
                    raise esvc.ErrorEquipo("Añade al menos un tramo antes de abrirlo")
                p.estado = "abierto"
                from app.servicios.comun import notificar_varios
                h = s.db.get(Hotel, p.hotel_id)
                notificar_varios(s.db, s.tenant, csvc.personas(s.db, s.tenant, h, p.departamento), f"Elige tus vacaciones de {p.anio}",
                                 f"Marca hasta {esvc.MAX_PREFERENCIAS} tramos por orden de preferencia", "/vacaciones", excepto=s.uid)
                texto = "Plan abierto: cada persona ya puede elegir"
            elif accion == "sortear":
                r = esvc.sortear(s.db, s.tenant, p, s.usuario)
                texto = f"Sorteo hecho entre {r['personas']} personas" + (f": {r['sin_plaza']} sin plaza en sus tramos" if r["sin_plaza"] else "")
            elif accion == "aplicar":
                n = esvc.aplicar_plan(s.db, s.tenant, p, s.usuario, hoy)
                texto = f"{n} vacaciones puestas en el cuadrante"
            else:
                raise HTTPException(404)
    except (esvc.ErrorEquipo, ValueError) as e:
        return redirigir(_url(p), request, ("aviso", str(e)))
    auditar(s, "vacaciones_" + accion, "plan", p.id)
    s.db.commit()
    return redirigir(_url(p), request, ("ok", texto))


# ---- Informe de carga --------------------------------------------------------------------------------------------

def _periodo(s: Sesion, trimestre: str, desde: str, hasta: str) -> tuple[date, date, str]:
    d, h = _fecha(desde), _fecha(hasta)
    if d and h and d <= h and (h - d).days <= 400:
        return d, h, ""
    hoy = hoy_local(s.tenant)
    try:
        a, t = (int(x) for x in trimestre.split("-T"))
        if not 1 <= t <= 4:
            raise ValueError
    except ValueError:
        # Por defecto, el último trimestre terminado (el que se analiza en el Comité).
        t_actual = (hoy.month - 1) // 3 + 1
        a, t = (hoy.year, t_actual - 1) if t_actual > 1 else (hoy.year - 1, 4)
    d, h = esvc.trimestre(a, t)
    return d, h, f"{a}-T{t}"


@router.get("/informes/carga", response_class=HTMLResponse)
def carga(request: Request, trimestre: str = "", desde: str = "", hasta: str = "", hotel: str = "", s: Sesion = Depends(requiere(*ROLES_CARGA))):
    h = s.hotel(hotel)
    d, hh, clave = _periodo(s, trimestre, desde, hasta)
    hoy = hoy_local(s.tenant)
    opciones = []
    a, t = hoy.year, (hoy.month - 1) // 3 + 1
    for _ in range(8):
        opciones.append((f"{a}-T{t}", f"{t}.º trimestre de {a}"))
        a, t = (a, t - 1) if t > 1 else (a - 1, 4)
    datos = esvc.informe_carga(s.db, s.tenant, h, d, hh)
    return plantillas.respuesta(request, "equipo/carga.html", {**datos, "hotel": h, "hoteles": s.hoteles(), "clave": clave, "opciones": opciones,
                                                               "TIPOS_SERVICIO": TIPOS_SERVICIO})


@router.get("/informes/carga.xlsx")
def carga_excel(trimestre: str = "", desde: str = "", hasta: str = "", hotel: str = "", s: Sesion = Depends(requiere(*ROLES_CARGA))):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    h = s.hotel(hotel)
    d, hh, _clave = _periodo(s, trimestre, desde, hasta)
    datos = esvc.informe_carga(s.db, s.tenant, h, d, hh)
    wb = Workbook()
    ws = wb.active
    ws.title = "Carga por persona"
    ws.append([f"Carga de trabajo de pisos · {h.nombre} · del {d:%d/%m/%Y} al {hh:%d/%m/%Y}"])
    ws["A1"].font = Font(bold=True, size=13)
    tipos = list(TIPOS_SERVICIO)
    ws.append(["Persona", "Días", "Habitaciones", "Media por día", "Máximo en un día"] + [TIPOS_SERVICIO[t] for t in tipos] +
              ["Minutos de referencia por día", "Días por encima de la jornada", "Días por encima del tope", "Veces que pidió más tiempo"])
    for c in ws[2]:
        c.font = Font(bold=True)
    for f in datos["filas"]:
        ws.append([f["nombre"], f["dias"], f["habitaciones"], f["media"], f["maximo"]] + [f["por_tipo"].get(t, 0) for t in tipos] +
                  [f["minutos_media"], f["dias_sobre_jornada"], f["dias_sobre_tope"], f["extra_pedido"]])
    m = wb.create_sheet("Medición de tiempos")
    m.append(["Tipo de servicio", "Tipo de habitación", "Mediciones", "Mediana (min)", "75 % por debajo de (min)", "Referencia actual (min)"])
    for c in m[1]:
        c.font = Font(bold=True)
    for x in datos["medicion"]:
        m.append([x["tipo"], x["tipo_hab"], x["n"], x.get("mediana", "pocas mediciones"), x.get("p75", ""), x.get("referencia", "")])
    for hoja in (ws, m):
        hoja.column_dimensions["A"].width = 28
    buf = io.BytesIO()
    wb.save(buf)
    auditar(s, "informe_carga_exportado", "hotel", h.id, desde=str(d), hasta=str(hh))
    s.db.commit()
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="carga-pisos-{d}-{hh}.xlsx"', "Cache-Control": "no-store"})
