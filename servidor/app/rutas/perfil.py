"""Mi perfil: contraseña, doble factor, preferencias y avisos."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import delete, select, update

from app.config import ajustes
from app.contexto import Sesion, sesion, sesion_sin_2fa
from app.modelos import CodigoRecuperacion, CodigoVinculacion, Notificacion, TokenDispositivo
from app.permisos import exige_2fa
from app.seguridad.cifrado import cifrar, descifrar
from app.seguridad.claves import (
    comprobar_contrasena, comprobar_totp, hash_contrasena, huella, nuevos_codigos_recuperacion, nueva_semilla_totp,
    problema_contrasena, token_seguro, uri_totp,
)
from app.seguridad.sesiones import verificar_csrf
from app.servicios.comun import auditar, qr_datos
from app.web import plantillas, redirigir

router = APIRouter(dependencies=[Depends(verificar_csrf)])


@router.get("/perfil", response_class=HTMLResponse)
def ver(request: Request, s: Sesion = Depends(sesion)):
    from app.rutas.api import ROLES_APP
    moviles = s.db.execute(select(TokenDispositivo).where(TokenDispositivo.tenant_id == s.tid, TokenDispositivo.usuario_id == s.uid,
                                                          TokenDispositivo.revocado.is_(False)).order_by(TokenDispositivo.creado)).scalars().all()
    return plantillas.respuesta(request, "perfil/perfil.html", {"u": s.usuario, "moviles": moviles, "usa_app": s.rol in ROLES_APP,
                                                               "apk": apk_disponible()})


# ---- Aplicación móvil (como en MASupport) ---------------------------------------------------------------------

APK = Path(__file__).resolve().parent.parent / "descargas" / "MAKeeping.apk"


def apk_disponible() -> bool:
    return APK.is_file()


@router.get("/perfil/app.apk")
def descargar_apk(s: Sesion = Depends(sesion)):
    from fastapi.responses import FileResponse
    if not apk_disponible():
        raise HTTPException(404, "La aplicación móvil no está disponible")
    auditar(s, "app_movil_descargada", "usuario", s.uid)
    s.db.commit()
    return FileResponse(APK, media_type="application/vnd.android.package-archive", filename="MAKeeping.apk")


def _ip_red_local() -> str | None:
    """IP del PC en la red local (la de la salida a internet; el paquete UDP no llega a enviarse)."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect(("192.0.2.1", 9))
            return so.getsockname()[0]
    except OSError:
        return None


@router.post("/perfil/movil/vincular", response_class=HTMLResponse)
def vincular_movil(request: Request, s: Sesion = Depends(sesion)):
    """QR de un solo uso (10 min) que la APK escanea para quedar vinculada a esta persona."""
    from app.rutas.api import ROLES_APP
    from app.servicios.dominios import url_base
    if s.rol not in ROLES_APP:
        return redirigir("/perfil", request, ("aviso", "Tu puesto no usa la aplicación móvil"))
    codigo = token_seguro(24)
    s.db.add(CodigoVinculacion(tenant_id=s.tid, usuario_id=s.uid, hash=huella(codigo), caduca=datetime.now(timezone.utc) + timedelta(minutes=10)))
    auditar(s, "movil_codigo_vinculacion", "usuario", s.uid)
    s.db.commit()
    url = url_base(s.db, s.tenant)
    if ajustes().app_env == "development":
        # Demo en el PC (http://192.168.x.x:8077): la dirección con la que se abrió la web, con su puerto, que el móvil alcanza
        host, _, puerto = request.headers.get("host", "").partition(":")
        if host in ("localhost", "127.0.0.1"):
            host = _ip_red_local() or host  # «localhost» en el móvil es el propio móvil
        url = f"{ajustes().esquema_publico}://{host}{':' + puerto if puerto else ''}"
    contenido = json.dumps({"makeeping": 1, "url": url, "codigo": codigo}, separators=(",", ":"))
    return plantillas.respuesta(request, "perfil/vincular_movil.html", {"qr": qr_datos(contenido)})


@router.post("/perfil/movil/{token_id}/quitar")
def quitar_movil(token_id: str, request: Request, s: Sesion = Depends(sesion)):
    try:
        ident = uuid.UUID(token_id)
    except ValueError:
        raise HTTPException(404) from None
    t = s.db.execute(select(TokenDispositivo).where(TokenDispositivo.tenant_id == s.tid, TokenDispositivo.usuario_id == s.uid,
                                                    TokenDispositivo.id == ident)).scalar_one_or_none()
    if t is not None:
        t.revocado = True
        auditar(s, "movil_desvinculado", "dispositivo", t.id, nombre=t.nombre)
        s.db.commit()
    return redirigir("/perfil", request, ("ok", "Móvil desvinculado"))


@router.post("/perfil/clave")
def cambiar_clave(request: Request, actual: str = Form(""), clave: str = Form(""), clave2: str = Form(""), s: Sesion = Depends(sesion)):
    u = s.usuario
    if not comprobar_contrasena(actual, u.password_hash):
        return redirigir("/perfil", request, ("peligro", "La contraseña actual no es correcta"))
    problema = problema_contrasena(clave, u.email, u.nombre) or ("Las contraseñas no coinciden" if clave != clave2 else None)
    if problema:
        return redirigir("/perfil", request, ("peligro", problema))
    u.password_hash = hash_contrasena(clave)
    auditar(s, "clave_cambiada", "usuario", u.id)
    s.db.commit()
    return redirigir("/perfil", request, ("ok", "Contraseña cambiada"))


@router.post("/perfil/preferencias", include_in_schema=False)
async def preferencias(request: Request, s: Sesion = Depends(sesion)):
    """Recuerda pequeñas elecciones de pantalla (p. ej. el hotel elegido). Solo claves cortas conocidas."""
    f = await request.form()
    actuales = dict(s.usuario.preferencias or {})
    for clave in ("hotel", "vista_pisos"):
        if clave in f:
            actuales[clave] = str(f.get(clave))[:60]
    s.usuario.preferencias = json.loads(json.dumps(actuales))
    s.db.commit()
    return Response(status_code=204)


# ---- Doble factor -------------------------------------------------------------------------------------------

@router.get("/perfil/doble-factor", response_class=HTMLResponse)
def ver_2fa(request: Request, obligatorio: str = "", s: Sesion = Depends(sesion_sin_2fa)):
    u = s.usuario
    ctx = {"activo": u.totp_activo, "obligatorio": obligatorio == "1" or exige_2fa(u), "puede_quitar": not exige_2fa(u),
           "base": "base.html" if not (exige_2fa(u) and not u.totp_activo) else "base_simple.html"}
    if not u.totp_activo:
        semilla = descifrar(u.totp_secreto, "totp")
        if not semilla:
            semilla = nueva_semilla_totp()
            u.totp_secreto = cifrar(semilla, "totp")
            s.db.commit()
        ctx |= {"semilla": semilla, "qr": qr_datos(uri_totp(semilla, u.email, f"MAKeeping {s.tenant.nombre}"))}
    return plantillas.respuesta(request, "perfil/doble_factor.html", ctx)


def _codigos(s: Sesion) -> list[str]:
    s.db.execute(delete(CodigoRecuperacion).where(CodigoRecuperacion.tenant_id == s.tid, CodigoRecuperacion.usuario_id == s.uid))
    codigos = nuevos_codigos_recuperacion()
    for c in codigos:
        s.db.add(CodigoRecuperacion(tenant_id=s.tid, usuario_id=s.uid, huella=huella(c)))
    return codigos


@router.post("/perfil/doble-factor/activar", response_class=HTMLResponse)
def activar_2fa(request: Request, codigo: str = Form(""), s: Sesion = Depends(sesion_sin_2fa)):
    u = s.usuario
    if u.totp_activo:
        return redirigir("/perfil/doble-factor", request)
    if not comprobar_totp(descifrar(u.totp_secreto, "totp"), codigo):
        return redirigir("/perfil/doble-factor", request, ("peligro", "El código no es correcto: revisa la hora del móvil"))
    u.totp_activo = True
    codigos = _codigos(s)
    auditar(s, "doble_factor_activado", "usuario", u.id)
    s.db.commit()
    return plantillas.respuesta(request, "perfil/codigos.html", {"codigos": codigos, "base": "base.html"})


@router.post("/perfil/doble-factor/codigos", response_class=HTMLResponse)
def nuevos_codigos(request: Request, codigo: str = Form(""), s: Sesion = Depends(sesion)):
    if not s.usuario.totp_activo or not comprobar_totp(descifrar(s.usuario.totp_secreto, "totp"), codigo):
        return redirigir("/perfil/doble-factor", request, ("peligro", "El código no es correcto"))
    codigos = _codigos(s)
    auditar(s, "codigos_recuperacion_nuevos", "usuario", s.uid)
    s.db.commit()
    return plantillas.respuesta(request, "perfil/codigos.html", {"codigos": codigos, "base": "base.html"})


@router.post("/perfil/doble-factor/quitar")
def quitar_2fa(request: Request, codigo: str = Form(""), s: Sesion = Depends(sesion)):
    u = s.usuario
    if exige_2fa(u):
        raise HTTPException(403, "En tu cuenta el doble factor es obligatorio")
    if not comprobar_totp(descifrar(u.totp_secreto, "totp"), codigo):
        return redirigir("/perfil/doble-factor", request, ("peligro", "El código no es correcto"))
    u.totp_activo, u.totp_secreto = False, None
    s.db.execute(delete(CodigoRecuperacion).where(CodigoRecuperacion.tenant_id == s.tid, CodigoRecuperacion.usuario_id == s.uid))
    auditar(s, "doble_factor_quitado", "usuario", u.id)
    s.db.commit()
    return redirigir("/perfil", request, ("ok", "Doble factor desactivado"))


# ---- Avisos -------------------------------------------------------------------------------------------------

@router.get("/avisos", response_class=HTMLResponse)
def avisos(request: Request, s: Sesion = Depends(sesion)):
    lista = s.db.execute(select(Notificacion).where(Notificacion.tenant_id == s.tid, Notificacion.usuario_id == s.uid)
                         .order_by(Notificacion.creado.desc()).limit(100)).scalars().all()
    return plantillas.respuesta(request, "perfil/avisos.html", {"lista": lista})


@router.post("/avisos/{aid}/abrir")
def abrir_aviso(aid: str, request: Request, s: Sesion = Depends(sesion)):
    try:
        ident = uuid.UUID(aid)
    except ValueError:
        raise HTTPException(404) from None
    n = s.db.execute(select(Notificacion).where(Notificacion.tenant_id == s.tid, Notificacion.usuario_id == s.uid,
                                                Notificacion.id == ident)).scalar_one_or_none()
    if n is None:
        raise HTTPException(404)
    n.leida = True
    s.db.commit()
    destino = n.enlace if n.enlace.startswith("/") and not n.enlace.startswith("//") else "/avisos"
    return redirigir(destino, request)


@router.post("/avisos/leidos")
def todos_leidos(request: Request, s: Sesion = Depends(sesion)):
    s.db.execute(update(Notificacion).where(Notificacion.tenant_id == s.tid, Notificacion.usuario_id == s.uid,
                                            Notificacion.leida.is_(False)).values(leida=True))
    s.db.commit()
    return redirigir("/avisos", request, ("ok", "Todos los avisos marcados como leídos"))
