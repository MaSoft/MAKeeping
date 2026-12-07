"""Plataforma (superadministrador de la instalación): alta de empresas, sus dominios y su primera persona de dirección.

Solo responde en el dominio de la plataforma. Contraseña + doble factor SIEMPRE (el superadministrador se crea con
``python -m scripts.crear_superadmin``, que ya deja el doble factor activo). Cookie propia, distinta de la de empresa.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.bd import fijar_tenant, get_db
from app.config import ajustes
from app.contexto import host_de, ip_de
from app.limites import limitador
from app.modelos import TIPOS_EMPRESA, ZONAS, AuditoriaPlataforma, Dominio, Hotel, SuperAdmin, Tenant, Usuario
from app.rutas.acceso import crear_token_acceso
from app.seguridad.cifrado import descifrar
from app.seguridad.claves import comprobar_contrasena, comprobar_totp, coste_senuelo, token_seguro
from app.seguridad.sesiones import (
    COOKIE_PLATAFORMA, crear_token, emitido_antes_de, leer_token, nombre_cookie, poner_cookie, quitar_cookie, verificar_csrf,
)
from app.servicios import dominios as dsvc
from app.web import plantillas, redirigir

router = APIRouter(dependencies=[Depends(verificar_csrf)])
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,58}[a-z0-9]$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MINUTOS = 240


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _solo_plataforma(request: Request) -> None:
    if host_de(request) != ajustes().plataforma_host:
        raise HTTPException(404, "No encontrado")


def _sa(request: Request, db: Session = Depends(get_db)) -> SuperAdmin:
    _solo_plataforma(request)
    datos = leer_token(request.cookies.get(nombre_cookie(COOKIE_PLATAFORMA)), "superadmin")
    if not datos:
        raise HTTPException(303, headers={"Location": "/plataforma/login"})
    sa = db.get(SuperAdmin, uuid.UUID(datos["sub"]))
    if sa is None or not sa.activo or emitido_antes_de(datos, sa.sesiones_validas_desde):
        raise HTTPException(303, headers={"Location": "/plataforma/login"})
    request.state.sa = sa
    return sa


def _auditar(db: Session, sa: SuperAdmin | None, request: Request, accion: str, **detalle) -> None:
    db.add(AuditoriaPlataforma(superadmin_id=sa.id if sa else None, accion=accion, detalle={k: str(v) for k, v in detalle.items()},
                               ip=ip_de(request)))


@router.get("/plataforma/login", response_class=HTMLResponse)
def form_login(request: Request):
    _solo_plataforma(request)
    return plantillas.respuesta(request, "plataforma/login.html", {"error": None})


@router.post("/plataforma/login")
@limitador.limit("5/minute")
def entrar(request: Request, email: str = Form(""), clave: str = Form(""), codigo: str = Form(""), db: Session = Depends(get_db)):
    _solo_plataforma(request)
    sa = db.execute(select(SuperAdmin).where(SuperAdmin.email == email.strip().lower())).scalar_one_or_none()
    error = plantillas.respuesta(request, "plataforma/login.html", {"error": "Datos de acceso incorrectos"}, 401)
    if sa is None or not sa.activo:
        coste_senuelo(clave)
        return error
    if sa.bloqueado_hasta and sa.bloqueado_hasta > ahora():
        coste_senuelo(clave)
        return plantillas.respuesta(request, "plataforma/login.html", {"error": "Demasiados intentos: espera unos minutos"}, 429)
    if not (comprobar_contrasena(clave, sa.password_hash) and sa.totp_activo and comprobar_totp(descifrar(sa.totp_secreto, "totp"), codigo)):
        sa.intentos_fallidos += 1
        if sa.intentos_fallidos >= 5:
            sa.bloqueado_hasta, sa.intentos_fallidos = ahora() + timedelta(minutes=15), 0
        _auditar(db, sa, request, "acceso_fallido")
        db.commit()
        return error
    sa.intentos_fallidos, sa.bloqueado_hasta = 0, None
    _auditar(db, sa, request, "acceso")
    db.commit()
    resp = RedirectResponse("/plataforma", status_code=303)
    poner_cookie(resp, COOKIE_PLATAFORMA, crear_token("superadmin", sa.id, minutos=MINUTOS), MINUTOS)
    return resp


@router.post("/plataforma/salir")
def salir(request: Request):
    _solo_plataforma(request)
    resp = RedirectResponse("/plataforma/login", status_code=303)
    quitar_cookie(resp, COOKIE_PLATAFORMA)
    return resp


@router.get("/plataforma", response_class=HTMLResponse)
def panel(request: Request, sa: SuperAdmin = Depends(_sa), db: Session = Depends(get_db)):
    empresas = db.execute(select(Tenant).order_by(Tenant.nombre)).scalars().all()
    doms = {}
    for d in db.execute(select(Dominio).order_by(Dominio.creado)).scalars():
        doms.setdefault(d.tenant_id, []).append(d)
    return plantillas.respuesta(request, "plataforma/panel.html", {"sa": sa, "empresas": empresas, "doms": doms, "TIPOS": TIPOS_EMPRESA, "ZONAS": ZONAS})


@router.post("/plataforma/empresas", response_class=HTMLResponse)
async def alta_empresa(request: Request, sa: SuperAdmin = Depends(_sa), db: Session = Depends(get_db)):
    f = await request.form()
    nombre = str(f.get("nombre", "")).strip()[:160]
    slug = str(f.get("slug", "")).strip().lower()
    tipo = str(f.get("tipo", "hotel"))
    host = dsvc.normalizar(str(f.get("dominio", "")))
    admin_nombre = str(f.get("admin_nombre", "")).strip()[:120]
    admin_email = str(f.get("admin_email", "")).strip().lower()[:254]
    if len(nombre) < 2 or not SLUG.match(slug) or tipo not in TIPOS_EMPRESA or not dsvc.valido(host) \
            or len(admin_nombre) < 2 or not EMAIL.match(admin_email):
        return redirigir("/plataforma", request, ("aviso", "Revisa los datos: nombre, identificador (minúsculas y guiones), dominio y la persona de dirección"))
    if db.execute(select(Tenant.id).where(Tenant.slug == slug)).first():
        return redirigir("/plataforma", request, ("aviso", "Ese identificador ya existe"))
    if db.execute(select(Dominio.id).where(Dominio.host == host, Dominio.verificado.is_(True))).first():
        return redirigir("/plataforma", request, ("aviso", "Ese dominio ya es de otra empresa"))
    zona = str(f.get("zona", "Europe/Madrid"))
    t = Tenant(nombre=nombre, slug=slug, tipo=tipo, zona_horaria=zona if zona in ZONAS else "Europe/Madrid")
    db.add(t)
    db.flush()
    db.add(Dominio(tenant_id=t.id, host=host, token_verificacion=token_seguro(18), principal=True, verificado=dsvc.de_la_plataforma(host)))
    fijar_tenant(db, t.id)
    u = Usuario(tenant_id=t.id, email=admin_email, nombre=admin_nombre, rol="direccion")
    db.add(u)
    if tipo == "hotel":
        db.add(Hotel(tenant_id=t.id, nombre=nombre))
    db.flush()
    token = crear_token_acceso(db, t, u, "invitacion")
    _auditar(db, sa, request, "empresa_alta", empresa=slug, dominio=host)
    db.commit()
    return plantillas.respuesta(request, "plataforma/enlace.html", {"sa": sa, "t": t, "u": u,
                                                                   "enlace": f"{ajustes().esquema_publico}://{host}/acceso/invitacion/{token}"})


def _empresa(db: Session, tid: str) -> Tenant:
    try:
        t = db.get(Tenant, uuid.UUID(tid))
    except ValueError:
        t = None
    if t is None:
        raise HTTPException(404)
    return t


@router.get("/plataforma/empresas/{tid}", response_class=HTMLResponse)
def ficha(tid: str, request: Request, sa: SuperAdmin = Depends(_sa), db: Session = Depends(get_db)):
    t = _empresa(db, tid)
    doms = db.execute(select(Dominio).where(Dominio.tenant_id == t.id).order_by(Dominio.creado)).scalars().all()
    fijar_tenant(db, t.id)
    personas = db.execute(select(func.count()).select_from(Usuario).where(Usuario.tenant_id == t.id)).scalar()
    return plantillas.respuesta(request, "plataforma/empresa.html", {"sa": sa, "t": t, "doms": doms, "personas": personas,
                                                                    "txt": {d.id: dsvc.registro_txt(d) for d in doms}, "TIPOS": TIPOS_EMPRESA})


@router.post("/plataforma/empresas/{tid}/dominios")
def dominio_nuevo(tid: str, request: Request, dominio: str = Form(""), sa: SuperAdmin = Depends(_sa), db: Session = Depends(get_db)):
    t = _empresa(db, tid)
    host = dsvc.normalizar(dominio)
    if not dsvc.valido(host):
        return redirigir(f"/plataforma/empresas/{t.id}", request, ("aviso", "Dominio no válido"))
    if db.execute(select(Dominio.id).where(Dominio.tenant_id == t.id, Dominio.host == host)).first():
        return redirigir(f"/plataforma/empresas/{t.id}", request, ("aviso", "Ya lo tiene"))
    if db.execute(select(Dominio.id).where(Dominio.host == host, Dominio.verificado.is_(True))).first():
        return redirigir(f"/plataforma/empresas/{t.id}", request, ("aviso", "Ese dominio ya es de otra empresa"))
    propio = dsvc.de_la_plataforma(host)
    db.add(Dominio(tenant_id=t.id, host=host, token_verificacion=token_seguro(18), verificado=propio))
    _auditar(db, sa, request, "dominio_alta", empresa=t.slug, dominio=host)
    db.commit()
    return redirigir(f"/plataforma/empresas/{t.id}", request, ("ok", "Dominio añadido y verificado (es de la plataforma)" if propio
                                                                  else "Dominio añadido: falta verificarlo"))


@router.post("/plataforma/dominios/{did}/verificar")
def verificar(did: str, request: Request, sa: SuperAdmin = Depends(_sa), db: Session = Depends(get_db)):
    try:
        d = db.get(Dominio, uuid.UUID(did))
    except ValueError:
        d = None
    if d is None:
        raise HTTPException(404)
    if db.execute(select(Dominio.id).where(Dominio.host == d.host, Dominio.verificado.is_(True), Dominio.id != d.id)).first():
        return redirigir(f"/plataforma/empresas/{d.tenant_id}", request, ("peligro", "Otra empresa ya tiene verificado ese dominio"))
    ok, texto = dsvc.comprobar_dns(d)
    if ok:
        d.verificado = True
        _auditar(db, sa, request, "dominio_verificado", dominio=d.host)
        db.commit()
    return redirigir(f"/plataforma/empresas/{d.tenant_id}", request, ("ok" if ok else "aviso", texto))


@router.post("/plataforma/empresas/{tid}/activa")
def activar(tid: str, request: Request, activa: str = Form(""), sa: SuperAdmin = Depends(_sa), db: Session = Depends(get_db)):
    t = _empresa(db, tid)
    t.activo = activa == "1"
    _auditar(db, sa, request, "empresa_" + ("activada" if t.activo else "desactivada"), empresa=t.slug)
    db.commit()
    return redirigir(f"/plataforma/empresas/{t.id}", request, ("ok", "Empresa " + ("activada" if t.activo else "desactivada")))
