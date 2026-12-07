"""Empresa por dominio y persona de la sesión (dependencias de FastAPI).

El dominio de la petición decide la empresa (tabla ``dominios``). Toda la sesión de base de datos de la petición queda
fijada a esa empresa (RLS). La persona sale de la cookie de sesión y debe ser de esa misma empresa.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bd import fijar_tenant, get_db
from app.config import ajustes
from app.modelos import Dominio, Hotel, Tenant, Usuario
from app.permisos import exige_2fa
from app.seguridad.sesiones import COOKIE_SESION, emitido_antes_de, leer_token, nombre_cookie, ultima_actividad

MARGEN_INACTIVIDAD = 120


class NecesitaLogin(Exception):
    def __init__(self, siguiente: str = "/"):
        self.siguiente = siguiente


class NecesitaDobleFactor(Exception):
    pass


class DominioDesconocido(Exception):
    pass


def host_de(request: Request) -> str:
    return (request.headers.get("host") or "").split(":")[0].strip().lower().rstrip(".")


def tenant_actual(request: Request, db: Session = Depends(get_db)) -> Tenant:
    host = host_de(request)
    d = db.execute(select(Dominio).where(Dominio.host == host).order_by(Dominio.verificado.desc())).scalars().first()
    if d is None or (ajustes().produccion and not d.verificado):
        raise DominioDesconocido()
    tenant = db.get(Tenant, d.tenant_id)
    if tenant is None or not tenant.activo:
        raise DominioDesconocido()
    fijar_tenant(db, tenant.id)
    request.state.tenant = tenant
    return tenant


@dataclass
class Sesion:
    usuario: Usuario
    tenant: Tenant
    db: Session
    ip: str | None
    extra: dict = field(default_factory=dict)

    @property
    def rol(self) -> str:
        return self.usuario.rol

    @property
    def uid(self) -> uuid.UUID:
        return self.usuario.id

    @property
    def tid(self) -> uuid.UUID:
        return self.tenant.id

    def hoteles(self) -> list[Hotel]:
        """Hoteles que puede ver: el suyo o, si no tiene uno fijo, todos los activos de la empresa."""
        if "hoteles" not in self.extra:
            q = select(Hotel).where(Hotel.tenant_id == self.tid, Hotel.activo.is_(True))
            if self.usuario.hotel_id:
                q = q.where(Hotel.id == self.usuario.hotel_id)
            self.extra["hoteles"] = list(self.db.execute(q.order_by(Hotel.nombre)).scalars())
        return self.extra["hoteles"]

    def hotel(self, hotel_id: str | uuid.UUID | None = None) -> Hotel:
        """El hotel pedido si lo puede ver; sin pedir ninguno, el último elegido o el primero. 404 si no tiene ninguno."""
        lista = self.hoteles()
        if not lista:
            raise HTTPException(404, "Todavía no hay ningún hotel dado de alta")
        buscado = str(hotel_id or (self.usuario.preferencias or {}).get("hotel") or "")
        return next((h for h in lista if str(h.id) == buscado), lista[0])


def ip_de(request: Request) -> str | None:
    return request.client.host if request.client else None


def _leer_sesion(request: Request, db: Session, tenant: Tenant) -> Sesion | None:
    datos = leer_token(request.cookies.get(nombre_cookie(COOKIE_SESION)), "usuario")
    if not datos or datos.get("tid") != str(tenant.id):
        return None
    try:
        usuario = db.get(Usuario, uuid.UUID(datos["sub"]))
    except (ValueError, KeyError):
        return None
    if usuario is None or not usuario.activo or usuario.tenant_id != tenant.id:
        return None
    if emitido_antes_de(datos, usuario.sesiones_validas_desde):
        return None
    from app.ajustes_empresa import inactividad
    limite, _aviso = inactividad(tenant, usuario.rol)
    if limite and "act" in datos and datetime.now(timezone.utc).timestamp() - ultima_actividad(datos) > limite + MARGEN_INACTIVIDAD:
        request.state.sesion_caducada = True
        return None
    s = Sesion(usuario=usuario, tenant=tenant, db=db, ip=ip_de(request))
    request.state.sesion = s
    request.state.sesion_token = datos
    return s


def sesion_opcional(request: Request, db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)) -> Sesion | None:
    return _leer_sesion(request, db, tenant)


def sesion_sin_2fa(request: Request, db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)) -> Sesion:
    s = _leer_sesion(request, db, tenant)
    if s is None:
        raise NecesitaLogin(request.url.path)
    return s


def sesion(s: Sesion = Depends(sesion_sin_2fa)) -> Sesion:
    if exige_2fa(s.usuario) and not s.usuario.totp_activo:
        raise NecesitaDobleFactor()
    return s


def requiere(*roles: str):
    def _dep(s: Sesion = Depends(sesion)) -> Sesion:
        if s.rol not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No tienes permiso para esto")
        return s

    return _dep
