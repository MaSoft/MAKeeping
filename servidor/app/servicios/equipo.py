"""Cambios de turno entre compañeras, plan de vacaciones con sorteo e informe de carga de trabajo.

- Cambio de turno: dos personas del mismo departamento intercambian lo que tienen puesto un día (y, si quieren, otro día
  «de vuelta»). Antes de aprobar se simula y se pasa la comprobación legal: si a alguna le deja sin descanso, no se aprueba.
- Plan de vacaciones (convenio de hostelería de S/C de Tenerife 2025-2028, art. 27: calendario en los dos últimos meses
  del año, cupos y adjudicación por SORTEO): tramos con plazas, cada persona elige hasta tres por orden de preferencia y
  el sorteo fija un orden al azar; por ese orden, a cada una se le da el tramo que más quiere entre los que tienen plaza.
  El orden queda guardado para que cualquiera pueda comprobarlo.
- Informe de carga (mismo convenio, artículo de salud laboral: medición de tiempos de los «controles diarios» y análisis
  TRIMESTRAL de la carga en el Comité de Seguridad y Salud). La medición de tiempos es AGREGADA (mediana por tipo de
  servicio, solo con 10 o más mediciones): sirve para ajustar los minutos de referencia, no para comparar personas.
"""

from __future__ import annotations

import secrets
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ajustes_empresa import ajuste
from app.modelos import (
    TERMINADOS, TIPOS_SERVICIO, DiaCuadrante, Habitacion, Hotel, Intercambio, PlanVacaciones, PreferenciaVacaciones, Servicio,
    SolicitudAusencia, Tenant, TipoHabitacion, TramoVacaciones, Usuario,
)
from app.servicios import cuadrante as csvc
from app.servicios.comun import con_rol, notificar, notificar_varios

MIN_MEDICIONES = 10
MAX_PREFERENCIAS = 3


class ErrorEquipo(ValueError):
    pass


def ahora() -> datetime:
    return datetime.now(timezone.utc)


# ---- Cambios de turno --------------------------------------------------------------------------------------------

def _valor(x: DiaCuadrante | None) -> str | None:
    if x is None:
        return None
    return str(x.turno_id) if x.tipo == "turno" else x.tipo


def _celda(db: Session, uid, fecha: date) -> DiaCuadrante | None:
    return db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == uid, DiaCuadrante.fecha == fecha)).scalar_one_or_none()


def fechas_de(x: Intercambio) -> list[date]:
    return [x.fecha] + ([x.fecha_vuelta] if x.fecha_vuelta else [])


def validar_peticion(db: Session, tenant: Tenant, a: Usuario, b: Usuario, fechas: list[date], hoy: date) -> None:
    if a.id == b.id:
        raise ErrorEquipo("Elige a una compañera")
    if csvc.departamento_de(a.rol) != csvc.departamento_de(b.rol) or not b.activo:
        raise ErrorEquipo("Solo con alguien de tu mismo departamento")
    ha, hb = csvc.hotel_de(db, tenant, a), csvc.hotel_de(db, tenant, b)
    if ha is None or hb is None or ha.id != hb.id:
        raise ErrorEquipo("Solo con alguien de tu mismo hotel")
    if len(set(fechas)) != len(fechas):
        raise ErrorEquipo("El día de vuelta tiene que ser otro")
    for f in fechas:
        if f <= hoy:
            raise ErrorEquipo("Solo se pueden cambiar días que aún no han llegado")
        xa, xb = _celda(db, a.id, f), _celda(db, b.id, f)
        if xa is None or xb is None:
            raise ErrorEquipo(f"El {f:%d/%m} aún no está en el cuadrante de las dos")
        if xa.tipo in csvc.AUSENCIAS or xb.tipo in csvc.AUSENCIAS:
            raise ErrorEquipo(f"El {f:%d/%m} alguna de las dos tiene vacaciones, permiso o baja")
        if _valor(xa) == _valor(xb):
            raise ErrorEquipo(f"El {f:%d/%m} las dos tenéis lo mismo: no hay nada que cambiar")


def _aplicar(db: Session, tenant: Tenant, x: Intercambio, quien: Usuario, hoy: date, motivo: str) -> None:
    a, b = db.get(Usuario, x.solicitante_id), db.get(Usuario, x.companera_id)
    hotel = csvc.hotel_de(db, tenant, a)
    for f in fechas_de(x):
        va, vb = _valor(_celda(db, a.id, f)), _valor(_celda(db, b.id, f))
        csvc.poner(db, tenant, hotel, a, f, vb, quien, motivo, hoy)
        csvc.poner(db, tenant, hotel, b, f, va, quien, motivo, hoy)


def problemas(db: Session, tenant: Tenant, x: Intercambio, quien: Usuario, hoy: date) -> list[str]:
    """Simula el cambio y devuelve lo que incumpliría (descansos, horas, libres) para cualquiera de las dos. No guarda nada."""
    a = db.get(Usuario, x.solicitante_id)
    hotel = csvc.hotel_de(db, tenant, a)
    depto = csvc.departamento_de(a.rol)
    fs = fechas_de(x)
    desde, hasta = min(fs) - timedelta(days=7), max(fs) + timedelta(days=7)
    antes = {t.texto for t in csvc.comprobar(db, tenant, hotel, depto, desde, hasta) if t.grave}
    punto = db.begin_nested()
    try:
        _aplicar(db, tenant, x, quien, hoy, "Simulación de cambio de turno")
        db.flush()
        despues = [t for t in csvc.comprobar(db, tenant, hotel, depto, desde, hasta)
                   if t.grave and t.usuario_id in (x.solicitante_id, x.companera_id) and t.texto not in antes]
    finally:
        punto.rollback()
    return [t.texto for t in despues]


def pedir(db: Session, tenant: Tenant, a: Usuario, b: Usuario, fecha: date, vuelta: date | None, comentario: str, hoy: date) -> Intercambio:
    fechas = [fecha] + ([vuelta] if vuelta else [])
    validar_peticion(db, tenant, a, b, fechas, hoy)
    x = Intercambio(tenant_id=tenant.id, solicitante_id=a.id, companera_id=b.id, fecha=fecha, fecha_vuelta=vuelta, comentario=comentario[:300])
    db.add(x)
    db.flush()
    texto = f"El {fecha:%d/%m}" + (f" y el {vuelta:%d/%m}" if vuelta else "")
    notificar(db, tenant, b, f"{a.nombre} te propone cambiar el turno", texto, "/ausencias", urgente=True)
    return x


def responder(db: Session, tenant: Tenant, x: Intercambio, quien: Usuario, accion: str, respuesta: str, hoy: date) -> None:
    a, b = db.get(Usuario, x.solicitante_id), db.get(Usuario, x.companera_id)
    respuesta = (respuesta or "").strip()[:300]
    if accion in ("aceptar", "rechazar"):
        if quien.id != x.companera_id or x.estado != "propuesto":
            raise ErrorEquipo("Esta propuesta no está esperando tu respuesta")
        if accion == "rechazar":
            x.estado, x.respuesta = "rechazado", respuesta
            notificar(db, tenant, a, f"{b.nombre} no puede cambiar el turno", respuesta, "/ausencias")
            return
        validar_peticion(db, tenant, a, b, fechas_de(x), hoy)
        x.estado = "aceptado"
        roles = ("direccion", "gobernanta", "subgobernanta") if csvc.departamento_de(a.rol) == "pisos" else ("direccion",)
        hotel = csvc.hotel_de(db, tenant, a)
        notificar_varios(db, tenant, con_rol(db, tenant.id, roles, hotel.id if hotel else None), f"Cambio de turno: {a.nombre} y {b.nombre}",
                         f"El {x.fecha:%d/%m}", "/ausencias")
        notificar(db, tenant, a, f"{b.nombre} acepta el cambio de turno", "Falta que lo apruebe gobernanza", "/ausencias")
        return
    if accion in ("aprobar", "denegar"):
        if x.estado != "aceptado" or quien.id in (x.solicitante_id, x.companera_id):
            raise ErrorEquipo("Este cambio no está pendiente de tu aprobación")
        if accion == "denegar":
            x.estado, x.respuesta, x.resuelto_por_id = "denegado", respuesta, quien.id
            for p in (a, b):
                notificar(db, tenant, p, "Cambio de turno denegado", respuesta, "/ausencias")
            return
        validar_peticion(db, tenant, a, b, fechas_de(x), hoy)
        fallos = problemas(db, tenant, x, quien, hoy)
        if fallos:
            raise ErrorEquipo("No se puede aprobar: " + "; ".join(fallos[:3]))
        _aplicar(db, tenant, x, quien, hoy, f"Cambio de turno entre {a.nombre} y {b.nombre}")
        x.estado, x.respuesta, x.resuelto_por_id = "aprobado", respuesta, quien.id
        for p in (a, b):
            notificar(db, tenant, p, "Cambio de turno aprobado", f"Ya está en tu cuadrante (el {x.fecha:%d/%m})", "/cuadrante/mio")
        return
    if accion == "anular":
        if quien.id != x.solicitante_id or x.estado not in ("propuesto", "aceptado"):
            raise ErrorEquipo("Solo puedes anular tus propuestas pendientes")
        x.estado = "anulado"
        return
    raise ErrorEquipo("Acción no válida")


# ---- Plan de vacaciones ------------------------------------------------------------------------------------------

def plan_de(db: Session, tenant: Tenant, hotel: Hotel, depto: str, anio: int, crear: bool = False) -> PlanVacaciones | None:
    p = db.execute(select(PlanVacaciones).where(PlanVacaciones.tenant_id == tenant.id, PlanVacaciones.hotel_id == hotel.id,
                                                PlanVacaciones.departamento == depto, PlanVacaciones.anio == anio)).scalar_one_or_none()
    if p is None and crear:
        p = PlanVacaciones(tenant_id=tenant.id, hotel_id=hotel.id, departamento=depto, anio=anio)
        db.add(p)
        db.flush()
    return p


def tramos(db: Session, plan: PlanVacaciones) -> list[TramoVacaciones]:
    return list(db.execute(select(TramoVacaciones).where(TramoVacaciones.plan_id == plan.id).order_by(TramoVacaciones.desde)).scalars())


def preferencias(db: Session, plan: PlanVacaciones) -> list[PreferenciaVacaciones]:
    return list(db.execute(select(PreferenciaVacaciones).where(PreferenciaVacaciones.plan_id == plan.id)
                           .order_by(PreferenciaVacaciones.usuario_id, PreferenciaVacaciones.orden)).scalars())


def anadir_tramo(db: Session, tenant: Tenant, plan: PlanVacaciones, desde: date, hasta: date, plazas: int) -> TramoVacaciones:
    if plan.estado not in ("borrador", "abierto"):
        raise ErrorEquipo("El plan ya está sorteado")
    if hasta < desde or (hasta - desde).days > 60:
        raise ErrorEquipo("Revisa las fechas del tramo (como mucho 60 días)")
    if desde.year != plan.anio and hasta.year != plan.anio:
        raise ErrorEquipo(f"El tramo tiene que caer en {plan.anio}")
    if not 1 <= plazas <= 50:
        raise ErrorEquipo("Las plazas van de 1 a 50")
    t = TramoVacaciones(tenant_id=tenant.id, plan_id=plan.id, desde=desde, hasta=hasta, plazas=plazas)
    db.add(t)
    db.flush()
    return t


def elegir(db: Session, tenant: Tenant, plan: PlanVacaciones, persona: Usuario, ids_tramos: list) -> None:
    if plan.estado != "abierto":
        raise ErrorEquipo("El plan no está abierto a preferencias")
    validos = {t.id for t in tramos(db, plan)}
    elegidos = []
    for tid in ids_tramos:
        if tid in validos and tid not in elegidos:
            elegidos.append(tid)
    if len(elegidos) > MAX_PREFERENCIAS:
        raise ErrorEquipo(f"Como mucho {MAX_PREFERENCIAS} preferencias")
    for p in db.execute(select(PreferenciaVacaciones).where(PreferenciaVacaciones.plan_id == plan.id,
                                                            PreferenciaVacaciones.usuario_id == persona.id)).scalars():
        db.delete(p)
    db.flush()
    for i, tid in enumerate(elegidos, start=1):
        db.add(PreferenciaVacaciones(tenant_id=tenant.id, plan_id=plan.id, usuario_id=persona.id, tramo_id=tid, orden=i))
    db.flush()


def sortear(db: Session, tenant: Tenant, plan: PlanVacaciones, quien: Usuario) -> dict:
    if plan.estado != "abierto":
        raise ErrorEquipo("Primero abre el plan a preferencias")
    prefs = preferencias(db, plan)
    if not prefs:
        raise ErrorEquipo("Nadie ha elegido todavía")
    plazas = {t.id: t.plazas for t in tramos(db, plan)}
    por_persona: dict = defaultdict(list)
    for p in prefs:
        por_persona[p.usuario_id].append(p)
    orden = list(por_persona)
    secrets.SystemRandom().shuffle(orden)
    sin_plaza = []
    for uid in orden:
        for p in sorted(por_persona[uid], key=lambda x: x.orden):
            if plazas.get(p.tramo_id, 0) > 0:
                plazas[p.tramo_id] -= 1
                p.adjudicada = True
                break
        else:
            sin_plaza.append(uid)
    plan.orden = [str(u) for u in orden]
    plan.estado, plan.sorteado_en, plan.sorteado_por_id = "sorteado", ahora(), quien.id
    db.flush()
    for uid in orden:
        notificar(db, tenant, db.get(Usuario, uid), f"Sorteo de vacaciones {plan.anio}",
                  "No ha quedado plaza en tus tramos: habla con gobernanza" if uid in sin_plaza else "Ya puedes ver el tramo que te ha tocado",
                  "/vacaciones", urgente=uid in sin_plaza)
    return {"personas": len(orden), "sin_plaza": len(sin_plaza)}


def aplicar_plan(db: Session, tenant: Tenant, plan: PlanVacaciones, quien: Usuario, hoy: date) -> int:
    """Pasa lo adjudicado al cuadrante como vacaciones aprobadas."""
    if plan.estado != "sorteado":
        raise ErrorEquipo("Primero haz el sorteo")
    hotel = db.get(Hotel, plan.hotel_id)
    tmap = {t.id: t for t in tramos(db, plan)}
    n = 0
    for p in preferencias(db, plan):
        if not p.adjudicada:
            continue
        persona, t = db.get(Usuario, p.usuario_id), tmap[p.tramo_id]
        db.add(SolicitudAusencia(tenant_id=tenant.id, usuario_id=persona.id, tipo="vacaciones", desde=t.desde, hasta=t.hasta,
                                 comentario=f"Plan de vacaciones {plan.anio} (sorteo)", estado="aprobada", revisado_por_id=quien.id,
                                 revisado_en=ahora()))
        for d in csvc.rango(t.desde, t.hasta):
            csvc.poner(db, tenant, hotel, persona, d, "vacaciones", quien, f"Plan de vacaciones {plan.anio}", hoy, origen="ausencia")
        n += 1
    plan.estado = "aplicado"
    db.flush()
    return n


# ---- Informe de carga de trabajo ---------------------------------------------------------------------------------

def trimestre(anio: int, t: int) -> tuple[date, date]:
    desde = date(anio, 3 * (t - 1) + 1, 1)
    hasta = date(anio + (t == 4), (3 * t) % 12 + 1, 1) - timedelta(days=1)
    return desde, hasta


def informe_carga(db: Session, tenant: Tenant, hotel: Hotel, desde: date, hasta: date) -> dict:
    servs = list(db.execute(select(Servicio).where(Servicio.tenant_id == tenant.id, Servicio.hotel_id == hotel.id,
                                                   Servicio.fecha >= desde, Servicio.fecha <= hasta)).scalars())
    habs = {h.id: h for h in db.execute(select(Habitacion).where(Habitacion.hotel_id == hotel.id)).scalars()}
    tipos_hab = {t.id: t.nombre for t in db.execute(select(TipoHabitacion).where(TipoHabitacion.tenant_id == tenant.id)).scalars()}
    jornada = int(ajuste(tenant, "jornada_minutos"))
    tope = int(ajuste(tenant, "max_habitaciones") or 0)
    por: dict = defaultdict(lambda: {"dias": defaultdict(list)})
    for s in servs:
        if s.estado not in TERMINADOS or s.estado in ("anulada",):
            continue
        quien = s.hecho_por_id or s.asignado_id
        if quien:
            por[quien]["dias"][s.fecha].append(s)
    nombres = dict(db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == tenant.id)).all())
    filas = []
    totales = Counter()
    for uid, datos in por.items():
        dias = datos["dias"]
        todas = [s for lista in dias.values() for s in lista]
        por_tipo = Counter(s.tipo for s in todas)
        totales.update(por_tipo)
        cargas_dia = [sum(x.minutos + x.minutos_extra for x in lista) for lista in dias.values()]
        filas.append({
            "nombre": nombres.get(uid, "?"), "dias": len(dias), "habitaciones": len(todas), "por_tipo": por_tipo,
            "media": round(len(todas) / len(dias), 1) if dias else 0, "maximo": max((len(v) for v in dias.values()), default=0),
            "minutos_media": round(statistics.mean(cargas_dia)) if cargas_dia else 0,
            "dias_sobre_jornada": sum(1 for c in cargas_dia if c > jornada),
            "dias_sobre_tope": sum(1 for v in dias.values() if tope and len(v) > tope),
            "extra_pedido": sum(1 for s in todas if s.minutos_extra), "extra_minutos": sum(s.minutos_extra for s in todas),
        })
    filas.sort(key=lambda f: f["nombre"])
    # Medición de tiempos agregada: duración real de inicio a fin, por tipo de servicio y tipo de habitación.
    grupos: dict = defaultdict(list)
    referencia: dict = {}
    for s in servs:
        if s.inicio and s.fin and s.estado in ("hecha", "revisada"):
            m = (s.fin - s.inicio).total_seconds() / 60
            if 2 <= m <= 240:
                h = habs.get(s.habitacion_id)
                clave = (s.tipo, tipos_hab.get(h.tipo_id, "Sin tipo") if h else "Sin tipo")
                grupos[clave].append(m)
                referencia.setdefault(clave, s.minutos)
    medicion = []
    for (tipo, th), valores in sorted(grupos.items()):
        if len(valores) < MIN_MEDICIONES:
            medicion.append({"tipo": TIPOS_SERVICIO.get(tipo, tipo), "tipo_hab": th, "n": len(valores), "suficiente": False})
            continue
        valores.sort()
        p75 = valores[int(0.75 * (len(valores) - 1))]
        medicion.append({"tipo": TIPOS_SERVICIO.get(tipo, tipo), "tipo_hab": th, "n": len(valores), "suficiente": True,
                         "mediana": round(statistics.median(valores)), "p75": round(p75), "referencia": referencia.get((tipo, th), 0)})
    return {"filas": filas, "totales": totales, "medicion": medicion, "jornada": jornada, "tope": tope, "desde": desde, "hasta": hasta,
            "personas": len(filas), "habitaciones": sum(totales.values())}
