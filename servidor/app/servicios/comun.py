"""Auditoría, avisos dentro de la aplicación y numeración correlativa."""

from __future__ import annotations

import base64
import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modelos import Auditoria, Contador, Notificacion, Tenant, Usuario


def auditar(s, accion: str, objeto: str = "", objeto_id="", **detalle) -> None:
    s.db.add(Auditoria(tenant_id=s.tid, usuario_id=s.uid, usuario_nombre=s.usuario.nombre, accion=accion, objeto=objeto,
                       objeto_id=str(objeto_id or ""), detalle={k: str(v) for k, v in detalle.items()}, ip=s.ip))


def auditar_sin_sesion(db: Session, tenant_id, accion: str, usuario: Usuario | None = None, ip: str | None = None, **detalle) -> None:
    db.add(Auditoria(tenant_id=tenant_id, usuario_id=usuario.id if usuario else None, usuario_nombre=usuario.nombre if usuario else "",
                     accion=accion, detalle={k: str(v) for k, v in detalle.items()}, ip=ip))


def notificar(db: Session, tenant: Tenant, usuario: Usuario | None, titulo: str, texto: str = "", enlace: str = "",
              urgente: bool = False) -> None:
    if usuario is None or not usuario.activo:
        return
    db.add(Notificacion(tenant_id=tenant.id, usuario_id=usuario.id, titulo=titulo[:160], texto=(texto or "")[:500],
                        enlace=enlace[:300], urgente=urgente))


def notificar_varios(db: Session, tenant: Tenant, usuarios, titulo: str, texto: str = "", enlace: str = "", excepto=None,
                     urgente: bool = False) -> None:
    vistos: set = set()
    for u in usuarios:
        if u is None or u.id == excepto or u.id in vistos:
            continue
        vistos.add(u.id)
        notificar(db, tenant, u, titulo, texto, enlace, urgente)


def con_rol(db: Session, tenant_id, roles, hotel_id=None) -> list[Usuario]:
    """Personas activas con esos roles (del hotel indicado o sin hotel fijo)."""
    q = select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.activo.is_(True), Usuario.rol.in_(tuple(roles)))
    if hotel_id is not None:
        q = q.where((Usuario.hotel_id == hotel_id) | Usuario.hotel_id.is_(None))
    return list(db.execute(q.order_by(Usuario.nombre)).scalars())


def siguiente_numero(db: Session, tenant_id: uuid.UUID, clave: str) -> int:
    """Número correlativo sin huecos por concurrencia: bloqueo de la fila del contador en la transacción."""
    db.execute(text("select pg_advisory_xact_lock(hashtext(:k))"), {"k": f"contador:{tenant_id}:{clave}"})
    c = db.execute(select(Contador).where(Contador.tenant_id == tenant_id, Contador.clave == clave)).scalar_one_or_none()
    if c is None:
        c = Contador(tenant_id=tenant_id, clave=clave, valor=0)
        db.add(c)
    c.valor += 1
    db.flush()
    return c.valor


def qr_datos(texto: str) -> str:
    """Código QR como imagen SVG en data: (sin servicios externos)."""
    import io

    import segno
    buf = io.BytesIO()
    segno.make(texto, error="m").save(buf, kind="svg", scale=5, border=2)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
