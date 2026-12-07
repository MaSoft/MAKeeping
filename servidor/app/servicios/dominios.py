"""Dominios de cada empresa. Un nombre lo pueden SOLICITAR varias, pero solo una lo tiene VERIFICADO (índice único
parcial): se lo queda la primera que demuestra que es suyo con un registro TXT en su DNS. Nunca se marca a mano."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ajustes
from app.modelos import Dominio, Tenant

HOST = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
PREFIJO_TXT = "_makeeping"


def normalizar(host: str) -> str:
    return (host or "").strip().lower().rstrip(".")


def valido(host: str) -> bool:
    return bool(HOST.match(host)) or host == "localhost"


def de_la_plataforma(host: str) -> bool:
    """Subdominio del dominio de la plataforma (hotel.pisos.miempresa.es): su DNS es de quien instaló MAKeeping, así que
    queda verificado al darlo de alta, sin registro TXT. Es lo que permite instalaciones en la red local, sin DNS público."""
    return host.endswith("." + ajustes().plataforma_host)


def url_base(db: Session, tenant: Tenant) -> str:
    """Dirección para los enlaces (invitaciones): el dominio principal verificado, o el primero que tenga."""
    d = db.execute(select(Dominio).where(Dominio.tenant_id == tenant.id).order_by(
        Dominio.verificado.desc(), Dominio.principal.desc(), Dominio.creado)).scalars().first()
    host = d.host if d else ajustes().plataforma_host
    return f"{ajustes().esquema_publico}://{host}"


def registro_txt(d: Dominio) -> tuple[str, str]:
    """(nombre, valor) del registro TXT que demuestra que el dominio es de la empresa."""
    return f"{PREFIJO_TXT}.{d.host}", f"makeeping-verificacion={d.token_verificacion}"


def comprobar_dns(d: Dominio) -> tuple[bool, str]:
    """Consulta el TXT en el DNS público. (verificado, explicación)."""
    import dns.exception
    import dns.resolver
    nombre, valor = registro_txt(d)
    try:
        respuesta = dns.resolver.resolve(nombre, "TXT", lifetime=8)
    except dns.resolver.NXDOMAIN:
        return False, f"No existe el registro {nombre}"
    except (dns.resolver.NoAnswer, dns.resolver.NoNameservers):
        return False, f"{nombre} no tiene registros TXT"
    except dns.exception.Timeout:
        return False, "El DNS no ha respondido a tiempo: prueba en unos minutos"
    textos = {b"".join(r.strings).decode("utf-8", "ignore") for r in respuesta}
    return (valor in textos), ("Verificado" if valor in textos else f"El TXT de {nombre} no contiene «{valor}»")
