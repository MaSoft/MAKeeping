"""Motor de plantillas y utilidades de las páginas (fechas DD/MM/AAAA y hora aparte, en la zona de la empresa)."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeSerializer

from app.config import ajustes
from app.modelos import (
    BLOQUEOS, DESTINOS, ESTADOS_INCIDENCIA, ESTADOS_OBJETO, ESTADOS_SERVICIO, LIMPIEZA, OCUPACION, PRIORIDADES, TIPOS_EMPRESA,
    TIPOS_SERVICIO,
)
from app.permisos import NOMBRES_ROL, ROLES_CARGA, ROLES_RECEPCION, es_gobernanza, gestiona_jornada
from app.seguridad.sesiones import guardar_csrf_si_nuevo, token_csrf
from app.version import VERSION

RAIZ = Path(__file__).resolve().parent
ESTATICOS = RAIZ / "estaticos"


def zona(tenant) -> ZoneInfo:
    try:
        return ZoneInfo(getattr(tenant, "zona_horaria", None) or "Europe/Madrid")
    except Exception:  # noqa: BLE001
        return ZoneInfo("Europe/Madrid")


def _zona(request: Request | None) -> ZoneInfo:
    return zona(getattr(getattr(request, "state", None), "tenant", None) if request is not None else None)


def _local(valor: datetime, z: ZoneInfo) -> datetime:
    if valor.tzinfo is None:
        valor = valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(z)


def hoy_local(tenant) -> date:
    return datetime.now(timezone.utc).astimezone(zona(tenant)).date()


def duracion(minutos: int | float | None) -> str:
    m = int(minutos or 0)
    if m < 60:
        return f"{m} min"
    h, r = divmod(m, 60)
    return f"{h} h" if r == 0 else f"{h} h {r:02d} min"


@lru_cache(maxsize=None)
def estatico(ruta: str) -> str:
    """URL con la huella del contenido: al cambiar el archivo, el navegador no usa la copia vieja."""
    try:
        h = hashlib.sha256((ESTATICOS / ruta).read_bytes()).hexdigest()[:12]
    except OSError:
        return f"/estaticos/{ruta}"
    return f"/estaticos/{ruta}?v={h}"


COOKIE_FLASH = "mk_flash"


def _firma_flash() -> URLSafeSerializer:
    return URLSafeSerializer(ajustes().app_secret_key, salt="makeeping-flash")


def avisar(resp, tipo: str, texto: str):
    """Mensaje para la página siguiente. Firmado: nadie puede inyectar textos."""
    resp.set_cookie(COOKIE_FLASH, _firma_flash().dumps([tipo, texto[:300]]), max_age=60, httponly=True,
                    secure=ajustes().produccion, samesite="lax", path="/")
    return resp


def _leer_flash(request: Request) -> list[tuple[str, str]]:
    valor = request.cookies.get(COOKIE_FLASH)
    if not valor:
        return []
    try:
        tipo, texto = _firma_flash().loads(valor)
        return [(tipo if tipo in ("ok", "info", "aviso", "peligro") else "info", str(texto))]
    except (BadSignature, ValueError, TypeError):
        return []


class Plantillas(Jinja2Templates):
    def respuesta(self, request: Request, nombre: str, contexto: dict | None = None, estado: int = 200) -> HTMLResponse:
        ctx = dict(contexto or {})
        s = getattr(request.state, "sesion", None)
        ctx.setdefault("sesion", s)
        ctx.setdefault("tenant", getattr(request.state, "tenant", None))
        flash = _leer_flash(request)
        ctx["avisos_pagina"] = list(ctx.get("avisos_pagina") or []) + flash
        ctx["csrf"] = token_csrf(request)
        if s is not None:
            from app.ajustes_empresa import inactividad
            ctx.setdefault("inactividad", inactividad(s.tenant, s.usuario.rol))
            if "menu" not in ctx:
                from app.servicios.menu import menu_de
                ctx["menu"] = menu_de(s)
        ctx.setdefault("menu", {})
        resp = self.TemplateResponse(request, nombre, ctx, status_code=estado)
        guardar_csrf_si_nuevo(request, resp)
        if flash:
            resp.delete_cookie(COOKIE_FLASH, path="/")
        return resp


def crear() -> Plantillas:
    p = Plantillas(directory=str(RAIZ / "plantillas"))
    env = p.env
    env.globals.update(
        estatico=estatico, VERSION=VERSION, NOMBRES_ROL=NOMBRES_ROL, es_gobernanza=es_gobernanza, gestiona_jornada=gestiona_jornada,
        ROLES_RECEPCION=ROLES_RECEPCION, ROLES_CARGA=ROLES_CARGA, TIPOS_SERVICIO=TIPOS_SERVICIO, ESTADOS_SERVICIO=ESTADOS_SERVICIO, OCUPACION=OCUPACION,
        LIMPIEZA=LIMPIEZA, BLOQUEOS=BLOQUEOS, PRIORIDADES=PRIORIDADES, DESTINOS=DESTINOS, ESTADOS_INCIDENCIA=ESTADOS_INCIDENCIA,
        ESTADOS_OBJETO=ESTADOS_OBJETO, TIPOS_EMPRESA=TIPOS_EMPRESA, ahora=lambda: datetime.now(timezone.utc))

    def _fecha(valor, request=None, vacio="—"):
        if not valor:
            return vacio
        if isinstance(valor, datetime):
            return _local(valor, _zona(request)).strftime("%d/%m/%Y")
        return valor.strftime("%d/%m/%Y")

    def _hora(valor, request=None, vacio=""):
        return _local(valor, _zona(request)).strftime("%H:%M") if valor else vacio

    def _fecha_iso(valor, request=None):
        if not valor:
            return ""
        if isinstance(valor, datetime):
            return _local(valor, _zona(request)).strftime("%Y-%m-%d")
        return valor.isoformat()

    def _hace(valor, request=None):
        if not valor:
            return ""
        m = int((datetime.now(timezone.utc) - _local(valor, timezone.utc)).total_seconds()) // 60
        if m < 1:
            return "ahora"
        if m < 60:
            return f"hace {m} min"
        if m < 1440:
            return f"hace {m // 60} h"
        return f"hace {m // 1440} d"

    env.filters.update(fecha=_fecha, hora=_hora, fecha_iso=_fecha_iso, duracion=duracion, hace=_hace)
    return p


plantillas = crear()


def redirigir(url: str, request: Request | None = None, aviso: tuple[str, str] | None = None) -> RedirectResponse | HTMLResponse:
    """Redirección que también funciona en peticiones htmx (HX-Redirect), con mensaje opcional (tipo, texto)."""
    if request is not None and request.headers.get("hx-request"):
        r = HTMLResponse("", status_code=200)
        r.headers["HX-Redirect"] = url
    else:
        r = RedirectResponse(url, status_code=303)
    if aviso:
        avisar(r, *aviso)
    return r


def local_a_utc(texto_fecha: str, texto_hora: str, request: Request) -> datetime | None:
    try:
        d = datetime.strptime(f"{texto_fecha.strip()} {texto_hora.strip() or '00:00'}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    return d.replace(tzinfo=_zona(request)).astimezone(timezone.utc)


def volver(request: Request, defecto: str) -> str:
    """Página desde la que se envió el formulario (solo rutas propias)."""
    from urllib.parse import urlsplit
    partes = urlsplit(request.headers.get("referer") or "")
    ruta = partes.path + (("?" + partes.query) if partes.query else "")
    return ruta if ruta.startswith("/") and not ruta.startswith("//") else defecto
