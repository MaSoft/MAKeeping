"""Aviso legal, privacidad y cookies de cada empresa, con sus datos legales.

Fuentes comprobadas (16/10/2026, para MASupport, mismos artículos): LSSI art. 10.1 y 22.2 (BOE-A-2002-13758); RGPD arts.
6.1.b, 6.1.c, 13, 15-22, 28 (DOUE L 119, 4/5/2016); LOPDGDD art. 32 (BOE-A-2018-16673); ET art. 34.9 (BOE-A-2015-11430).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.contexto import Sesion, sesion_opcional, tenant_actual
from app.modelos import Tenant
from app.web import plantillas

router = APIRouter(prefix="/legal")

COOKIES = [
    ("mas_sesion", "Mantener la sesión iniciada", "Hasta 10 horas o al cerrar sesión"),
    ("mas_pre2fa", "Paso intermedio del doble factor", "5 minutos"),
    ("mas_csrf", "Proteger los formularios frente a envíos falsificados", "12 horas"),
    ("mk_flash", "Mostrar un mensaje tras una acción («Guardado»)", "1 minuto"),
    ("fichaje_omitido", "No volver a preguntar hoy si quieres fichar, tras pulsar «Ahora no»", "1 día"),
    ("mas_tema", "Recordar el tema claro u oscuro elegido", "1 año"),
    ("mas_jornada_tiempo", "Recordar si se muestra el tiempo de la jornada junto al reloj (almacenamiento local del navegador)",
     "Hasta que se borren los datos del navegador"),
]


def _ctx(s: Sesion | None, tenant: Tenant) -> dict:
    d = tenant.datos_legales or {}
    return {"d": d, "completo": all(d.get(c) for c in ("razon_social", "nif", "domicilio", "email")),
            "base": "base.html" if s is not None else "legal/base_publica.html"}


@router.get("/aviso", response_class=HTMLResponse)
def aviso(request: Request, tenant: Tenant = Depends(tenant_actual), s: Sesion | None = Depends(sesion_opcional)):
    return plantillas.respuesta(request, "legal/aviso.html", _ctx(s, tenant))


@router.get("/privacidad", response_class=HTMLResponse)
def privacidad(request: Request, tenant: Tenant = Depends(tenant_actual), s: Sesion | None = Depends(sesion_opcional)):
    return plantillas.respuesta(request, "legal/privacidad.html", _ctx(s, tenant))


@router.get("/cookies", response_class=HTMLResponse)
def cookies(request: Request, tenant: Tenant = Depends(tenant_actual), s: Sesion | None = Depends(sesion_opcional)):
    return plantillas.respuesta(request, "legal/cookies.html", _ctx(s, tenant) | {"cookies": COOKIES})
