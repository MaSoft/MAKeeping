"""Incidencias: alta (web y aplicación móvil) y foto sin metadatos."""

from __future__ import annotations

import io
import uuid

from app.config import ajustes
from app.modelos import DESTINOS, Habitacion, Hotel, Incidencia
from app.permisos import ROLES_GOBERNANZA
from app.servicios import pisos as psvc
from app.servicios.comun import auditar, con_rol, notificar_varios, siguiente_numero

FOTO_MAX = 12 * 1024 * 1024
FOTO_LADO = 1600
# Quién recibe el aviso de una incidencia nueva según su destino.
ROLES_DESTINO = {"mantenimiento": ("mantenimiento",), "valet": ("valet",), "lenceria": ("lenceria",),
                 "pisos": ("gobernanta", "subgobernanta"), "recepcion": ("recepcion",)}
# Quién puede marcar que una avería deja la habitación fuera de orden.
ROLES_BLOQUEAN = (*ROLES_GOBERNANZA, "mantenimiento", "camarera")


class ErrorIncidencia(ValueError):
    pass


def guardar_foto(tenant_id, datos: bytes) -> str:
    """Valida que es una imagen y la vuelve a guardar en JPEG reducido y SIN metadatos (quita la ubicación GPS del móvil)."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if len(datos) > FOTO_MAX:
        raise ErrorIncidencia("La foto es demasiado grande (máximo 12 MB)")
    try:
        img = Image.open(io.BytesIO(datos))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ErrorIncidencia("El archivo no es una imagen válida") from e
    if img.width * img.height > 60_000_000:
        raise ErrorIncidencia("La imagen es demasiado grande")
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((FOTO_LADO, FOTO_LADO))
    carpeta = ajustes().almacen_ruta / str(tenant_id) / "incidencias"
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = f"{uuid.uuid4().hex}.jpg"
    img.save(carpeta / nombre, "JPEG", quality=82, optimize=True)
    return f"{tenant_id}/incidencias/{nombre}"


def crear(s, hotel: Hotel, hab: Habitacion | None, lugar: str, destino: str, descripcion: str, urgente: bool, bloquea: bool,
          foto: bytes | None) -> Incidencia:
    descripcion = (descripcion or "").strip()
    lugar = (lugar or "").strip()[:120]
    if destino not in DESTINOS or len(descripcion) < 3:
        raise ErrorIncidencia("Indica a quién va y qué pasa")
    if hab is None and not lugar:
        raise ErrorIncidencia("Indica la habitación o el lugar")
    ruta_foto = guardar_foto(s.tid, foto) if foto else None
    bloquea = bool(bloquea) and hab is not None and s.rol in ROLES_BLOQUEAN
    i = Incidencia(tenant_id=s.tid, numero=siguiente_numero(s.db, s.tid, "incidencia"), hotel_id=hotel.id, habitacion_id=hab.id if hab else None,
                   lugar=lugar, destino=destino, descripcion=descripcion[:1000], urgente=bool(urgente), bloquea=bloquea, foto_ruta=ruta_foto,
                   creado_por_id=s.uid)
    s.db.add(i)
    s.db.flush()
    if hab is not None and bloquea:
        psvc.actualizar_bloqueo(s.db, s.tenant, hab)
    donde = f"Habitación {hab.numero}" if hab else lugar
    notificar_varios(s.db, s.tenant, con_rol(s.db, s.tid, ROLES_DESTINO[destino], hotel.id), f"Incidencia {i.numero}: {donde}",
                     descripcion[:200], f"/incidencias/{i.id}", excepto=s.uid, urgente=i.urgente)
    auditar(s, "incidencia_nueva", "incidencia", i.id, numero=i.numero, destino=destino)
    return i
