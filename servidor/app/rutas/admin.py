"""Administración de la empresa: personal, hoteles (plantas, secciones, tipos y habitaciones), ajustes y actividad."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select

from app.ajustes_empresa import POR_DEFECTO, ajuste
from app.contexto import Sesion, requiere
from app.modelos import ZONAS, Auditoria, Habitacion, Hotel, Planta, Seccion, TipoHabitacion, Usuario
from app.permisos import PUEDE_CREAR, ROLES_ADMIN, ROLES_CONFIG_HOTEL
from app.rutas.acceso import crear_token_acceso
from app.seguridad.sesiones import verificar_csrf
from app.servicios import pisos as psvc
from app.servicios.comun import auditar
from app.servicios.dominios import url_base
from app.web import plantillas, redirigir

router = APIRouter(dependencies=[Depends(verificar_csrf)])
gestor_personal = requiere(*PUEDE_CREAR)
config_hotel = requiere(*ROLES_CONFIG_HOTEL)
admin = requiere(*ROLES_ADMIN)
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_HABITACIONES_ALTA = 500


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _uuid(v) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(v)) if v else None
    except ValueError:
        raise HTTPException(404) from None


def _hotel(s: Sesion, hid) -> Hotel:
    h = s.db.execute(select(Hotel).where(Hotel.tenant_id == s.tid, Hotel.id == _uuid(hid))).scalar_one_or_none()
    if h is None:
        raise HTTPException(404, "Hotel no encontrado")
    return h


# ---- Personal -------------------------------------------------------------------------------------------------

@router.get("/admin/personal", response_class=HTMLResponse)
def personal(request: Request, s: Sesion = Depends(gestor_personal)):
    gente = s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid).order_by(Usuario.activo.desc(), Usuario.nombre)).scalars().all()
    hoteles = s.db.execute(select(Hotel).where(Hotel.tenant_id == s.tid).order_by(Hotel.nombre)).scalars().all()
    secciones = s.db.execute(select(Seccion).where(Seccion.tenant_id == s.tid).order_by(Seccion.orden, Seccion.nombre)).scalars().all()
    return plantillas.respuesta(request, "admin/personal.html", {"gente": gente, "hoteles": hoteles, "secciones": secciones,
                                                                "roles_alta": PUEDE_CREAR[s.rol], "nhoteles": {h.id: h.nombre for h in hoteles},
                                                                "nsecciones": {x.id: x.nombre for x in secciones}})


def _datos_persona(s: Sesion, f) -> dict:
    rol = str(f.get("rol", ""))
    if rol not in PUEDE_CREAR[s.rol]:
        raise HTTPException(403, "No puedes asignar ese puesto")
    hotel_id = _uuid(f.get("hotel"))
    if hotel_id and s.db.execute(select(Hotel.id).where(Hotel.tenant_id == s.tid, Hotel.id == hotel_id)).first() is None:
        raise HTTPException(404)
    seccion_id = _uuid(f.get("seccion"))
    if seccion_id and s.db.execute(select(Seccion.id).where(Seccion.tenant_id == s.tid, Seccion.id == seccion_id)).first() is None:
        raise HTTPException(404)
    return {"rol": rol, "hotel_id": hotel_id, "seccion_id": seccion_id, "telefono": str(f.get("telefono", "")).strip()[:40],
            "registra_jornada": bool(f.get("registra_jornada")), "exige_2fa": True if f.get("exige_2fa") else None,
            "horas_semana": _horas(f.get("horas_semana"))}


def _horas(valor) -> int:
    try:
        return max(1, min(40, int(str(valor or 40))))
    except ValueError:
        return 40


def _enlace(s: Sesion, request: Request, u: Usuario, tipo: str) -> HTMLResponse:
    token = crear_token_acceso(s.db, s.tenant, u, tipo)
    auditar(s, "enlace_" + tipo, "usuario", u.id)
    s.db.commit()
    return plantillas.respuesta(request, "admin/enlace.html", {"u": u, "tipo": tipo, "enlace": f"{url_base(s.db, s.tenant)}/acceso/{tipo}/{token}"})


@router.post("/admin/personal", response_class=HTMLResponse)
async def alta(request: Request, s: Sesion = Depends(gestor_personal)):
    f = await request.form()
    email = str(f.get("email", "")).strip().lower()[:254]
    nombre = str(f.get("nombre", "")).strip()[:120]
    if not EMAIL.match(email) or len(nombre) < 2:
        return redirigir("/admin/personal", request, ("aviso", "Escribe el nombre y un correo válido"))
    if s.db.execute(select(Usuario.id).where(Usuario.tenant_id == s.tid, Usuario.email == email)).first():
        return redirigir("/admin/personal", request, ("aviso", "Ya hay una persona con ese correo"))
    u = Usuario(tenant_id=s.tid, email=email, nombre=nombre, **_datos_persona(s, f))
    s.db.add(u)
    s.db.flush()
    auditar(s, "persona_alta", "usuario", u.id, rol=u.rol)
    return _enlace(s, request, u, "invitacion")


def _persona(s: Sesion, uid: str) -> Usuario:
    u = s.db.execute(select(Usuario).where(Usuario.tenant_id == s.tid, Usuario.id == _uuid(uid))).scalar_one_or_none()
    if u is None:
        raise HTTPException(404, "Persona no encontrada")
    # Nadie gestiona a quien tiene un puesto que él no puede dar (la gobernanta no toca a dirección ni a recepción).
    if u.rol not in PUEDE_CREAR[s.rol]:
        raise HTTPException(403, "No puedes gestionar a esta persona")
    return u


@router.post("/admin/personal/{uid}")
async def editar(uid: str, request: Request, s: Sesion = Depends(gestor_personal)):
    u = _persona(s, uid)
    f = await request.form()
    datos = _datos_persona(s, f)
    if u.id == s.uid and datos["rol"] != u.rol:
        return redirigir("/admin/personal", request, ("aviso", "No puedes cambiar tu propio puesto"))
    for k, v in datos.items():
        setattr(u, k, v)
    u.nombre = str(f.get("nombre", u.nombre)).strip()[:120] or u.nombre
    activo = bool(f.get("activo"))
    if u.id == s.uid and not activo:
        return redirigir("/admin/personal", request, ("aviso", "No puedes darte de baja a ti mismo"))
    if u.activo and not activo:
        u.sesiones_validas_desde = ahora()
    u.activo = activo
    auditar(s, "persona_editada", "usuario", u.id, rol=u.rol, activo=u.activo)
    s.db.commit()
    return redirigir("/admin/personal", request, ("ok", f"Guardado: {u.nombre}"))


@router.post("/admin/personal/{uid}/enlace", response_class=HTMLResponse)
def enlace_clave(uid: str, request: Request, s: Sesion = Depends(gestor_personal)):
    u = _persona(s, uid)
    return _enlace(s, request, u, "invitacion" if not u.password_hash else "clave")


@router.post("/admin/personal/{uid}/cerrar-sesiones")
def cerrar_sesiones(uid: str, request: Request, s: Sesion = Depends(gestor_personal)):
    u = _persona(s, uid)
    u.sesiones_validas_desde = ahora()
    auditar(s, "sesiones_cerradas", "usuario", u.id)
    s.db.commit()
    return redirigir("/admin/personal", request, ("ok", f"Sesiones de {u.nombre} cerradas"))


# ---- Hoteles -----------------------------------------------------------------------------------------------------

@router.get("/admin/hoteles", response_class=HTMLResponse)
def hoteles(request: Request, s: Sesion = Depends(config_hotel)):
    lista = s.db.execute(select(Hotel).where(Hotel.tenant_id == s.tid).order_by(Hotel.nombre)).scalars().all()
    nhab = dict(s.db.execute(select(Habitacion.hotel_id, func.count()).where(Habitacion.tenant_id == s.tid, Habitacion.activa.is_(True))
                             .group_by(Habitacion.hotel_id)).all())
    tipos = s.db.execute(select(TipoHabitacion).where(TipoHabitacion.tenant_id == s.tid).order_by(TipoHabitacion.nombre)).scalars().all()
    return plantillas.respuesta(request, "admin/hoteles.html", {"lista": lista, "nhab": nhab, "tipos": tipos})


@router.post("/admin/hoteles")
async def hotel_nuevo(request: Request, s: Sesion = Depends(admin)):
    f = await request.form()
    nombre = str(f.get("nombre", "")).strip()[:160]
    if len(nombre) < 2:
        return redirigir("/admin/hoteles", request, ("aviso", "Escribe el nombre del hotel"))
    h = Hotel(tenant_id=s.tid, nombre=nombre, direccion=str(f.get("direccion", "")).strip()[:300])
    s.db.add(h)
    s.db.flush()
    auditar(s, "hotel_alta", "hotel", h.id)
    s.db.commit()
    return redirigir(f"/admin/hoteles/{h.id}", request, ("ok", "Hotel creado: añade sus plantas y habitaciones"))


@router.post("/admin/tipos")
async def tipo_guardar(request: Request, s: Sesion = Depends(config_hotel)):
    f = await request.form()
    nombre = str(f.get("nombre", "")).strip()[:60]
    try:
        factor = max(10, min(400, int(str(f.get("factor", "100")))))
        camas = max(0, min(20, int(str(f.get("camas", "2")))))
    except ValueError:
        return redirigir("/admin/hoteles", request, ("aviso", "Factor y camas deben ser números"))
    if not nombre:
        return redirigir("/admin/hoteles", request, ("aviso", "Escribe el nombre del tipo"))
    t = s.db.execute(select(TipoHabitacion).where(TipoHabitacion.tenant_id == s.tid, TipoHabitacion.nombre == nombre)).scalar_one_or_none()
    if t is None:
        t = TipoHabitacion(tenant_id=s.tid, nombre=nombre)
        s.db.add(t)
    t.factor, t.camas = factor, camas
    s.db.commit()
    return redirigir("/admin/hoteles", request, ("ok", f"Tipo «{nombre}» guardado"))


@router.get("/admin/hoteles/{hid}", response_class=HTMLResponse)
def hotel_ficha(hid: str, request: Request, s: Sesion = Depends(config_hotel)):
    h = _hotel(s, hid)
    p = psvc.plano(s.db, s.tid, h)
    plantas = sorted(p.plantas.values(), key=lambda x: (x.orden, x.nombre))
    secciones = sorted(p.secciones.values(), key=lambda x: (x.orden, x.nombre))
    return plantillas.respuesta(request, "admin/hotel.html", {"h": h, "habs": p.habitaciones, "plantas": plantas, "secciones": secciones,
                                                             "tipos": sorted(p.tipos.values(), key=lambda t: t.nombre), "p": p})


@router.post("/admin/hoteles/{hid}/datos")
async def hotel_datos(hid: str, request: Request, s: Sesion = Depends(admin)):
    h = _hotel(s, hid)
    f = await request.form()
    h.nombre = str(f.get("nombre", h.nombre)).strip()[:160] or h.nombre
    h.direccion = str(f.get("direccion", "")).strip()[:300]
    h.activo = bool(f.get("activo"))
    s.db.commit()
    return redirigir(f"/admin/hoteles/{h.id}", request, ("ok", "Datos guardados"))


@router.post("/admin/hoteles/{hid}/{clase}")
async def zona_nueva(hid: str, clase: str, request: Request, s: Sesion = Depends(config_hotel)):
    """Planta o sección nueva."""
    if clase not in ("plantas", "secciones"):
        raise HTTPException(404)
    h = _hotel(s, hid)
    f = await request.form()
    nombre = str(f.get("nombre", "")).strip()[:60]
    try:
        orden = int(str(f.get("orden", "0")) or 0)
    except ValueError:
        orden = 0
    if not nombre:
        return redirigir(f"/admin/hoteles/{h.id}", request, ("aviso", "Escribe el nombre"))
    modelo = Planta if clase == "plantas" else Seccion
    if s.db.execute(select(modelo.id).where(modelo.hotel_id == h.id, modelo.nombre == nombre)).first():
        return redirigir(f"/admin/hoteles/{h.id}", request, ("aviso", f"Ya existe «{nombre}»"))
    s.db.add(modelo(tenant_id=s.tid, hotel_id=h.id, nombre=nombre, orden=orden))
    s.db.commit()
    return redirigir(f"/admin/hoteles/{h.id}", request, ("ok", f"«{nombre}» añadida"))


def _referencia(s: Sesion, modelo, valor, hotel_id=None):
    ident = _uuid(valor)
    if ident is None:
        return None
    q = select(modelo).where(modelo.tenant_id == s.tid, modelo.id == ident)
    if hotel_id is not None:
        q = q.where(modelo.hotel_id == hotel_id)
    if s.db.execute(q).scalar_one_or_none() is None:
        raise HTTPException(404)
    return ident


@router.post("/admin/hoteles/{hid}/habitaciones/alta")
async def habitaciones_alta(hid: str, request: Request, s: Sesion = Depends(config_hotel)):
    """Alta de varias habitaciones a la vez («101-120, 150») con su planta, sección y tipo."""
    h = _hotel(s, hid)
    f = await request.form()
    numeros = psvc._rango(str(f.get("numeros", ""))[:3000])
    if not numeros:
        return redirigir(f"/admin/hoteles/{h.id}", request, ("aviso", "Escribe los números (p. ej. 101-120, 150)"))
    if len(numeros) > MAX_HABITACIONES_ALTA:
        return redirigir(f"/admin/hoteles/{h.id}", request, ("aviso", f"Como mucho {MAX_HABITACIONES_ALTA} de una vez"))
    planta = _referencia(s, Planta, f.get("planta"), h.id)
    seccion = _referencia(s, Seccion, f.get("seccion"), h.id)
    tipo = _referencia(s, TipoHabitacion, f.get("tipo"))
    existentes = {n.upper() for n in s.db.execute(select(Habitacion.numero).where(Habitacion.hotel_id == h.id)).scalars()}
    # Sin repetidos (ni con los que ya existen ni dentro de lo escrito: «101-105, 101»).
    nuevas = []
    for n in numeros:
        if n.upper() not in existentes and len(n) <= 12:
            existentes.add(n.upper())
            nuevas.append(n)
    for n in nuevas:
        s.db.add(Habitacion(tenant_id=s.tid, hotel_id=h.id, numero=n, planta_id=planta, seccion_id=seccion, tipo_id=tipo))
    auditar(s, "habitaciones_alta", "hotel", h.id, cuantas=len(nuevas))
    s.db.commit()
    repetidas = len(numeros) - len(nuevas)
    texto = f"{len(nuevas)} habitaciones añadidas" + (f" ({repetidas} ya existían o no son válidas)" if repetidas else "")
    return redirigir(f"/admin/hoteles/{h.id}", request, ("ok", texto))


@router.post("/admin/habitaciones/{hab_id}")
async def habitacion_editar(hab_id: str, request: Request, s: Sesion = Depends(config_hotel)):
    hab = s.db.execute(select(Habitacion).where(Habitacion.tenant_id == s.tid, Habitacion.id == _uuid(hab_id))).scalar_one_or_none()
    if hab is None:
        raise HTTPException(404)
    f = await request.form()
    hab.planta_id = _referencia(s, Planta, f.get("planta"), hab.hotel_id)
    hab.seccion_id = _referencia(s, Seccion, f.get("seccion"), hab.hotel_id)
    hab.tipo_id = _referencia(s, TipoHabitacion, f.get("tipo"))
    try:
        hab.orden = int(str(f.get("orden", "0")) or 0)
    except ValueError:
        pass
    hab.activa = bool(f.get("activa"))
    s.db.commit()
    return redirigir(f"/admin/hoteles/{hab.hotel_id}#hab-{hab.id}", request, ("ok", f"Habitación {hab.numero} guardada"))


# ---- Ajustes -----------------------------------------------------------------------------------------------------

CAMPOS_NUMERO = {"descanso_entre_jornadas_horas": (9, 24), "libres_semana": (1, 4), "max_dias_seguidos": (0, 13),
                 "dias_antelacion_cuadrante": (0, 60), "cupo_vacaciones": (0, 50), "jornada_minutos": (60, 720), "max_habitaciones": (0, 60), "dias_repaso_vacia": (1, 30), "dias_agua_vacia": (1, 60),
                 "revision_azar": (0, 10), "dias_objetos": (1, 3650), "fichaje_aviso_horas": (4, 24), "inactividad_minutos": (0, 720)}


# Datos del aviso legal (LSSI art. 10.1).
CAMPOS_LEGALES = {"razon_social": "Razón social", "nif": "NIF", "domicilio": "Domicilio", "email": "Correo de contacto",
                  "telefono": "Teléfono", "registro": "Datos registrales"}


@router.get("/admin/ajustes", response_class=HTMLResponse)
def ver_ajustes(request: Request, s: Sesion = Depends(admin)):
    valores = {k: ajuste(s.tenant, k) for k in POR_DEFECTO}
    valores["minutos"] = {**POR_DEFECTO["minutos"], **((s.tenant.ajustes or {}).get("minutos") or {})}
    return plantillas.respuesta(request, "admin/ajustes.html", {"v": valores, "rangos": CAMPOS_NUMERO, "legales": CAMPOS_LEGALES, "ZONAS": ZONAS,
                                                               "d": s.tenant.datos_legales or {}})


@router.post("/admin/ajustes")
async def guardar_ajustes(request: Request, s: Sesion = Depends(admin)):
    f = await request.form()
    nuevos = dict(s.tenant.ajustes or {})
    for clave, (minimo, maximo) in CAMPOS_NUMERO.items():
        if clave not in f:
            continue  # lo que no llega en el formulario conserva su valor
        try:
            nuevos[clave] = max(minimo, min(maximo, int(str(f.get(clave, "")))))
        except ValueError:
            return redirigir("/admin/ajustes", request, ("aviso", "Revisa los números: hay un valor que no es válido"))
    minutos = {}
    for tipo in POR_DEFECTO["minutos"]:
        if f"min_{tipo}" not in f:
            minutos[tipo] = ajuste(s.tenant, "minutos").get(tipo, POR_DEFECTO["minutos"][tipo])
            continue
        try:
            minutos[tipo] = max(0, min(240, int(str(f.get(f"min_{tipo}", "")))))
        except ValueError:
            return redirigir("/admin/ajustes", request, ("aviso", "Los minutos deben ser números"))
    nuevos["minutos"] = minutos
    for clave in ("esperar_salida", "control_horario", "libres_consecutivos"):
        nuevos[clave] = bool(f.get(clave))
    for clave in ("lista_salida", "lista_cliente", "motivos_permiso"):
        lineas = [x.strip()[:120] for x in str(f.get(clave, "")).splitlines() if x.strip()][:30]
        nuevos[clave] = lineas or POR_DEFECTO[clave]
    s.tenant.ajustes = nuevos
    s.tenant.datos_legales = {c: str(f.get(f"legal_{c}", "")).strip()[:300] for c in CAMPOS_LEGALES}
    if str(f.get("zona", "")) in ZONAS:
        s.tenant.zona_horaria = str(f.get("zona"))
    auditar(s, "ajustes_guardados", "empresa", s.tid)
    s.db.commit()
    return redirigir("/admin/ajustes", request, ("ok", "Ajustes guardados"))


@router.get("/admin/actividad", response_class=HTMLResponse)
def actividad(request: Request, s: Sesion = Depends(admin)):
    filas = s.db.execute(select(Auditoria).where(Auditoria.tenant_id == s.tid).order_by(Auditoria.creado.desc()).limit(300)).scalars().all()
    return plantillas.respuesta(request, "admin/actividad.html", {"filas": filas})

