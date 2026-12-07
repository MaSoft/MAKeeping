"""Modelo de datos de MAKeeping.

Tablas de PLATAFORMA (sin RLS): empresas (``tenants``), sus dominios y los superadministradores.
Todas las demás llevan ``tenant_id`` y están protegidas por RLS (ver migración inicial y ``TABLAS_EMPRESA``).
Fechas con zona (UTC en la base de datos); en pantalla, la zona de la empresa. El «día de trabajo» de pisos es una fecha
local (``date``), no un instante.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.bd import Base


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _tenant() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)


def _creado() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=ahora, nullable=False)


# ================================================================ PLATAFORMA =====================================

TIPOS_EMPRESA = {"hotel": "Hotel o cadena hotelera", "externa": "Empresa externa de limpieza"}
ZONAS = {"Europe/Madrid": "Península y Baleares", "Atlantic/Canary": "Canarias"}


class Tenant(Base):
    """Empresa cliente de MAKeeping: un hotel o cadena (personal propio) o una empresa externa que da el servicio de
    pisos en hoteles de sus clientes. Mismas tablas; cambian algunos textos."""
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = _id()
    nombre: Mapped[str] = mapped_column(String(160))
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    tipo: Mapped[str] = mapped_column(String(10), default="hotel", server_default="hotel")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    zona_horaria: Mapped[str] = mapped_column(String(40), default="Europe/Madrid")
    # Ajustes de la empresa (minutos de referencia, jornada, tope, revisión…). Ver app/ajustes_empresa.py.
    ajustes: Mapped[dict] = mapped_column(JSON, default=dict)
    # LSSI art. 10.1: datos para el aviso legal (razón social, NIF, domicilio, correo…).
    datos_legales: Mapped[dict] = mapped_column(JSON, default=dict)
    color: Mapped[str] = mapped_column(String(9), default="#1a3a5c")
    creado: Mapped[datetime] = _creado()


class Dominio(Base):
    __tablename__ = "dominios"
    __table_args__ = (Index("uq_dominio_verificado", "host", unique=True, postgresql_where=text("verificado")),
                      UniqueConstraint("tenant_id", "host", name="uq_dominio_empresa"))
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    host: Mapped[str] = mapped_column(String(253), index=True)
    verificado: Mapped[bool] = mapped_column(Boolean, default=False)
    token_verificacion: Mapped[str] = mapped_column(String(64))
    principal: Mapped[bool] = mapped_column(Boolean, default=False)
    creado: Mapped[datetime] = _creado()


class SuperAdmin(Base):
    __tablename__ = "superadmins"
    id: Mapped[uuid.UUID] = _id()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(100))
    totp_secreto: Mapped[str | None] = mapped_column(Text)
    totp_activo: Mapped[bool] = mapped_column(Boolean, default=False)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    sesiones_validas_desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado: Mapped[datetime] = _creado()


class AuditoriaPlataforma(Base):
    __tablename__ = "auditoria_plataforma"
    id: Mapped[uuid.UUID] = _id()
    superadmin_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    accion: Mapped[str] = mapped_column(String(60))
    detalle: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str | None] = mapped_column(String(45))
    creado: Mapped[datetime] = _creado()


# ================================================================ APLICACIÓN MÓVIL ===============================
# Igual que MASupport: token por dispositivo (solo se guarda su huella), código QR de un uso y operaciones idempotentes.

class TokenDispositivo(Base):
    __tablename__ = "tokens_dispositivo"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(80))
    prefijo: Mapped[str] = mapped_column(String(16), index=True)
    hash: Mapped[str] = mapped_column(String(64))
    ultimo_uso: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocado: Mapped[bool] = mapped_column(Boolean, default=False)
    creado: Mapped[datetime] = _creado()


class CodigoVinculacion(Base):
    __tablename__ = "codigos_vinculacion"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"))
    hash: Mapped[str] = mapped_column(String(64), index=True)
    caduca: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usado: Mapped[bool] = mapped_column(Boolean, default=False)


class OperacionApi(Base):
    """Idempotencia de la APK: una operación repetida (reintento sin cobertura) no se aplica dos veces."""
    __tablename__ = "operaciones_api"
    __table_args__ = (UniqueConstraint("tenant_id", "usuario_id", "clave", name="uq_operacion_api"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"))
    clave: Mapped[str] = mapped_column(String(80))
    respuesta: Mapped[dict] = mapped_column(JSON, default=dict)
    creado: Mapped[datetime] = _creado()


# ================================================================ HOTELES ========================================

class Hotel(Base):
    """Establecimiento. En una empresa externa, cada hotel en el que da servicio."""
    __tablename__ = "hoteles"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    nombre: Mapped[str] = mapped_column(String(160))
    direccion: Mapped[str] = mapped_column(String(300), default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado: Mapped[datetime] = _creado()


class Planta(Base):
    __tablename__ = "plantas"
    __table_args__ = (UniqueConstraint("hotel_id", "nombre", name="uq_planta_hotel"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(60))
    orden: Mapped[int] = mapped_column(Integer, default=0)


class Seccion(Base):
    """Zona de trabajo (un bloque, media planta, un ala). El reparto la usa para no mandar a nadie de una punta a otra."""
    __tablename__ = "secciones"
    __table_args__ = (UniqueConstraint("hotel_id", "nombre", name="uq_seccion_hotel"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(60))
    orden: Mapped[int] = mapped_column(Integer, default=0)


class TipoHabitacion(Base):
    """Tipo de habitación con su factor de carga (una suite cuesta más que una individual)."""
    __tablename__ = "tipos_habitacion"
    __table_args__ = (UniqueConstraint("tenant_id", "nombre", name="uq_tipo_hab"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    nombre: Mapped[str] = mapped_column(String(60))
    # Porcentaje sobre los minutos de referencia del servicio: 100 = normal, 150 = suite.
    factor: Mapped[int] = mapped_column(Integer, default=100)
    camas: Mapped[int] = mapped_column(Integer, default=2)


OCUPACION = {"vacia": "Vacía", "ocupada": "Ocupada"}
LIMPIEZA = {"sucia": "Sucia", "en_curso": "En limpieza", "limpia": "Limpia", "revisada": "Revisada"}
BLOQUEOS = {"": "", "fuera_servicio": "Fuera de servicio", "fuera_orden": "Fuera de orden"}


class Habitacion(Base):
    __tablename__ = "habitaciones"
    __table_args__ = (UniqueConstraint("hotel_id", "numero", name="uq_habitacion_hotel"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"), index=True)
    planta_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("plantas.id", ondelete="SET NULL"))
    seccion_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("secciones.id", ondelete="SET NULL"))
    tipo_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("tipos_habitacion.id", ondelete="SET NULL"))
    numero: Mapped[str] = mapped_column(String(12))
    # Orden de recorrido dentro de la planta (por defecto, el número).
    orden: Mapped[int] = mapped_column(Integer, default=0)
    ocupacion: Mapped[str] = mapped_column(String(8), default="vacia")
    limpieza: Mapped[str] = mapped_column(String(10), default="revisada")
    bloqueo: Mapped[str] = mapped_column(String(16), default="")
    bloqueo_motivo: Mapped[str] = mapped_column(String(300), default="")
    # Última limpieza terminada: una vacía se repasa cada N días; si lleva más de M sin uso, se deja correr el agua.
    ultima_limpieza: Mapped[date | None] = mapped_column(Date)
    notas: Mapped[str] = mapped_column(String(300), default="")
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, onupdate=ahora)


# ================================================================ USUARIOS =======================================

class Usuario(Base):
    """Personal de la empresa (y, en una externa, el personal del hotel cliente que necesite entrar, p. ej. recepción)."""
    __tablename__ = "usuarios"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_usuario_email"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    email: Mapped[str] = mapped_column(String(254))
    nombre: Mapped[str] = mapped_column(String(120))
    telefono: Mapped[str] = mapped_column(String(40), default="")
    rol: Mapped[str] = mapped_column(String(20))
    # Hotel en el que trabaja. None = todos los de la empresa (dirección, gobernanta general…).
    hotel_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="SET NULL"))
    # Sección habitual: el reparto se la da primero si está libre.
    seccion_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("secciones.id", ondelete="SET NULL"))
    password_hash: Mapped[str | None] = mapped_column(String(100))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    registra_jornada: Mapped[bool] = mapped_column(Boolean, default=True)
    # Horas semanales de su contrato (40 = jornada completa). El cuadrante no le pone más.
    horas_semana: Mapped[int] = mapped_column(Integer, default=40, server_default="40")
    totp_secreto: Mapped[str | None] = mapped_column(Text)
    totp_activo: Mapped[bool] = mapped_column(Boolean, default=False)
    exige_2fa: Mapped[bool | None] = mapped_column(Boolean)
    preferencias: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    sesiones_validas_desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_acceso: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado: Mapped[datetime] = _creado()


class CodigoRecuperacion(Base):
    __tablename__ = "codigos_recuperacion"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    huella: Mapped[str] = mapped_column(String(64))
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TokenAcceso(Base):
    """Enlaces de un solo uso: invitación (poner la contraseña) y recuperación. Solo se guarda la huella."""
    __tablename__ = "tokens_acceso"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))  # invitacion | recuperacion
    huella: Mapped[str] = mapped_column(String(64), unique=True)
    caduca: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado: Mapped[datetime] = _creado()


class Notificacion(Base):
    __tablename__ = "notificaciones"
    __table_args__ = (Index("ix_notif_usuario", "tenant_id", "usuario_id", "leida"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"))
    titulo: Mapped[str] = mapped_column(String(160))
    texto: Mapped[str] = mapped_column(String(500), default="")
    enlace: Mapped[str] = mapped_column(String(300), default="")
    urgente: Mapped[bool] = mapped_column(Boolean, default=False)
    leida: Mapped[bool] = mapped_column(Boolean, default=False)
    creado: Mapped[datetime] = _creado()


class Auditoria(Base):
    __tablename__ = "auditoria"
    __table_args__ = (Index("ix_auditoria_creado", "tenant_id", "creado"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    usuario_nombre: Mapped[str] = mapped_column(String(160), default="")
    accion: Mapped[str] = mapped_column(String(60))
    objeto: Mapped[str] = mapped_column(String(40), default="")
    objeto_id: Mapped[str] = mapped_column(String(40), default="")
    detalle: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str | None] = mapped_column(String(45))
    creado: Mapped[datetime] = _creado()


# ================================================================ TRABAJO DEL DÍA ================================

# Tipos de servicio de pisos. «salida_entrada»: sale un cliente y entra otro el mismo día (cuenta como salida y como llegada).
TIPOS_SERVICIO = {
    "salida": "Salida",
    "salida_entrada": "Salida con entrada",
    "cliente": "Cliente (repaso)",
    "llegada": "Llegada",
    "vacia": "Vacía (repaso)",
    "fondo": "Limpieza a fondo",
}
ESTADOS_SERVICIO = {
    "pendiente": "Pendiente",
    "en_curso": "En curso",
    "hecha": "Hecha",
    "revisada": "Revisada",
    "repasar": "A repasar",
    "no_molestar": "No molestar",
    "rechaza": "Rechaza el servicio",
    "durmio_fuera": "No durmió",
    "anulada": "Anulada",
}
# Estados en los que la habitación ya no espera nada de la camarera ese día.
TERMINADOS = ("hecha", "revisada", "rechaza", "durmio_fuera", "anulada")
PRIORIDADES = {0: "Normal", 1: "Preferente", 2: "Urgente"}


class Servicio(Base):
    """Lo que hay que hacer en una habitación un día (una fila por habitación y día)."""
    __tablename__ = "servicios"
    __table_args__ = (UniqueConstraint("habitacion_id", "fecha", name="uq_servicio_dia"),
                      Index("ix_servicio_hotel_fecha", "tenant_id", "hotel_id", "fecha"))
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    habitacion_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("habitaciones.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    tipo: Mapped[str] = mapped_column(String(16))
    estado: Mapped[str] = mapped_column(String(14), default="pendiente")
    prioridad: Mapped[int] = mapped_column(Integer, default=0)
    vip: Mapped[bool] = mapped_column(Boolean, default=False)
    # Salida: recepción confirma que el cliente ya se ha ido (hasta entonces no se puede empezar).
    salida_hecha: Mapped[bool] = mapped_column(Boolean, default=False)
    hora_llegada: Mapped[str] = mapped_column(String(5), default="")  # «HH:MM» prevista del cliente que entra
    notas: Mapped[str] = mapped_column(String(500), default="")  # de recepción o gobernanta para la camarera
    asignado_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"), index=True)
    # Carga de referencia para el reparto (minutos del tipo × factor de la habitación) y el extra que pide la camarera
    # cuando la encuentra en mal estado. Es para PLANIFICAR, no para cronometrar a nadie.
    minutos: Mapped[int] = mapped_column(Integer, default=0)
    minutos_extra: Mapped[int] = mapped_column(Integer, default=0)
    motivo_extra: Mapped[str] = mapped_column(String(200), default="")
    inicio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hecho_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    # Revisión obligatoria (salidas, VIP) o por sorteo diario.
    revisar: Mapped[bool] = mapped_column(Boolean, default=False)
    observaciones: Mapped[str] = mapped_column(String(500), default="")  # de la camarera al terminar
    creado: Mapped[datetime] = _creado()
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, onupdate=ahora)


class Jornada(Base):
    """Quién trabaja en pisos un día en un hotel (lo que el reparto tiene en cuenta). En la 0.2.0 sale del cuadrante."""
    __tablename__ = "jornadas_pisos"
    __table_args__ = (UniqueConstraint("hotel_id", "fecha", "usuario_id", name="uq_jornada_pisos"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    fecha: Mapped[date] = mapped_column(Date)
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"))
    turno: Mapped[str] = mapped_column(String(8), default="manana")  # manana | tarde
    # Minutos disponibles ese día (jornada parcial, sale antes…). None = los de la empresa.
    minutos: Mapped[int | None] = mapped_column(Integer)


class Revision(Base):
    """Revisión de la gobernanta o subgobernanta. «correcta» deja la habitación revisada; «repasar» la devuelve."""
    __tablename__ = "revisiones"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    servicio_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("servicios.id", ondelete="CASCADE"), index=True)
    revisor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    resultado: Mapped[str] = mapped_column(String(10))  # correcta | repasar
    fallos: Mapped[list] = mapped_column(JSON, default=list)  # puntos de la lista que no estaban bien
    nota: Mapped[str] = mapped_column(String(500), default="")
    creado: Mapped[datetime] = _creado()


DESTINOS = {"mantenimiento": "Mantenimiento", "valet": "Valet de pisos", "lenceria": "Lencería", "pisos": "Pisos",
            "recepcion": "Recepción"}
ESTADOS_INCIDENCIA = {"abierta": "Abierta", "en_curso": "En curso", "resuelta": "Resuelta"}


class Incidencia(Base):
    """Avería, falta o encargo para otro departamento (mantenimiento, valet, lencería…). Puede bloquear la habitación
    (fuera de orden) hasta que se resuelva."""
    __tablename__ = "incidencias"
    __table_args__ = (UniqueConstraint("tenant_id", "numero", name="uq_incidencia_numero"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    numero: Mapped[int] = mapped_column(Integer)
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    habitacion_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("habitaciones.id", ondelete="SET NULL"), index=True)
    lugar: Mapped[str] = mapped_column(String(120), default="")  # zona común si no es una habitación
    destino: Mapped[str] = mapped_column(String(14))
    descripcion: Mapped[str] = mapped_column(String(1000))
    urgente: Mapped[bool] = mapped_column(Boolean, default=False)
    bloquea: Mapped[bool] = mapped_column(Boolean, default=False)
    estado: Mapped[str] = mapped_column(String(10), default="abierta")
    foto_ruta: Mapped[str | None] = mapped_column(String(300))
    creado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    asignado_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    resuelta_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    resuelta_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nota_resolucion: Mapped[str] = mapped_column(String(500), default="")
    creado: Mapped[datetime] = _creado()


ESTADOS_OBJETO = {"guardado": "Guardado", "entregado": "Entregado", "desechado": "Desechado"}


class ObjetoOlvidado(Base):
    __tablename__ = "objetos_olvidados"
    __table_args__ = (UniqueConstraint("tenant_id", "numero", name="uq_objeto_numero"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    numero: Mapped[int] = mapped_column(Integer)
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    habitacion_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("habitaciones.id", ondelete="SET NULL"))
    lugar: Mapped[str] = mapped_column(String(120), default="")
    descripcion: Mapped[str] = mapped_column(String(500))
    valor: Mapped[bool] = mapped_column(Boolean, default=False)  # objeto de valor: se entrega en el momento
    encontrado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    encontrado_en: Mapped[datetime] = _creado()
    guardado_en: Mapped[str] = mapped_column(String(120), default="")  # dónde se custodia
    estado: Mapped[str] = mapped_column(String(10), default="guardado")
    entregado_a: Mapped[str] = mapped_column(String(200), default="")
    cerrado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cerrado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    nota: Mapped[str] = mapped_column(String(500), default="")


class Contador(Base):
    """Numeración correlativa por empresa (incidencias, objetos)."""
    __tablename__ = "contadores"
    __table_args__ = (UniqueConstraint("tenant_id", "clave", name="uq_contador"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    clave: Mapped[str] = mapped_column(String(20))
    valor: Mapped[int] = mapped_column(Integer, default=0)


# ================================================================ CUADRANTE =======================================

class Turno(Base):
    """Turno de trabajo (Mañana 08:00-16:00...). Un turno partido tiene dos tramos (convenio de Tenerife, art. 26.2)."""
    __tablename__ = "turnos"
    __table_args__ = (UniqueConstraint("tenant_id", "codigo", name="uq_turno_codigo"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    codigo: Mapped[str] = mapped_column(String(4))  # M, T, N, P...
    nombre: Mapped[str] = mapped_column(String(40))
    inicio: Mapped[str] = mapped_column(String(5))  # «HH:MM»
    fin: Mapped[str] = mapped_column(String(5))  # si es menor que el inicio, termina al día siguiente
    inicio2: Mapped[str] = mapped_column(String(5), default="")  # segundo tramo de un turno partido
    fin2: Mapped[str] = mapped_column(String(5), default="")
    color: Mapped[str] = mapped_column(String(10), default="azul")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    orden: Mapped[int] = mapped_column(Integer, default=0)


# Lo que puede haber en una casilla del cuadrante.
TIPOS_DIA = {"turno": "Turno", "libre": "Libre", "vacaciones": "Vacaciones", "permiso": "Permiso", "baja": "Baja",
             "festivo": "Festivo compensado", "formacion": "Formación"}
CODIGOS_DIA = {"libre": "L", "vacaciones": "V", "permiso": "P", "baja": "B", "festivo": "FC", "formacion": "FO"}


class DiaCuadrante(Base):
    """Una casilla del cuadrante: qué hace una persona un día. «bloqueado»: el optimizador no la toca."""
    __tablename__ = "dias_cuadrante"
    __table_args__ = (UniqueConstraint("usuario_id", "fecha", name="uq_dia_cuadrante"),
                      Index("ix_cuadrante_hotel_fecha", "tenant_id", "hotel_id", "fecha"))
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    tipo: Mapped[str] = mapped_column(String(12))
    turno_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("turnos.id", ondelete="SET NULL"))
    bloqueado: Mapped[bool] = mapped_column(Boolean, default=False)
    origen: Mapped[str] = mapped_column(String(12), default="manual")  # manual | optimizador | ausencia
    nota: Mapped[str] = mapped_column(String(200), default="")
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, onupdate=ahora)


class PublicacionCuadrante(Base):
    """Cuadrante expuesto al personal para un periodo (convenio de Tenerife, art. 22: con una semana de antelación)."""
    __tablename__ = "publicaciones_cuadrante"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    departamento: Mapped[str] = mapped_column(String(20))
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    publicado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    publicado: Mapped[datetime] = _creado()
    antelacion_dias: Mapped[int] = mapped_column(Integer, default=0)


class CambioCuadrante(Base):
    """Cambio de un día ya publicado: queda por escrito con su motivo y se comunica a la persona (convenio, art. 22)."""
    __tablename__ = "cambios_cuadrante"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    antes: Mapped[str] = mapped_column(String(60))
    despues: Mapped[str] = mapped_column(String(60))
    motivo: Mapped[str] = mapped_column(String(300))
    hecho_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    creado: Mapped[datetime] = _creado()


class Cobertura(Base):
    """Mínimo de personas de un puesto en un turno un día de la semana (0 = lunes)."""
    __tablename__ = "coberturas"
    __table_args__ = (UniqueConstraint("hotel_id", "rol", "turno_id", "dia_semana", name="uq_cobertura"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    rol: Mapped[str] = mapped_column(String(20))
    turno_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("turnos.id", ondelete="CASCADE"))
    dia_semana: Mapped[int] = mapped_column(Integer)
    minimo: Mapped[int] = mapped_column(Integer, default=0)


class Festivo(Base):
    """Festivo del calendario laboral (art. 34.6 ET). Trabajarlo genera un día a compensar."""
    __tablename__ = "festivos"
    __table_args__ = (UniqueConstraint("hotel_id", "fecha", name="uq_festivo"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    fecha: Mapped[date] = mapped_column(Date)
    nombre: Mapped[str] = mapped_column(String(80))


TIPOS_SOLICITUD = {"vacaciones": "Vacaciones", "permiso": "Permiso", "librar": "Preferencia de librar", "baja": "Baja médica",
                   "formacion": "Formación"}
ESTADOS_SOLICITUD = {"pendiente": "Pendiente", "aprobada": "Aprobada", "rechazada": "Rechazada", "anulada": "Anulada"}


class SolicitudAusencia(Base):
    """Petición del personal a gobernanza. Aprobada, se pasa sola al cuadrante («librar» es un deseo que el optimizador
    intenta cumplir, no un permiso)."""
    __tablename__ = "solicitudes_ausencia"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))
    motivo: Mapped[str] = mapped_column(String(80), default="")  # motivo del permiso (lista de Ajustes)
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    comentario: Mapped[str] = mapped_column(String(500), default="")
    estado: Mapped[str] = mapped_column(String(10), default="pendiente")
    respuesta: Mapped[str] = mapped_column(String(500), default="")
    revisado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    revisado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado: Mapped[datetime] = _creado()


ESTADOS_INTERCAMBIO = {"propuesto": "Esperando a la compañera", "aceptado": "Esperando a gobernanza", "aprobado": "Aprobado",
                       "rechazado": "Rechazado por la compañera", "denegado": "Denegado por gobernanza", "anulado": "Anulado"}


class Intercambio(Base):
    """Cambio de turno entre compañeras: intercambian lo que tienen puesto un día (y, si quieren, otro día de vuelta).
    Lo propone una, lo acepta la otra y lo aprueba gobernanza tras comprobar descansos."""
    __tablename__ = "intercambios"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    solicitante_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    companera_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    fecha_vuelta: Mapped[date | None] = mapped_column(Date)
    comentario: Mapped[str] = mapped_column(String(300), default="")
    estado: Mapped[str] = mapped_column(String(10), default="propuesto")
    resuelto_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    respuesta: Mapped[str] = mapped_column(String(300), default="")
    creado: Mapped[datetime] = _creado()


ESTADOS_PLAN = {"borrador": "En preparación", "abierto": "Abierto a preferencias", "sorteado": "Sorteado", "aplicado": "En el cuadrante"}


class PlanVacaciones(Base):
    """Calendario de vacaciones de un departamento para un año (convenio de Tenerife, art. 27: se hace en los dos últimos
    meses del año anterior, con cupos y adjudicación por sorteo)."""
    __tablename__ = "planes_vacaciones"
    __table_args__ = (UniqueConstraint("hotel_id", "departamento", "anio", name="uq_plan_vacaciones"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    hotel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("hoteles.id", ondelete="CASCADE"))
    departamento: Mapped[str] = mapped_column(String(20))
    anio: Mapped[int] = mapped_column(Integer)
    estado: Mapped[str] = mapped_column(String(10), default="borrador")
    # Orden del sorteo (ids de las personas) y semilla, para que cualquiera pueda comprobar que fue al azar.
    orden: Mapped[list] = mapped_column(JSON, default=list)
    sorteado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sorteado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    creado: Mapped[datetime] = _creado()


class TramoVacaciones(Base):
    __tablename__ = "tramos_vacaciones"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    plan_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("planes_vacaciones.id", ondelete="CASCADE"), index=True)
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    plazas: Mapped[int] = mapped_column(Integer, default=1)


class PreferenciaVacaciones(Base):
    """Preferencias de cada persona (1 = la que más quiere) y el tramo que le tocó."""
    __tablename__ = "preferencias_vacaciones"
    __table_args__ = (UniqueConstraint("plan_id", "usuario_id", "orden", name="uq_preferencia"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    plan_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("planes_vacaciones.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"))
    tramo_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tramos_vacaciones.id", ondelete="CASCADE"))
    orden: Mapped[int] = mapped_column(Integer)
    adjudicada: Mapped[bool] = mapped_column(Boolean, default=False)


# ================================================================ CONTROL HORARIO ================================

TIPOS_FICHAJE = {"entrada": "Entrada", "pausa": "Inicio de pausa", "reanudar": "Fin de pausa", "salida": "Salida",
                 "anulacion": "Anulación"}


class Fichaje(Base):
    """Registro diario de jornada (art. 34.9 del Estatuto de los Trabajadores). Cada fila es un evento y NO se modifica
    ni se borra (lo impide la base de datos): un error se arregla con una corrección aprobada, que añade un evento
    nuevo o anula uno anterior. Cadena de huellas por persona. Se conserva 4 años. Sin ubicación ni datos biométricos."""
    __tablename__ = "fichajes"
    __table_args__ = (Index("ix_fichaje_usuario_momento", "tenant_id", "usuario_id", "momento"),)
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="RESTRICT"))
    usuario_nombre: Mapped[str] = mapped_column(String(120), default="")
    tipo: Mapped[str] = mapped_column(String(10))
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    registrado: Mapped[datetime] = _creado()
    origen: Mapped[str] = mapped_column(String(12), default="web")  # web | app | correccion
    ip: Mapped[str | None] = mapped_column(String(45))
    motivo: Mapped[str] = mapped_column(String(300), default="")
    anula_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("fichajes.id"))
    correccion_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    anterior: Mapped[str] = mapped_column(String(64), default="")
    huella: Mapped[str] = mapped_column(String(64), default="")


class CorreccionFichaje(Base):
    __tablename__ = "correcciones_fichaje"
    id: Mapped[uuid.UUID] = _id()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="RESTRICT"), index=True)
    solicitado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    accion: Mapped[str] = mapped_column(String(8))  # anadir | anular
    tipo: Mapped[str] = mapped_column(String(10), default="")
    momento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fichaje_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("fichajes.id"))
    motivo: Mapped[str] = mapped_column(String(500))
    estado: Mapped[str] = mapped_column(String(10), default="pendiente")
    revisado_por_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("usuarios.id", ondelete="SET NULL"))
    revisado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    respuesta: Mapped[str] = mapped_column(String(500), default="")
    creado: Mapped[datetime] = _creado()


# Tablas con tenant_id protegidas por RLS (migración 0001).
TABLAS_EMPRESA = (
    "hoteles", "plantas", "secciones", "tipos_habitacion", "habitaciones", "usuarios", "codigos_recuperacion",
    "tokens_acceso", "notificaciones", "auditoria", "servicios", "jornadas_pisos", "revisiones", "incidencias",
    "objetos_olvidados", "contadores", "fichajes", "correcciones_fichaje",
    # Cuadrante (migración 0002)
    "turnos", "dias_cuadrante", "publicaciones_cuadrante", "cambios_cuadrante", "coberturas", "festivos", "solicitudes_ausencia",
    # Intercambios y plan de vacaciones (migración 0003)
    "intercambios", "planes_vacaciones", "tramos_vacaciones", "preferencias_vacaciones",
    # Aplicación móvil (migración 0004)
    "tokens_dispositivo", "codigos_vinculacion", "operaciones_api",
)
