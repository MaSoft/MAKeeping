"""Inicio de sesión, doble factor, salir, invitación y enlace de contraseña nueva.

Sin correo configurado no se envía nada: quien da de alta a la persona (o le cambia la contraseña) recibe el enlace en
pantalla para pasárselo. Nunca se dice «enviado» si no se ha enviado.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bd import get_db
from app.config import ajustes
from app.contexto import Sesion, ip_de, sesion_opcional, sesion_sin_2fa, tenant_actual
from app.limites import limitador
from app.modelos import CodigoRecuperacion, Tenant, TokenAcceso, Usuario
from app.seguridad.cifrado import descifrar
from app.seguridad.claves import (
    comprobar_contrasena, comprobar_totp, coste_senuelo, hash_contrasena, huella, normalizar_codigo, problema_contrasena,
    token_seguro,
)
from app.seguridad.sesiones import (
    COOKIE_PRE2FA, COOKIE_SESION, crear_token, leer_token, nombre_cookie, poner_cookie, quitar_cookie, verificar_csrf,
)
from app.servicios.comun import auditar_sin_sesion
from app.web import plantillas

router = APIRouter(dependencies=[Depends(verificar_csrf)])

MAX_FALLOS = 5
BLOQUEO = timedelta(minutes=15)
PRE2FA_MIN = 5


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def inicio_de(rol: str) -> str:
    """Pantalla de entrada: el Inicio de cada puesto (como en MASupport)."""
    return "/inicio"


def _destino(u: Usuario, siguiente: str = "") -> str:
    if siguiente.startswith("/") and not siguiente.startswith("//") and "\\" not in siguiente:
        return siguiente
    return inicio_de(u.rol)


def emitir_sesion(db: Session, request: Request, u: Usuario, destino: str) -> Response:
    u.ultimo_acceso = ahora()
    u.intentos_fallidos = 0
    u.bloqueado_hasta = None
    auditar_sin_sesion(db, u.tenant_id, "acceso", u, ip_de(request))
    db.commit()
    minutos = ajustes().jwt_expire_minutes
    resp = RedirectResponse(destino, status_code=303)
    poner_cookie(resp, COOKIE_SESION, crear_token("usuario", u.id, u.tenant_id, minutos, act=int(ahora().timestamp())), minutos)
    quitar_cookie(resp, COOKIE_PRE2FA)
    return resp


def _pagina_login(request: Request, error: str | None = None, email: str = "", estado: int = 200):
    return plantillas.respuesta(request, "acceso/login.html", {
        "error": error, "email": email, "siguiente": request.query_params.get("siguiente", ""),
        "por_inactividad": request.query_params.get("inactividad") == "1"}, estado)


@router.get("/", include_in_schema=False)
def raiz(s: Sesion | None = Depends(sesion_opcional)):
    if s is None:
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse(_destino(s.usuario), status_code=303)


@router.get("/login", response_class=HTMLResponse)
def form_login(request: Request, s: Sesion | None = Depends(sesion_opcional)):
    if s is not None:
        return RedirectResponse(_destino(s.usuario), status_code=303)
    return _pagina_login(request)


def _bloquear_si_toca(db: Session, tenant: Tenant, u: Usuario, request: Request, accion: str) -> None:
    u.intentos_fallidos += 1
    if u.intentos_fallidos >= MAX_FALLOS:
        u.bloqueado_hasta = ahora() + BLOQUEO
        u.intentos_fallidos = 0
        auditar_sin_sesion(db, tenant.id, accion, u, ip_de(request))
    db.commit()


@router.post("/login")
@limitador.limit("10/minute")
def entrar(request: Request, email: str = Form(""), clave: str = Form(""), siguiente: str = Form(""),
           db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)):
    email = email.strip().lower()[:254]
    u = db.execute(select(Usuario).where(Usuario.tenant_id == tenant.id, Usuario.email == email)).scalar_one_or_none()
    error = "Correo o contraseña incorrectos"
    if u is None or not u.activo or not u.password_hash:
        coste_senuelo(clave)
        return _pagina_login(request, error, email, 401)
    if u.bloqueado_hasta and u.bloqueado_hasta > ahora():
        coste_senuelo(clave)
        return _pagina_login(request, "Demasiados intentos. Vuelve a intentarlo dentro de unos minutos.", email, 429)
    if not comprobar_contrasena(clave, u.password_hash):
        _bloquear_si_toca(db, tenant, u, request, "bloqueo_por_intentos")
        return _pagina_login(request, error, email, 401)
    destino = _destino(u, siguiente)
    if u.totp_activo:
        db.commit()
        resp = RedirectResponse("/login/doble-factor", status_code=303)
        poner_cookie(resp, COOKIE_PRE2FA, crear_token("pre2fa", u.id, tenant.id, PRE2FA_MIN, destino=destino), PRE2FA_MIN)
        return resp
    return emitir_sesion(db, request, u, destino)


def _usuario_pre2fa(request: Request, db: Session, tenant: Tenant) -> tuple[Usuario | None, str]:
    datos = leer_token(request.cookies.get(nombre_cookie(COOKIE_PRE2FA)), "pre2fa")
    if not datos or datos.get("tid") != str(tenant.id):
        return None, "/"
    u = db.get(Usuario, uuid.UUID(datos["sub"]))
    if u is None or not u.activo or u.tenant_id != tenant.id:
        return None, "/"
    return u, datos.get("destino", "/")


@router.get("/login/doble-factor", response_class=HTMLResponse)
def form_2fa(request: Request, db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)):
    u, _ = _usuario_pre2fa(request, db, tenant)
    if u is None:
        return RedirectResponse("/login", status_code=303)
    return plantillas.respuesta(request, "acceso/doble_factor.html", {"error": None, "dias": 0})


@router.post("/login/doble-factor")
@limitador.limit("10/minute")
def comprobar_2fa(request: Request, codigo: str = Form(""), db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)):
    u, destino = _usuario_pre2fa(request, db, tenant)
    if u is None:
        return RedirectResponse("/login", status_code=303)
    if u.bloqueado_hasta and u.bloqueado_hasta > ahora():
        return plantillas.respuesta(request, "acceso/doble_factor.html", {"error": "Demasiados intentos. Espera unos minutos.", "dias": 0}, 429)
    ok = comprobar_totp(descifrar(u.totp_secreto, "totp"), codigo)
    if not ok:
        rec = db.execute(select(CodigoRecuperacion).where(
            CodigoRecuperacion.tenant_id == tenant.id, CodigoRecuperacion.usuario_id == u.id,
            CodigoRecuperacion.huella == huella(normalizar_codigo(codigo)), CodigoRecuperacion.usado_en.is_(None))).scalar_one_or_none()
        if rec is not None:
            rec.usado_en = ahora()
            ok = True
            auditar_sin_sesion(db, tenant.id, "codigo_recuperacion_usado", u, ip_de(request))
    if not ok:
        _bloquear_si_toca(db, tenant, u, request, "bloqueo_por_intentos_2fa")
        return plantillas.respuesta(request, "acceso/doble_factor.html", {"error": "Código incorrecto", "dias": 0}, 401)
    return emitir_sesion(db, request, u, destino)


@router.post("/salir")
async def salir(request: Request):
    try:
        motivo = str((await request.form()).get("motivo", ""))
    except Exception:  # noqa: BLE001 - cuerpo que no es un formulario
        motivo = ""
    resp = RedirectResponse("/login?inactividad=1" if motivo == "inactividad" else "/login", status_code=303)
    quitar_cookie(resp, COOKIE_SESION)
    quitar_cookie(resp, COOKIE_PRE2FA)
    return resp


@router.get("/sesion/actividad", include_in_schema=False)
def actividad(s: Sesion = Depends(sesion_sin_2fa)):
    """La página avisa de que la persona sigue trabajando en ella: main.py renueva la sesión."""
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


# ---- Invitación y contraseña nueva -------------------------------------------------------------------------------

TIPOS_TOKEN = {"invitacion": ("Activa tu acceso", 72), "clave": ("Pon una contraseña nueva", 24)}


def crear_token_acceso(db: Session, tenant: Tenant, u: Usuario, tipo: str) -> str:
    """Enlace de un solo uso. Uno nuevo invalida los anteriores del mismo tipo de esa persona."""
    for t in db.execute(select(TokenAcceso).where(TokenAcceso.tenant_id == tenant.id, TokenAcceso.usuario_id == u.id,
                                                  TokenAcceso.tipo == tipo, TokenAcceso.usado_en.is_(None))).scalars():
        t.usado_en = ahora()
    token = token_seguro(32)
    db.add(TokenAcceso(tenant_id=tenant.id, usuario_id=u.id, tipo=tipo, huella=huella(token),
                       caduca=ahora() + timedelta(hours=TIPOS_TOKEN[tipo][1])))
    return token


def _token_valido(db: Session, tenant: Tenant, token: str, tipo: str) -> TokenAcceso | None:
    t = db.execute(select(TokenAcceso).where(TokenAcceso.tenant_id == tenant.id, TokenAcceso.huella == huella(token),
                                             TokenAcceso.tipo == tipo)).scalar_one_or_none()
    if t is None or t.usado_en is not None or t.caduca < ahora():
        return None
    return t


@router.get("/acceso/{tipo}/{token}", response_class=HTMLResponse, include_in_schema=False)
def ver_enlace(tipo: str, token: str, request: Request, db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)):
    if tipo not in TIPOS_TOKEN:
        return plantillas.respuesta(request, "error.html", {"titulo": "No encontrado", "detalle": ""}, 404)
    t = _token_valido(db, tenant, token, tipo)
    if t is None:
        return plantillas.respuesta(request, "acceso/enlace_caducado.html", {}, 410)
    return plantillas.respuesta(request, "acceso/poner_clave.html", {"titulo": TIPOS_TOKEN[tipo][0], "error": None,
                                                                     "u": db.get(Usuario, t.usuario_id)})


@router.post("/acceso/{tipo}/{token}", include_in_schema=False)
@limitador.limit("10/minute")
def usar_enlace(tipo: str, token: str, request: Request, clave: str = Form(""), clave2: str = Form(""), acepto: str = Form(""),
                db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)):
    if tipo not in TIPOS_TOKEN:
        return plantillas.respuesta(request, "error.html", {"titulo": "No encontrado", "detalle": ""}, 404)
    t = _token_valido(db, tenant, token, tipo)
    if t is None:
        return plantillas.respuesta(request, "acceso/enlace_caducado.html", {}, 410)
    u = db.get(Usuario, t.usuario_id)
    problema = problema_contrasena(clave, u.email, u.nombre) or ("Las contraseñas no coinciden" if clave != clave2 else None)
    if not problema and tipo == "invitacion" and not acepto:
        problema = "Debes leer la información de protección de datos"
    if problema:
        return plantillas.respuesta(request, "acceso/poner_clave.html", {"titulo": TIPOS_TOKEN[tipo][0], "error": problema, "u": u}, 400)
    u.password_hash = hash_contrasena(clave)
    u.sesiones_validas_desde = ahora()
    t.usado_en = ahora()
    auditar_sin_sesion(db, tenant.id, "invitacion_aceptada" if tipo == "invitacion" else "clave_cambiada_con_enlace", u, ip_de(request))
    return emitir_sesion(db, request, u, inicio_de(u.rol))
