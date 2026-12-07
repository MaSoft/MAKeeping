"""Trabajo diario de pisos: preparar el día, repartir, y los cambios de estado de cada habitación.

Principios (salen de las quejas sobre otros programas, ver CLAUDE.md del proyecto):
- Los minutos son de REFERENCIA para repartir la carga de forma justa; nadie ve un cronómetro ni una cuota.
- El reparto agrupa por planta y sección (nada de ir de una punta a otra) y no pasa del tope diario: lo que no cabe se
  queda sin asignar y se avisa, para que la gobernanta decida (más personal o asignarlo a mano sabiendo que hay exceso).
- La camarera elige el orden dentro de su lista. Si una habitación está peor de lo normal, lo dice y su carga sube.
- Una salida no se puede empezar hasta que recepción confirme que el cliente se ha ido (ajustable).
"""

from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ajustes_empresa import ajuste, minutos_tipo
from app.modelos import (
    TERMINADOS, Habitacion, Hotel, Incidencia, Jornada, Planta, Revision, Seccion, Servicio, Tenant, TipoHabitacion, Usuario,
)
from app.permisos import ROLES_GOBERNANZA, ROLES_RECEPCION
from app.servicios.comun import con_rol, notificar, notificar_varios

TIPOS_CON_SALIDA = ("salida", "salida_entrada")
# Revisión obligatoria: la habitación se va a vender a otro cliente.
TIPOS_REVISION = ("salida", "salida_entrada", "llegada")
MAX_EXTRA = 120


class ErrorPisos(ValueError):
    """Operación no permitida, con el mensaje para la persona."""


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def clave_numero(numero: str) -> tuple:
    """Orden natural de números de habitación («2», «10», «101B»). Se calcula UNA vez por habitación."""
    return tuple((0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", numero.strip().upper()))


@dataclass
class Plano:
    """Habitaciones de un hotel con lo necesario para ordenarlas y calcular su carga (una consulta por tabla)."""
    hotel: Hotel
    habitaciones: list[Habitacion]
    plantas: dict
    secciones: dict
    tipos: dict
    orden: dict = field(default_factory=dict)

    def factor(self, h: Habitacion) -> int:
        t = self.tipos.get(h.tipo_id)
        return t.factor if t else 100


def plano(db: Session, tenant_id, hotel: Hotel) -> Plano:
    habs = list(db.execute(select(Habitacion).where(Habitacion.tenant_id == tenant_id, Habitacion.hotel_id == hotel.id,
                                                    Habitacion.activa.is_(True))).scalars())
    plantas = {p.id: p for p in db.execute(select(Planta).where(Planta.tenant_id == tenant_id, Planta.hotel_id == hotel.id)).scalars()}
    secciones = {x.id: x for x in db.execute(select(Seccion).where(Seccion.tenant_id == tenant_id, Seccion.hotel_id == hotel.id)).scalars()}
    tipos = {t.id: t for t in db.execute(select(TipoHabitacion).where(TipoHabitacion.tenant_id == tenant_id)).scalars()}
    p = Plano(hotel, habs, plantas, secciones, tipos)

    def clave(h: Habitacion) -> tuple:
        pl = plantas.get(h.planta_id)
        se = secciones.get(h.seccion_id)
        return (pl.orden if pl else 9999, pl.nombre if pl else "", se.orden if se else 9999, h.orden, clave_numero(h.numero))

    p.habitaciones.sort(key=clave)
    p.orden = {h.id: i for i, h in enumerate(p.habitaciones)}
    return p


def carga(tenant: Tenant, tipo: str, factor: int) -> int:
    return round(minutos_tipo(tenant, tipo) * max(10, factor) / 100)


def servicios_dia(db: Session, tenant_id, hotel_id, fecha: date) -> list[Servicio]:
    return list(db.execute(select(Servicio).where(Servicio.tenant_id == tenant_id, Servicio.hotel_id == hotel_id,
                                                  Servicio.fecha == fecha)).scalars())


# ---- Preparar el día --------------------------------------------------------------------------------------------

def _rango(texto: str) -> list[str]:
    """«101, 102; 205-208 301B» -> números sueltos. Los rangos solo con números enteros."""
    salida: list[str] = []
    for trozo in re.split(r"[\s,;]+", texto or ""):
        trozo = trozo.strip()
        if not trozo:
            continue
        m = re.fullmatch(r"(\d+)-(\d+)", trozo)
        if m and int(m.group(2)) >= int(m.group(1)) and int(m.group(2)) - int(m.group(1)) <= 200:
            salida += [str(n) for n in range(int(m.group(1)), int(m.group(2)) + 1)]
        else:
            salida.append(trozo.upper())
    return salida


@dataclass
class Previsto:
    """Lo que dice recepción para el día: salidas, llegadas (con hora) y VIP. Los números se normalizan en mayúsculas."""
    salidas: set = field(default_factory=set)
    llegadas: dict = field(default_factory=dict)  # numero -> «HH:MM» o ""
    vip: set = field(default_factory=set)
    notas: dict = field(default_factory=dict)  # numero -> texto
    # Habitaciones que el programa de recepción da como ocupadas (clientes que siguen).
    ocupadas: set = field(default_factory=set)

    @classmethod
    def de_textos(cls, salidas: str = "", llegadas: str = "", vip: str = "") -> "Previsto":
        p = cls(set(_rango(salidas)), {}, set(_rango(vip)))
        # Llegadas: «101 14:30, 102» -> hora opcional detrás del número.
        for trozo in re.split(r"[,;\n]+", llegadas or ""):
            partes = trozo.split()
            if not partes:
                continue
            hora = partes[1] if len(partes) > 1 and re.fullmatch(r"\d{1,2}:\d{2}", partes[1]) else ""
            for n in _rango(partes[0]):
                p.llegadas[n] = hora.zfill(5) if hora else ""
        return p


def tipo_previsto(h: Habitacion, prev: Previsto, fecha: date, tenant: Tenant) -> tuple[str | None, str]:
    """Qué toca hoy en la habitación y una nota automática (o None si no toca nada)."""
    n = h.numero.upper()
    if h.bloqueo == "fuera_orden":
        return None, ""
    if n in prev.salidas:
        return ("salida_entrada" if n in prev.llegadas else "salida"), ""
    if h.ocupacion == "ocupada":
        return "cliente", ""
    if n in prev.llegadas:
        return "llegada", ""
    if h.limpieza in ("sucia", "en_curso"):
        return "salida", "Vacía sin limpiar"
    dias = (fecha - h.ultima_limpieza).days if h.ultima_limpieza else 999
    if dias >= int(ajuste(tenant, "dias_repaso_vacia")):
        nota = "Sin uso varios días: dejar correr el agua unos minutos" if dias >= int(ajuste(tenant, "dias_agua_vacia")) else ""
        return "vacia", nota
    return None, ""


def preparar_dia(db: Session, tenant: Tenant, hotel: Hotel, fecha: date, prev: Previsto) -> dict:
    """Crea o actualiza los servicios del día. Lo que ya está empezado o terminado no se toca (solo VIP y hora)."""
    p = plano(db, tenant.id, hotel)
    existentes = {x.habitacion_id: x for x in servicios_dia(db, tenant.id, hotel.id, fecha)}
    numeros = {h.numero.upper() for h in p.habitaciones}
    desconocidos = sorted((prev.salidas | set(prev.llegadas) | prev.vip | prev.ocupadas) - numeros, key=clave_numero)
    cuenta = {"creados": 0, "actualizados": 0, "sin_cambio": 0, "quitados": 0}
    for h in p.habitaciones:
        n = h.numero.upper()
        s = existentes.get(h.id)
        # Quien está en el listado como cliente o con salida pendiente sigue dentro (salvo salida ya confirmada).
        if n in prev.ocupadas or (n in prev.salidas and not (s is not None and s.salida_hecha)):
            h.ocupacion = "ocupada"
        tipo, nota_auto = tipo_previsto(h, prev, fecha, tenant)
        vip = n in prev.vip
        hora = prev.llegadas.get(n, "")
        nota = "; ".join(x for x in (prev.notas.get(n, ""), nota_auto) if x)
        if s is not None and s.estado not in ("pendiente",):
            s.vip = s.vip or vip
            s.hora_llegada = hora or s.hora_llegada
            s.revisar = s.revisar or vip
            cuenta["sin_cambio"] += 1
            continue
        if tipo is None:
            if s is not None and s.asignado_id is None:
                db.delete(s)
                cuenta["quitados"] += 1
            continue
        prioridad = 0
        if tipo == "salida_entrada":
            prioridad = 2 if hora and hora < "14:00" else 1
        elif tipo == "llegada" and hora and hora < "14:00":
            prioridad = 1
        minutos = carga(tenant, tipo, p.factor(h))
        revisar = tipo in TIPOS_REVISION or vip
        if s is None:
            db.add(Servicio(tenant_id=tenant.id, hotel_id=hotel.id, habitacion_id=h.id, fecha=fecha, tipo=tipo, prioridad=prioridad,
                            vip=vip, hora_llegada=hora, notas=nota[:500], minutos=minutos, revisar=revisar))
            cuenta["creados"] += 1
        else:
            cambio = (s.tipo, s.vip, s.hora_llegada, s.prioridad) != (tipo, vip, hora, prioridad)
            s.tipo, s.vip, s.hora_llegada, s.minutos = tipo, vip, hora, minutos
            s.prioridad = max(s.prioridad, prioridad)
            s.revisar = s.revisar or revisar
            if nota and nota not in s.notas:
                s.notas = (s.notas + "; " + nota if s.notas else nota)[:500]
            cuenta["actualizados" if cambio else "sin_cambio"] += 1
    db.flush()
    cuenta["desconocidos"] = desconocidos
    return cuenta


# ---- Personal del día y reparto ---------------------------------------------------------------------------------

def personal_dia(db: Session, tenant: Tenant, hotel: Hotel, fecha: date) -> list[tuple[Usuario, int]]:
    """Camareras que trabajan ese día y sus minutos disponibles."""
    filas = db.execute(select(Usuario, Jornada).join(Jornada, Jornada.usuario_id == Usuario.id).where(
        Jornada.tenant_id == tenant.id, Jornada.hotel_id == hotel.id, Jornada.fecha == fecha, Usuario.activo.is_(True))
        .order_by(Usuario.nombre)).all()
    base = int(ajuste(tenant, "jornada_minutos"))
    if not filas:
        # Sin lista hecha a mano: las camareras con turno ese día en el cuadrante (un turno más corto que 8 h da menos tiempo).
        from app.modelos import DiaCuadrante
        from app.servicios.cuadrante import minutos as minutos_turno, turnos_de
        tmap = {t.id: t for t in turnos_de(db, tenant, solo_activos=False)}
        filas_c = db.execute(select(Usuario, DiaCuadrante).join(DiaCuadrante, DiaCuadrante.usuario_id == Usuario.id).where(
            DiaCuadrante.tenant_id == tenant.id, DiaCuadrante.hotel_id == hotel.id, DiaCuadrante.fecha == fecha, DiaCuadrante.tipo == "turno",
            Usuario.activo.is_(True), Usuario.rol == "camarera").order_by(Usuario.nombre)).all()
        return [(u, round(base * min(1, minutos_turno(tmap[x.turno_id]) / 480)) if x.turno_id in tmap else base) for u, x in filas_c]
    return [(u, j.minutos if j.minutos is not None else base) for u, j in filas]


def fijar_personal(db: Session, tenant: Tenant, hotel: Hotel, fecha: date, personas: dict[uuid.UUID, int | None]) -> None:
    """Quién trabaja en pisos ese día (y sus minutos si no son los de siempre). Quien sale de la lista y tenía
    habitaciones sin empezar las devuelve a «sin asignar»."""
    actuales = {j.usuario_id: j for j in db.execute(select(Jornada).where(Jornada.tenant_id == tenant.id, Jornada.hotel_id == hotel.id,
                                                                         Jornada.fecha == fecha)).scalars()}
    for uid, j in actuales.items():
        if uid not in personas:
            db.delete(j)
            for s in servicios_dia(db, tenant.id, hotel.id, fecha):
                if s.asignado_id == uid and s.estado in ("pendiente", "no_molestar"):
                    s.asignado_id = None
    for uid, minutos in personas.items():
        j = actuales.get(uid)
        if j is None:
            db.add(Jornada(tenant_id=tenant.id, hotel_id=hotel.id, fecha=fecha, usuario_id=uid, minutos=minutos))
        else:
            j.minutos = minutos
    db.flush()


def carga_servicio(s: Servicio) -> int:
    return (s.minutos or 0) + (s.minutos_extra or 0)


def cargas(db: Session, tenant: Tenant, hotel: Hotel, fecha: date) -> list[dict]:
    """Carga de cada persona del día: minutos asignados frente a disponibles, habitaciones y hechas."""
    personas = personal_dia(db, tenant, hotel, fecha)
    servs = servicios_dia(db, tenant.id, hotel.id, fecha)
    tope = int(ajuste(tenant, "max_habitaciones") or 0)
    res = []
    ids = {u.id for u, _ in personas}
    extra = {s.asignado_id for s in servs if s.asignado_id and s.asignado_id not in ids}
    otros = [(u, 0) for u in db.execute(select(Usuario).where(Usuario.id.in_(extra))).scalars()] if extra else []
    for u, disp in personas + otros:
        mias = [s for s in servs if s.asignado_id == u.id and s.estado != "anulada"]
        minutos = sum(carga_servicio(s) for s in mias)
        res.append({"usuario": u, "disponible": disp, "minutos": minutos, "habitaciones": len(mias),
                    "hechas": sum(1 for s in mias if s.estado in TERMINADOS),
                    "pct": round(100 * minutos / disp) if disp else 0, "trabaja": disp > 0,
                    "excede": (disp and minutos > disp) or (tope and len(mias) > tope)})
    return res


def repartir(db: Session, tenant: Tenant, hotel: Hotel, fecha: date, rehacer: bool = False) -> dict:
    """Reparte lo pendiente sin asignar (o, con «rehacer», todo lo que aún no se ha empezado) entre el personal del día.

    Bloques seguidos en el orden de recorrido (planta, sección, número), proporcionales a los minutos de cada persona
    y sin pasar de su tope. Quien tiene sección habitual va en el orden de su sección. Lo que no cabe queda sin asignar.
    """
    personas = personal_dia(db, tenant, hotel, fecha)
    if not personas:
        raise ErrorPisos("Indica primero quién trabaja hoy en pisos")
    p = plano(db, tenant.id, hotel)
    servs = servicios_dia(db, tenant.id, hotel.id, fecha)
    if rehacer:
        for s in servs:
            if s.estado in ("pendiente", "no_molestar") and s.asignado_id is not None:
                s.asignado_id = None
    max_hab = int(ajuste(tenant, "max_habitaciones") or 0)
    ya = {u.id: [s for s in servs if s.asignado_id == u.id and s.estado != "anulada"] for u, _ in personas}
    # Orden de las personas: por la posición de su sección habitual en el recorrido; las demás, después.
    pos_seccion = {}
    for h in p.habitaciones:
        if h.seccion_id and h.seccion_id not in pos_seccion:
            pos_seccion[h.seccion_id] = p.orden[h.id]
    personas.sort(key=lambda x: (pos_seccion.get(x[0].seccion_id, 10**6), x[0].nombre))
    libres = [s for s in servs if s.asignado_id is None and s.estado not in TERMINADOS]
    libres.sort(key=lambda s: p.orden.get(s.habitacion_id, 10**6))
    capacidad = [max(0, disp - sum(carga_servicio(s) for s in ya[u.id])) for u, disp in personas]
    hueco_hab = [(max_hab - len(ya[u.id])) if max_hab else 10**6 for u, _ in personas]
    total = sum(carga_servicio(s) for s in libres)
    cap_total = sum(capacidad)
    objetivo = [c * total / cap_total for c in capacidad] if cap_total and total <= cap_total else list(capacidad)
    i, acumulado, n_hab = 0, 0, 0
    asignados: dict = {u.id: 0 for u, _ in personas}
    sin_sitio: list[Servicio] = []
    k = len(personas)
    for s in libres:
        m = carga_servicio(s)
        while i < k:
            lleno = n_hab >= hueco_hab[i] or acumulado + m > capacidad[i]
            # Pasar a la siguiente persona cuando esta ya ha llegado (redondeando) a su parte justa.
            justo = i < k - 1 and acumulado > 0 and acumulado + m / 2 > objetivo[i]
            if not (lleno or justo):
                break
            i, acumulado, n_hab = i + 1, 0, 0
        if i >= k:
            sin_sitio.append(s)
            continue
        s.asignado_id = personas[i][0].id
        acumulado += m
        n_hab += 1
        asignados[personas[i][0].id] += 1
    # Lo que no cupo por orden puede caber en otra persona con hueco (al final del día suelen quedar restos).
    restantes = []
    for s in sin_sitio:
        m = carga_servicio(s)
        mejor = None
        for j, (u, _disp) in enumerate(personas):
            usado = sum(carga_servicio(x) for x in servs if x.asignado_id == u.id and x.estado != "anulada")
            n = sum(1 for x in servs if x.asignado_id == u.id and x.estado != "anulada")
            if usado + m <= _disp and (not max_hab or n < max_hab) and (mejor is None or usado < mejor[1]):
                mejor = (j, usado)
        if mejor is None:
            restantes.append(s)
        else:
            s.asignado_id = personas[mejor[0]][0].id
            asignados[s.asignado_id] += 1
    db.flush()
    sorteo_revision(db, tenant, hotel, fecha)
    for u, _ in personas:
        if asignados.get(u.id):
            notificar(db, tenant, u, "Tienes habitaciones asignadas", f"{asignados[u.id]} habitaciones nuevas para hoy", "/mi-hoja")
    return {"asignados": sum(asignados.values()), "sin_sitio": len(restantes),
            "minutos_sin_sitio": sum(carga_servicio(s) for s in restantes)}


def sorteo_revision(db: Session, tenant: Tenant, hotel: Hotel, fecha: date) -> None:
    """Cada persona: N habitaciones de cliente al azar se marcan para revisar (además de salidas y VIP). Se hace una vez:
    si ya tiene alguna de cliente marcada, no se repite."""
    n = int(ajuste(tenant, "revision_azar") or 0)
    if n <= 0:
        return
    azar = secrets.SystemRandom()
    porpersona: dict = {}
    for s in servicios_dia(db, tenant.id, hotel.id, fecha):
        if s.asignado_id and s.tipo == "cliente":
            porpersona.setdefault(s.asignado_id, []).append(s)
    for lista in porpersona.values():
        if any(s.revisar for s in lista):
            continue
        for s in azar.sample(lista, min(n, len(lista))):
            s.revisar = True


def asignar(db: Session, s: Servicio, usuario_id: uuid.UUID | None) -> None:
    if s.estado in TERMINADOS or s.estado == "en_curso":
        raise ErrorPisos("Esa habitación ya está empezada o terminada")
    s.asignado_id = usuario_id


# ---- Acciones sobre una habitación -------------------------------------------------------------------------------

def _hab(db: Session, s: Servicio) -> Habitacion:
    return db.get(Habitacion, s.habitacion_id)


def puede_trabajar(s: Servicio, u: Usuario) -> bool:
    """La camarera asignada, o gobernanza (que puede hacerlo por ella)."""
    return s.asignado_id == u.id or u.rol in ROLES_GOBERNANZA


def empezar(db: Session, tenant: Tenant, s: Servicio, u: Usuario) -> None:
    if not puede_trabajar(s, u):
        raise ErrorPisos("Esa habitación no está en tu lista")
    if s.estado not in ("pendiente", "repasar", "no_molestar"):
        raise ErrorPisos("Esa habitación no está pendiente")
    if s.tipo in TIPOS_CON_SALIDA and not s.salida_hecha and ajuste(tenant, "esperar_salida"):
        raise ErrorPisos("Recepción aún no ha confirmado la salida del cliente")
    s.estado, s.inicio = "en_curso", s.inicio or ahora()
    _hab(db, s).limpieza = "en_curso"


def terminar(db: Session, tenant: Tenant, s: Servicio, u: Usuario, observaciones: str = "") -> None:
    if not puede_trabajar(s, u):
        raise ErrorPisos("Esa habitación no está en tu lista")
    if s.estado not in ("pendiente", "en_curso", "repasar", "no_molestar"):
        raise ErrorPisos("Esa habitación no se puede dar por hecha ahora")
    if s.tipo in TIPOS_CON_SALIDA and not s.salida_hecha and ajuste(tenant, "esperar_salida"):
        raise ErrorPisos("Recepción aún no ha confirmado la salida del cliente")
    h = _hab(db, s)
    s.estado, s.fin, s.hecho_por_id = "hecha", ahora(), u.id
    s.inicio = s.inicio or s.fin
    if observaciones.strip():
        s.observaciones = observaciones.strip()[:500]
    h.ultima_limpieza = s.fecha
    if s.revisar:
        h.limpieza = "limpia"
        notificar_varios(db, tenant, con_rol(db, tenant.id, ("gobernanta", "subgobernanta"), s.hotel_id),
                         f"Habitación {h.numero} lista para revisar", "", "/revision")
    else:
        h.limpieza = "revisada" if h.ocupacion == "vacia" else "limpia"


CLIENTE_MARCAS = {"no_molestar": "No molestar", "rechaza": "Rechaza el servicio", "durmio_fuera": "No durmió"}


def marcar(db: Session, tenant: Tenant, s: Servicio, u: Usuario, marca: str) -> None:
    """Situaciones del cliente. «No molestar» deja la habitación para más tarde; las otras cierran el servicio."""
    if marca not in CLIENTE_MARCAS:
        raise ErrorPisos("Marca no válida")
    if not puede_trabajar(s, u):
        raise ErrorPisos("Esa habitación no está en tu lista")
    if s.tipo != "cliente" or s.estado in TERMINADOS:
        raise ErrorPisos("Solo para habitaciones de cliente pendientes")
    s.estado = marca
    if marca != "no_molestar":
        s.fin, s.hecho_por_id = ahora(), u.id
    if marca == "durmio_fuera":
        h = _hab(db, s)
        notificar_varios(db, tenant, con_rol(db, tenant.id, ("recepcion",), s.hotel_id), f"Habitación {h.numero}: no ha dormido",
                         f"Lo indica {u.nombre}", "/recepcion")


def pedir_extra(db: Session, tenant: Tenant, s: Servicio, u: Usuario, minutos: int, motivo: str) -> None:
    """La habitación está peor de lo normal: más carga en el reparto y aviso a gobernanza (no es una queja contra nadie)."""
    if not puede_trabajar(s, u):
        raise ErrorPisos("Esa habitación no está en tu lista")
    if s.estado in TERMINADOS:
        raise ErrorPisos("Esa habitación ya está terminada")
    motivo = (motivo or "").strip()
    if not motivo:
        raise ErrorPisos("Explica brevemente qué pasa")
    s.minutos_extra = max(0, min(MAX_EXTRA, int(minutos)))
    s.motivo_extra = motivo[:200]
    h = _hab(db, s)
    notificar_varios(db, tenant, con_rol(db, tenant.id, ("gobernanta", "subgobernanta"), s.hotel_id),
                     f"Habitación {h.numero} necesita más tiempo", f"{u.nombre}: {motivo[:150]} (+{s.minutos_extra} min)", "/reparto")


def revisar(db: Session, tenant: Tenant, s: Servicio, revisor: Usuario, correcta: bool, fallos: list[str], nota: str = "") -> Revision:
    if revisor.rol not in ROLES_GOBERNANZA:
        raise ErrorPisos("Solo gobernanza revisa habitaciones")
    if s.estado != "hecha":
        raise ErrorPisos("Solo se revisan habitaciones hechas")
    if not correcta and not fallos and not nota.strip():
        raise ErrorPisos("Indica qué hay que repasar")
    r = Revision(tenant_id=tenant.id, servicio_id=s.id, revisor_id=revisor.id, resultado="correcta" if correcta else "repasar",
                 fallos=[f[:120] for f in fallos][:30], nota=nota.strip()[:500])
    db.add(r)
    h = _hab(db, s)
    if correcta:
        s.estado = "revisada"
        h.limpieza = "revisada"
        if s.tipo in TIPOS_REVISION:
            notificar_varios(db, tenant, con_rol(db, tenant.id, ("recepcion",), s.hotel_id), f"Habitación {h.numero} lista",
                             "Revisada y lista para el cliente", "/recepcion")
    else:
        s.estado = "repasar"
        h.limpieza = "sucia"
        if s.asignado_id:
            texto = ", ".join(fallos[:5]) + (f". {nota.strip()}" if nota.strip() else "")
            notificar(db, tenant, db.get(Usuario, s.asignado_id), f"Repasar la habitación {h.numero}", texto[:500], "/mi-hoja", urgente=True)
    return r


# ---- Recepción -------------------------------------------------------------------------------------------------

def confirmar_salida(db: Session, tenant: Tenant, h: Habitacion, fecha: date, u: Usuario) -> Servicio:
    """El cliente ha dejado la habitación. Si no estaba prevista como salida, se crea el servicio y se avisa."""
    if u.rol not in ROLES_RECEPCION:
        raise ErrorPisos("Solo recepción confirma salidas")
    s = db.execute(select(Servicio).where(Servicio.habitacion_id == h.id, Servicio.fecha == fecha)).scalar_one_or_none()
    hotel = db.get(Hotel, h.hotel_id)
    p = plano(db, tenant.id, hotel)
    if s is None:
        s = Servicio(tenant_id=tenant.id, hotel_id=h.hotel_id, habitacion_id=h.id, fecha=fecha, tipo="salida", revisar=True,
                     minutos=carga(tenant, "salida", p.factor(h)), notas="Salida no prevista")
        db.add(s)
        notificar_varios(db, tenant, con_rol(db, tenant.id, ("gobernanta", "subgobernanta"), h.hotel_id),
                         f"Salida no prevista en la {h.numero}", "Está sin asignar", "/reparto")
    elif s.tipo not in TIPOS_CON_SALIDA:
        if s.estado in ("hecha", "revisada"):
            # Ya se hizo como cliente: la habitación vuelve a necesitar una limpieza de salida.
            s.estado = "pendiente"
            s.fin = None
        s.tipo = "salida_entrada" if s.hora_llegada else "salida"
        s.minutos = carga(tenant, s.tipo, p.factor(h))
        s.revisar = True
    s.salida_hecha = True
    h.ocupacion = "vacia"
    if h.limpieza != "en_curso":
        h.limpieza = "sucia"
    if s.asignado_id:
        notificar(db, tenant, db.get(Usuario, s.asignado_id), f"Ya puedes hacer la {h.numero}", "El cliente ha salido", "/mi-hoja")
    db.flush()
    return s


def entrada_cliente(db: Session, h: Habitacion, u: Usuario) -> str | None:
    """Recepción da la habitación a un cliente. Devuelve un aviso si no estaba revisada (se permite: decide recepción)."""
    if u.rol not in ROLES_RECEPCION:
        raise ErrorPisos("Solo recepción registra entradas")
    if h.bloqueo == "fuera_orden":
        raise ErrorPisos(f"La {h.numero} está fuera de orden")
    aviso = None if h.limpieza == "revisada" else f"Ojo: la {h.numero} no estaba revisada ({h.limpieza})"
    h.ocupacion = "ocupada"
    return aviso


def prioridad(s: Servicio, valor: int) -> None:
    if valor not in (0, 1, 2):
        raise ErrorPisos("Prioridad no válida")
    s.prioridad = valor


# ---- Bloqueos e incidencias -------------------------------------------------------------------------------------

def actualizar_bloqueo(db: Session, tenant: Tenant, h: Habitacion) -> None:
    """Fuera de orden mientras tenga alguna incidencia abierta que bloquee. Al quedar libre: a limpiar y aviso."""
    abiertas = db.execute(select(Incidencia.id).where(Incidencia.tenant_id == tenant.id, Incidencia.habitacion_id == h.id,
                                                      Incidencia.bloquea.is_(True), Incidencia.estado != "resuelta")).first()
    if abiertas and h.bloqueo != "fuera_orden":
        h.bloqueo, h.bloqueo_motivo = "fuera_orden", "Incidencia abierta"
    elif not abiertas and h.bloqueo == "fuera_orden" and h.bloqueo_motivo == "Incidencia abierta":
        h.bloqueo, h.bloqueo_motivo = "", ""
        h.limpieza = "sucia"
        notificar_varios(db, tenant, con_rol(db, tenant.id, ("gobernanta", "subgobernanta", "recepcion"), h.hotel_id),
                         f"Habitación {h.numero} desbloqueada", "Reparada: falta limpiarla y revisarla", "/pisos")
