"""Cuadrante del equipo: turnos, días, comprobación legal, optimizador, publicación y ausencias.

Base legal (comprobada en el texto oficial el 30/10/2026; las cifras son AJUSTES, cada empresa pone las de su convenio):
- ET art. 34.6 (calendario laboral expuesto), 34.3 (doce horas entre jornadas), 37.1 (descanso semanal mínimo).
- RD 1561/1995 arts. 6, 7 y 9 (hostelería: acumulación del medio día y reducción a diez horas solo por convenio).
- Convenio de hostelería de S/C de Tenerife 2025-2028 (BOP 154, 22/12/2025): art. 22 (turnos con horario y descansos
  expuestos con una semana de antelación; los cambios, por escrito a la persona), art. 26.3 (doce horas), art. 26.5 (dos
  días de descanso semanal consecutivos), art. 27 (14 festivos; calendario de vacaciones).

El optimizador (OR-Tools CP-SAT, licencia Apache 2.0) busca la combinación que cumple la cobertura mínima y las reglas
y, entre las válidas, la que da MÁS DESCANSO y lo reparte de forma JUSTA: fines de semana libres repartidos por igual,
libres juntos, deseos de librar cumplidos y pocos cambios de turno de un día a otro. Todas las reglas son «blandas» con
mucho peso: siempre devuelve un cuadrante y dice qué no ha podido cumplir (p. ej. falta personal), nunca se queda colgado.
"""

from __future__ import annotations

import time as reloj
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ajustes_empresa import ajuste
from app.modelos import (
    CODIGOS_DIA, CambioCuadrante, Cobertura, DiaCuadrante, Festivo, Hotel, PublicacionCuadrante, SolicitudAusencia, Tenant,
    Turno, Usuario,
)
from app.servicios.comun import notificar

DEPARTAMENTOS = {
    "pisos": ("Pisos", ("gobernanta", "subgobernanta", "camarera", "valet", "lenceria", "limpieza")),
    "recepcion": ("Recepción", ("recepcion",)),
    "mantenimiento": ("Mantenimiento", ("mantenimiento",)),
}
AUSENCIAS = ("vacaciones", "permiso", "baja", "festivo", "formacion")
TURNOS_INICIALES = [("M", "Mañana", "08:00", "16:00", "azul", 1), ("T", "Tarde", "15:00", "23:00", "naranja", 2),
                    ("N", "Noche", "23:00", "07:00", "morado", 3)]
# Peso de las reglas legales: siempre por encima de la cobertura (1000 por persona que falta) y del descanso de calidad.
# Si falta gente, sale como falta de personal, nunca como un cuadrante que incumple.
LEGAL = 6000
COLORES = ("azul", "naranja", "morado", "verde", "rosa", "gris")
NOMBRES_DIA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


class ErrorCuadrante(ValueError):
    pass


def departamento_de(rol: str) -> str:
    return next((k for k, (_n, roles) in DEPARTAMENTOS.items() if rol in roles), "pisos")


# ---- Turnos ----------------------------------------------------------------------------------------------------

def _hm(texto: str) -> int:
    h, m = texto.split(":")
    return int(h) * 60 + int(m)


def tramos(t: Turno) -> list[tuple[int, int]]:
    """Tramos en minutos desde las 00:00 del día del turno (el fin puede pasar de 1440 si acaba al día siguiente)."""
    res = []
    for a, b in ((t.inicio, t.fin), (t.inicio2, t.fin2)):
        if a and b:
            ini, fin = _hm(a), _hm(b)
            res.append((ini, fin + 1440 if fin <= ini else fin))
    return res


def minutos(t: Turno) -> int:
    return sum(b - a for a, b in tramos(t))


def descanso_horas(t1: Turno, t2: Turno) -> float:
    """Horas entre el fin de t1 un día y el inicio de t2 al día siguiente."""
    fin = max(b for _a, b in tramos(t1))
    ini = min(a for a, _b in tramos(t2)) + 1440
    return (ini - fin) / 60


def turnos_de(db: Session, tenant: Tenant, solo_activos: bool = True) -> list[Turno]:
    """Turnos de la empresa; la primera vez se crean Mañana, Tarde y Noche para empezar (se cambian en Configuración)."""
    lista = list(db.execute(select(Turno).where(Turno.tenant_id == tenant.id).order_by(Turno.orden, Turno.codigo)).scalars())
    if not lista:
        for codigo, nombre, ini, fin, color, orden in TURNOS_INICIALES:
            db.add(Turno(tenant_id=tenant.id, codigo=codigo, nombre=nombre, inicio=ini, fin=fin, color=color, orden=orden))
        db.flush()
        return turnos_de(db, tenant, solo_activos)
    return [t for t in lista if t.activo or not solo_activos]


def validar_turno(codigo: str, nombre: str, ini: str, fin: str, ini2: str = "", fin2: str = "") -> str | None:
    import re
    hora = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
    if not re.fullmatch(r"[A-Z0-9]{1,4}", codigo or ""):
        return "El código son 1 a 4 letras o números (M, T, N, P1…)"
    if codigo in CODIGOS_DIA.values():
        return f"El código {codigo} ya se usa para otra cosa (L libre, V vacaciones…)"
    if not nombre.strip():
        return "Escribe el nombre del turno"
    if not (hora.match(ini) and hora.match(fin)) or ini == fin:
        return "Las horas van en formato HH:MM y el inicio no puede ser igual al fin"
    if bool(ini2) != bool(fin2) or (ini2 and not (hora.match(ini2) and hora.match(fin2))):
        return "En un turno partido pon el inicio y el fin del segundo tramo"
    return None


# ---- Personas, días y festivos -----------------------------------------------------------------------------------

def personas(db: Session, tenant: Tenant, hotel: Hotel, depto: str) -> list[Usuario]:
    roles = DEPARTAMENTOS[depto][1]
    orden = {r: i for i, r in enumerate(roles)}
    gente = db.execute(select(Usuario).where(Usuario.tenant_id == tenant.id, Usuario.activo.is_(True), Usuario.rol.in_(roles),
                                             (Usuario.hotel_id == hotel.id) | Usuario.hotel_id.is_(None))).scalars().all()
    return sorted(gente, key=lambda u: (orden[u.rol], u.nombre))


def dias(db: Session, tenant_id, ids, desde: date, hasta: date) -> dict:
    if not ids:
        return {}
    filas = db.execute(select(DiaCuadrante).where(DiaCuadrante.tenant_id == tenant_id, DiaCuadrante.usuario_id.in_(list(ids)),
                                                  DiaCuadrante.fecha >= desde, DiaCuadrante.fecha <= hasta)).scalars()
    return {(x.usuario_id, x.fecha): x for x in filas}


def festivos(db: Session, tenant_id, hotel_id, desde: date, hasta: date) -> dict:
    return dict(db.execute(select(Festivo.fecha, Festivo.nombre).where(Festivo.tenant_id == tenant_id, Festivo.hotel_id == hotel_id,
                                                                       Festivo.fecha >= desde, Festivo.fecha <= hasta)).all())


def coberturas(db: Session, tenant_id, hotel_id) -> dict:
    """{(rol, turno_id, dia_semana): minimo}"""
    return {(c.rol, c.turno_id, c.dia_semana): c.minimo for c in db.execute(select(Cobertura).where(
        Cobertura.tenant_id == tenant_id, Cobertura.hotel_id == hotel_id, Cobertura.minimo > 0)).scalars()}


def rango(desde: date, hasta: date) -> list[date]:
    return [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]


def mes(anio: int, m: int) -> tuple[date, date]:
    desde = date(anio, m, 1)
    return desde, date(anio + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


def etiqueta(x: DiaCuadrante | None, turnos: dict) -> str:
    if x is None:
        return "—"
    if x.tipo == "turno":
        t = turnos.get(x.turno_id)
        return t.codigo if t else "?"
    return CODIGOS_DIA.get(x.tipo, "?")


def texto(x: DiaCuadrante | None, turnos: dict) -> str:
    """Descripción para el registro de cambios: «Mañana (08:00-16:00)», «Libre»…"""
    if x is None:
        return "Sin asignar"
    if x.tipo == "turno":
        t = turnos.get(x.turno_id)
        return f"{t.nombre} ({t.inicio}-{t.fin})" if t else "Turno"
    from app.modelos import TIPOS_DIA
    return TIPOS_DIA.get(x.tipo, x.tipo)


# ---- Comprobación legal ----------------------------------------------------------------------------------------

@dataclass
class Aviso:
    usuario_id: uuid.UUID | None
    fecha: date
    texto: str
    grave: bool = True


def _semanas(desde: date, hasta: date) -> list[list[date]]:
    """Semanas de lunes a domingo. La primera empieza el lunes ANTERIOR al periodo (sus días previos son contexto ya
    puesto: así una semana partida por el mes se mide entera); la última se recorta al final del periodo."""
    res: list[list[date]] = []
    for d in rango(desde - timedelta(days=desde.weekday()), hasta):
        if not res or d.weekday() == 0:
            res.append([])
        res[-1].append(d)
    return res


def _tope_minutos(horas_semana: int, dias_semana: int, turno_min: int) -> int:
    """Minutos de trabajo permitidos en una semana: completa, los del contrato; recortada al final del periodo, la parte
    proporcional redondeada HACIA ARRIBA a turnos completos (en una semana de un día cabe un turno de 8 h)."""
    if dias_semana >= 7:
        return horas_semana * 60
    import math
    proporcional = horas_semana * 60 * dias_semana / 7
    return int(math.ceil(proporcional / max(turno_min, 1)) * max(turno_min, 1))


def _libres_requeridos(disponibles: int, dias_semana: int, libres_semana: int) -> int:
    """Libres que tocan en los días disponibles de la semana. En una semana cortada se redondea al entero más cercano: si
    se redondeara hacia abajo, el periodo siguiente heredaría el libre que falta y lo pondría a todos el mismo día."""
    return round(disponibles * libres_semana / 7)


def comprobar(db: Session, tenant: Tenant, hotel: Hotel, depto: str, desde: date, hasta: date) -> list[Aviso]:
    gente = personas(db, tenant, hotel, depto)
    turnos = {t.id: t for t in turnos_de(db, tenant, solo_activos=False)}
    max_seg = int(ajuste(tenant, "max_dias_seguidos") or 0)
    previo = desde - timedelta(days=max(max_seg + 1, 7))
    celdas = dias(db, tenant.id, [u.id for u in gente], previo, hasta)
    roles_depto = DEPARTAMENTOS[depto][1]
    cob = {k: v for k, v in coberturas(db, tenant.id, hotel.id).items() if k[0] in roles_depto}
    turno_min = minutos(turnos_de(db, tenant)[0]) if turnos else 480
    horas_min = float(ajuste(tenant, "descanso_entre_jornadas_horas"))
    libres_sem = int(ajuste(tenant, "libres_semana"))
    avisos: list[Aviso] = []
    for u in gente:
        seguidos = 0
        for d in rango(previo, hasta):
            x = celdas.get((u.id, d))
            seguidos = seguidos + 1 if x is not None and x.tipo == "turno" else 0
            if d < desde:
                continue
            if x is None:
                avisos.append(Aviso(u.id, d, f"{u.nombre}: día sin asignar", False))
                continue
            if max_seg and seguidos == max_seg + 1:
                avisos.append(Aviso(u.id, d, f"{u.nombre}: más de {max_seg} días seguidos trabajando"))
            ayer = celdas.get((u.id, d - timedelta(days=1)))
            if x.tipo == "turno" and ayer is not None and ayer.tipo == "turno" and ayer.turno_id in turnos and x.turno_id in turnos:
                h = descanso_horas(turnos[ayer.turno_id], turnos[x.turno_id])
                if h < horas_min:
                    avisos.append(Aviso(u.id, d, f"{u.nombre}: solo {h:g} h de descanso entre jornadas (mínimo {horas_min:g} h)"))
        for semana_entera in _semanas(desde, hasta):
            semana = [d for d in semana_entera if d >= desde or (u.id, d) in celdas]
            celdas_sem = [celdas.get((u.id, d)) for d in semana]
            if not semana or any(c is None for c in celdas_sem):
                continue
            disponibles = sum(1 for c in celdas_sem if c.tipo not in AUSENCIAS)
            requeridos = _libres_requeridos(disponibles, len(semana), libres_sem)
            libres = [d for d, c in zip(semana, celdas_sem) if c.tipo == "libre"]
            if len(libres) < requeridos:
                avisos.append(Aviso(u.id, semana[0], f"{u.nombre}: {len(libres)} días libres la semana del {semana[0]:%d/%m} (corresponden {requeridos})"))
            if ajuste(tenant, "libres_consecutivos") and len(semana) == 7 and requeridos >= 2 and len(libres) >= 2:
                # Un bloque de libres que empieza la semana anterior (domingo-lunes) cuenta como seguido, igual que en el optimizador.
                def es_libre(d):
                    c = celdas.get((u.id, d))
                    return c is not None and c.tipo == "libre"
                inicios = sum(1 for d in libres if not es_libre(d - timedelta(days=1)))
                if inicios > 1:
                    avisos.append(Aviso(u.id, semana[0], f"{u.nombre}: los días libres de la semana del {semana[0]:%d/%m} no son seguidos"))
            minutos_sem = sum(minutos(turnos[c.turno_id]) for c in celdas_sem if c.tipo == "turno" and c.turno_id in turnos)
            tope = _tope_minutos(u.horas_semana, len(semana), turno_min)
            if minutos_sem > tope:
                avisos.append(Aviso(u.id, semana[0], f"{u.nombre}: {minutos_sem / 60:g} h la semana del {semana[0]:%d/%m} (contrato de {u.horas_semana} h)"))
    from app.permisos import NOMBRES_ROL
    faltas: dict = {}
    for d in rango(desde, hasta):
        for (rol, tid, ds), minimo in cob.items():
            if ds != d.weekday() or tid not in turnos:
                continue
            hay = sum(1 for u in gente if u.rol == rol and (x := celdas.get((u.id, d))) is not None and x.tipo == "turno" and x.turno_id == tid)
            if hay < minimo:
                faltas.setdefault((rol, tid), []).append((d, hay, minimo))
    for (rol, tid), lista in faltas.items():
        donde = f"{turnos[tid].nombre} ({NOMBRES_ROL.get(rol, rol)})"
        if len(lista) <= 3:
            for d, hay, minimo in lista:
                avisos.append(Aviso(None, d, f"{d:%d/%m}: {hay} de {minimo} en {donde}", False))
        else:
            dias_txt = ", ".join(f"{d:%d/%m}" for d, _h, _m in lista[:6]) + (" …" if len(lista) > 6 else "")
            avisos.append(Aviso(None, lista[0][0], f"Falta personal en {donde} {len(lista)} días: {dias_txt}", False))
    return avisos


# ---- Optimizador -----------------------------------------------------------------------------------------------

@dataclass
class Resultado:
    estado: str
    segundos: float
    cambiadas: int
    faltas: list[str] = field(default_factory=list)
    findes: dict = field(default_factory=dict)  # usuario_id -> fines de semana libres completos
    deseos: tuple[int, int] = (0, 0)  # cumplidos, pedidos


def _turnos_por_rol(turnos: list[Turno], cob: dict, roles) -> dict:
    """Turnos que puede hacer cada puesto: los que tienen cobertura definida para él; si no tiene ninguna, el primero."""
    res = {}
    for rol in roles:
        con = [t for t in turnos if any(r == rol and tid == t.id for (r, tid, _d) in cob)]
        res[rol] = con or turnos[:1]
    return res


def optimizar(db: Session, tenant: Tenant, hotel: Hotel, depto: str, desde: date, hasta: date, respetar_manual: bool = True,
              segundos: float = 20.0) -> Resultado:
    from ortools.sat.python import cp_model

    inicio_calc = reloj.monotonic()
    gente = personas(db, tenant, hotel, depto)
    if not gente:
        raise ErrorCuadrante("No hay personas en este departamento")
    turnos = turnos_de(db, tenant)
    if not turnos:
        raise ErrorCuadrante("No hay turnos activos")
    tmap = {t.id: t for t in turnos_de(db, tenant, solo_activos=False)}
    cob = {k: v for k, v in coberturas(db, tenant.id, hotel.id).items() if k[0] in DEPARTAMENTOS[depto][1]}
    por_rol = _turnos_por_rol(turnos, cob, DEPARTAMENTOS[depto][1])
    max_seg = int(ajuste(tenant, "max_dias_seguidos") or 0)
    previo = desde - timedelta(days=max(max_seg + 1, 7))
    periodo = rango(desde, hasta)
    celdas = dias(db, tenant.id, [u.id for u in gente], previo, hasta)
    horas_min = float(ajuste(tenant, "descanso_entre_jornadas_horas"))
    libres_sem = int(ajuste(tenant, "libres_semana"))
    deseos = {(s.usuario_id, d) for s in db.execute(select(SolicitudAusencia).where(
        SolicitudAusencia.tenant_id == tenant.id, SolicitudAusencia.tipo == "librar", SolicitudAusencia.estado.in_(("pendiente", "aprobada")),
        SolicitudAusencia.desde <= hasta, SolicitudAusencia.hasta >= desde)).scalars() for d in rango(s.desde, s.hasta)}

    def fija(x: DiaCuadrante | None) -> bool:
        return x is not None and (x.bloqueado or x.tipo in AUSENCIAS or (respetar_manual and x.origen == "manual"))

    m = cp_model.CpModel()
    trab: dict = {}   # (u, d, t) -> var o constante 0/1
    libre: dict = {}  # (u, d) -> var o constante
    for u in gente:
        permitidos = por_rol[u.rol]
        for d in rango(previo, hasta):
            x = celdas.get((u.id, d))
            if d < desde or fija(x):
                # Contexto anterior o casilla fija: constantes.
                for t in turnos:
                    trab[u.id, d, t.id] = 1 if (x is not None and x.tipo == "turno" and x.turno_id == t.id) else 0
                libre[u.id, d] = 1 if (x is not None and x.tipo == "libre") else 0
                continue
            vs = [m.NewBoolVar("") for _ in permitidos]
            for t in turnos:
                trab[u.id, d, t.id] = 0
            for t, v in zip(permitidos, vs):
                trab[u.id, d, t.id] = v
            lv = m.NewBoolVar("")
            libre[u.id, d] = lv
            m.Add(sum(vs) + lv == 1)

    def es_var(v) -> bool:
        return not isinstance(v, int)

    penal = []  # (peso, expresión) a minimizar
    premio = []  # (peso, expresión) a maximizar
    # Descanso entre jornadas: pares de turnos incompatibles en días seguidos.
    malos = [(a.id, b.id) for a in turnos for b in turnos if descanso_horas(a, b) < horas_min]
    for u in gente:
        for d in rango(previo, hasta - timedelta(days=1)):
            d2 = d + timedelta(days=1)
            if d2 < desde:
                continue
            for a, b in malos:
                va, vb = trab[u.id, d, a], trab[u.id, d2, b]
                if es_var(va) or es_var(vb):
                    exceso = m.NewBoolVar("")
                    m.Add(va + vb <= 1 + exceso)
                    penal.append((LEGAL, exceso))
    # Días seguidos trabajando.
    todos = rango(previo, hasta)
    for u in gente if max_seg else []:
        for i in range(len(todos) - max_seg):
            ventana = todos[i:i + max_seg + 1]
            if ventana[-1] < desde:
                continue
            expr = [trab[u.id, d, t.id] for d in ventana for t in turnos]
            if any(es_var(v) for v in expr):
                exceso = m.NewIntVar(0, max_seg + 1, "")
                m.Add(sum(expr) <= max_seg + exceso)
                penal.append((LEGAL, exceso))
    # Descanso semanal, libres seguidos y horas del contrato, por semana.
    for u in gente:
        for semana_entera in _semanas(desde, hasta):
            # Los días anteriores al periodo solo cuentan si ya tienen algo puesto (si no, se desconocen).
            semana = [d for d in semana_entera if d >= desde or (u.id, d) in celdas]
            disponibles = [d for d in semana if not (celdas.get((u.id, d)) is not None and celdas[(u.id, d)].tipo in AUSENCIAS)]
            requeridos = _libres_requeridos(len(disponibles), len(semana), libres_sem)
            lib = [libre[u.id, d] for d in disponibles]
            if requeridos and any(es_var(v) for v in lib):
                falta = m.NewIntVar(0, 7, "")
                m.Add(sum(lib) + falta >= requeridos)
                penal.append((LEGAL, falta))
            if ajuste(tenant, "libres_consecutivos") and requeridos >= 2 and len(semana) >= 2:
                inicios = []
                for i, d in enumerate(semana):
                    ant = libre[u.id, d - timedelta(days=1)] if (u.id, d - timedelta(days=1)) in libre else 0
                    s_ = m.NewBoolVar("")
                    m.Add(s_ >= libre[u.id, d] - ant)
                    inicios.append(s_)
                extra = m.NewIntVar(0, 7, "")
                m.Add(sum(inicios) <= 1 + extra)
                penal.append((LEGAL, extra))
            minutos_sem = sum(minutos(t) * trab[u.id, d, t.id] for d in semana for t in turnos)
            tope = _tope_minutos(u.horas_semana, len(semana), minutos(turnos[0]))
            sobra = m.NewIntVar(0, 7 * 24 * 60, "")
            m.Add(minutos_sem <= tope + sobra)
            penal.append((LEGAL // 60, sobra))  # por minuto de más sobre el contrato
            # Horas por debajo del contrato: que nadie libre de más para ganar fines de semana.
            debajo = m.NewIntVar(0, 7 * 24 * 60, "")
            m.Add(minutos_sem + debajo >= min(tope, minutos(turnos[0]) * (len(disponibles) - requeridos)))
            penal.append((1, debajo))  # 60 por hora de menos
    # Cobertura mínima por puesto, turno y día.
    faltas_vars = []
    for d in periodo:
        for (rol, tid, ds), minimo in cob.items():
            if ds != d.weekday() or tid not in tmap:
                continue
            expr = [trab[u.id, d, tid] for u in gente if u.rol == rol and (u.id, d, tid) in trab]
            falta = m.NewIntVar(0, minimo, "")
            m.Add(sum(expr) + falta >= minimo)
            penal.append((1000, falta))
            faltas_vars.append((d, rol, tid, minimo, falta))
    # Descanso de calidad: fines de semana libres completos, repartidos por igual; deseos de librar; estabilidad de turno.
    findes_vars: dict = {}
    for u in gente:
        lista = []
        for d in periodo:
            if d.weekday() == 5 and d + timedelta(days=1) <= hasta:
                f = m.NewBoolVar("")
                a, b = libre[u.id, d], libre[u.id, d + timedelta(days=1)]
                m.Add(f <= a)
                m.Add(f <= b)
                lista.append(f)
        findes_vars[u.id] = lista
        premio.append((50, sum(lista)))
    if findes_vars and any(findes_vars.values()):
        minimo_findes = m.NewIntVar(0, 6, "")
        for u in gente:
            m.Add(minimo_findes <= sum(findes_vars[u.id]))
        premio.append((80, minimo_findes))
    for (uid, d) in deseos:
        if (uid, d) in libre and desde <= d <= hasta:
            premio.append((90, libre[uid, d]))
    for u in gente:
        for d in periodo[1:]:
            for t in por_rol[u.rol]:
                a, b = trab[u.id, d - timedelta(days=1), t.id], trab[u.id, d, t.id]
                if es_var(a) or es_var(b):
                    # Cambiar de turno de un día al siguiente (sin librar entre medias) penaliza un poco.
                    cambio = m.NewBoolVar("")
                    otros = [trab[u.id, d, o.id] for o in turnos if o.id != t.id]
                    m.Add(cambio >= a + sum(otros) - 1)
                    penal.append((8, cambio))
    m.Maximize(sum(p * e for p, e in premio) - sum(p * e for p, e in penal))
    resolutor = cp_model.CpSolver()
    resolutor.parameters.max_time_in_seconds = segundos
    resolutor.parameters.num_search_workers = 8
    estado = resolutor.Solve(m)
    if estado not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise ErrorCuadrante("No se ha encontrado ningún cuadrante: revisa los días fijados a mano")
    val = lambda v: v if isinstance(v, int) else resolutor.Value(v)  # noqa: E731
    cambiadas = 0
    for u in gente:
        for d in periodo:
            x = celdas.get((u.id, d))
            if fija(x):
                continue
            t = next((t for t in turnos if val(trab[u.id, d, t.id])), None)
            tipo, tid = ("turno", t.id) if t else ("libre", None)
            if x is None:
                db.add(DiaCuadrante(tenant_id=tenant.id, hotel_id=hotel.id, usuario_id=u.id, fecha=d, tipo=tipo, turno_id=tid, origen="optimizador"))
                cambiadas += 1
            elif (x.tipo, x.turno_id) != (tipo, tid):
                x.tipo, x.turno_id, x.origen = tipo, tid, "optimizador"
                cambiadas += 1
    db.flush()
    from app.permisos import NOMBRES_ROL
    faltas = [f"{d:%d/%m} {tmap[tid].nombre}: faltan {val(f)} de {minimo} ({NOMBRES_ROL.get(rol, rol)})"
              for d, rol, tid, minimo, f in faltas_vars if val(f)]
    cumplidos = sum(1 for (uid, d) in deseos if (uid, d) in libre and desde <= d <= hasta and val(libre[uid, d]))
    pedidos = sum(1 for (uid, d) in deseos if (uid, d) in libre and desde <= d <= hasta)
    return Resultado("óptimo" if estado == cp_model.OPTIMAL else "bueno (límite de tiempo)", round(reloj.monotonic() - inicio_calc, 1),
                     cambiadas, faltas, {u.id: sum(val(f) for f in findes_vars[u.id]) for u in gente}, (cumplidos, pedidos))


# ---- Publicar y cambiar ----------------------------------------------------------------------------------------

def publicado(db: Session, tenant_id, hotel_id, depto: str, fecha: date) -> PublicacionCuadrante | None:
    return db.execute(select(PublicacionCuadrante).where(
        PublicacionCuadrante.tenant_id == tenant_id, PublicacionCuadrante.hotel_id == hotel_id, PublicacionCuadrante.departamento == depto,
        PublicacionCuadrante.desde <= fecha, PublicacionCuadrante.hasta >= fecha).order_by(PublicacionCuadrante.publicado.desc())).scalars().first()


def publicar(db: Session, tenant: Tenant, hotel: Hotel, depto: str, desde: date, hasta: date, quien: Usuario, hoy: date) -> PublicacionCuadrante:
    gente = personas(db, tenant, hotel, depto)
    celdas = dias(db, tenant.id, [u.id for u in gente], desde, hasta)
    vacias = sum(1 for u in gente for d in rango(desde, hasta) if (u.id, d) not in celdas)
    if vacias:
        raise ErrorCuadrante(f"Quedan {vacias} días sin asignar: complétalos u optimiza antes de publicar")
    p = PublicacionCuadrante(tenant_id=tenant.id, hotel_id=hotel.id, departamento=depto, desde=desde, hasta=hasta,
                             publicado_por_id=quien.id, antelacion_dias=(desde - hoy).days)
    db.add(p)
    for u in gente:
        notificar(db, tenant, u, "Cuadrante publicado", f"Del {desde:%d/%m} al {hasta:%d/%m}", "/cuadrante/mio")
    db.flush()
    return p


def poner(db: Session, tenant: Tenant, hotel: Hotel, persona: Usuario, fecha: date, valor: str, quien: Usuario, motivo: str,
          hoy: date, origen: str = "manual") -> CambioCuadrante | None:
    """Pone una casilla. «valor»: id de turno, «libre», «vacaciones»… o «borrar». Si el día ya está publicado (y no ha
    pasado), hace falta un motivo: queda por escrito y se avisa a la persona."""
    from app.modelos import TIPOS_DIA
    tmap = {t.id: t for t in turnos_de(db, tenant, solo_activos=False)}
    x = db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == persona.id, DiaCuadrante.fecha == fecha)).scalar_one_or_none()
    antes = texto(x, tmap)
    if valor == "borrar":
        nuevo_tipo, nuevo_turno = None, None
    elif valor in TIPOS_DIA and valor != "turno":
        nuevo_tipo, nuevo_turno = valor, None
    else:
        try:
            tid = uuid.UUID(valor)
        except ValueError:
            raise ErrorCuadrante("Valor no válido") from None
        if tid not in tmap:
            raise ErrorCuadrante("Turno no encontrado")
        nuevo_tipo, nuevo_turno = "turno", tid
    if x is not None and (x.tipo, x.turno_id) == (nuevo_tipo, nuevo_turno):
        return None
    cambio = None
    depto = departamento_de(persona.rol)
    if fecha >= hoy and publicado(db, tenant.id, hotel.id, depto, fecha):
        motivo = (motivo or "").strip()
        if len(motivo) < 4:
            raise ErrorCuadrante("Ese día ya está publicado: explica el motivo del cambio (se le comunica por escrito)")
        if nuevo_tipo is None:
            raise ErrorCuadrante("Un día publicado no se deja sin asignar: ponle turno o libre")
    if nuevo_tipo is None:
        if x is not None:
            db.delete(x)
    elif x is None:
        x = DiaCuadrante(tenant_id=tenant.id, hotel_id=hotel.id, usuario_id=persona.id, fecha=fecha, tipo=nuevo_tipo, turno_id=nuevo_turno,
                         origen=origen, bloqueado=origen == "ausencia")
        db.add(x)
    else:
        x.tipo, x.turno_id, x.origen = nuevo_tipo, nuevo_turno, origen
        x.bloqueado = x.bloqueado or origen == "ausencia"
    if fecha >= hoy and publicado(db, tenant.id, hotel.id, depto, fecha):
        despues = texto(x, tmap) if nuevo_tipo else "Sin asignar"
        cambio = CambioCuadrante(tenant_id=tenant.id, usuario_id=persona.id, fecha=fecha, antes=antes[:60], despues=despues[:60],
                                 motivo=motivo[:300], hecho_por_id=quien.id)
        db.add(cambio)
        if persona.id != quien.id:
            notificar(db, tenant, persona, f"Cambio en tu cuadrante del {fecha:%d/%m}", f"{antes} → {despues}. Motivo: {motivo}",
                      "/cuadrante/mio", urgente=True)
    db.flush()
    return cambio


# ---- Ausencias -------------------------------------------------------------------------------------------------

def hotel_de(db: Session, tenant: Tenant, persona: Usuario) -> Hotel | None:
    if persona.hotel_id:
        return db.get(Hotel, persona.hotel_id)
    return db.execute(select(Hotel).where(Hotel.tenant_id == tenant.id, Hotel.activo.is_(True)).order_by(Hotel.nombre)).scalars().first()


def pedir_ausencia(db: Session, tenant: Tenant, persona: Usuario, tipo: str, desde: date | None, hasta: date | None, motivo: str,
                   comentario: str, hoy: date) -> SolicitudAusencia:
    """Solicitud de ausencia (web y aplicación móvil) con aviso a quien la resuelve."""
    from app.modelos import TIPOS_SOLICITUD
    from app.servicios.comun import con_rol, notificar_varios
    if desde is None:
        raise ErrorCuadrante("Indica las fechas")
    hasta = hasta or desde
    if tipo not in TIPOS_SOLICITUD:
        raise ErrorCuadrante("Elige qué pides")
    if hasta < desde or (hasta - desde).days > 60:
        raise ErrorCuadrante("Revisa las fechas (como mucho 60 días de una vez)")
    if desde < hoy - timedelta(days=30) and tipo != "baja":
        raise ErrorCuadrante("Las fechas ya han pasado")
    motivo = (motivo or "")[:80] if tipo == "permiso" else ""
    if tipo == "permiso" and not motivo:
        raise ErrorCuadrante("Indica el motivo del permiso")
    x = SolicitudAusencia(tenant_id=tenant.id, usuario_id=persona.id, tipo=tipo, motivo=motivo, desde=desde, hasta=hasta,
                          comentario=(comentario or "").strip()[:500])
    db.add(x)
    db.flush()
    roles = ("direccion", "gobernanta", "subgobernanta") if departamento_de(persona.rol) == "pisos" else ("direccion",)
    h = hotel_de(db, tenant, persona)
    notificar_varios(db, tenant, con_rol(db, tenant.id, roles, h.id if h else None), f"{persona.nombre} pide {TIPOS_SOLICITUD[tipo].lower()}",
                     f"Del {desde:%d/%m} al {hasta:%d/%m}", "/ausencias", excepto=persona.id)
    return x


def impacto(db: Session, tenant: Tenant, sol: SolicitudAusencia) -> list[str]:
    """Qué pasa si se aprueba: días en los que la cobertura quedaría por debajo del mínimo y cupo de vacaciones."""
    persona = db.get(Usuario, sol.usuario_id)
    hotel = hotel_de(db, tenant, persona)
    if hotel is None or sol.tipo == "librar":
        return []
    depto = departamento_de(persona.rol)
    gente = [u for u in personas(db, tenant, hotel, depto) if u.rol == persona.rol]
    celdas = dias(db, tenant.id, [u.id for u in gente], sol.desde, sol.hasta)
    cob = coberturas(db, tenant.id, hotel.id)
    tmap = {t.id: t for t in turnos_de(db, tenant, solo_activos=False)}
    res = []
    for d in rango(sol.desde, sol.hasta):
        mio = celdas.get((persona.id, d))
        if mio is not None and mio.tipo == "turno":
            minimo = cob.get((persona.rol, mio.turno_id, d.weekday()), 0)
            quedan = sum(1 for u in gente if u.id != persona.id and (x := celdas.get((u.id, d))) is not None and x.tipo == "turno"
                         and x.turno_id == mio.turno_id)
            if quedan < minimo:
                res.append(f"{NOMBRES_DIA[d.weekday()]} {d:%d/%m}: quedarían {quedan} en {tmap[mio.turno_id].nombre} (mínimo {minimo})")
        cupo = int(ajuste(tenant, "cupo_vacaciones") or 0)
        if sol.tipo == "vacaciones" and cupo:
            fuera = sum(1 for u in gente if u.id != persona.id and (x := celdas.get((u.id, d))) is not None and x.tipo == "vacaciones")
            if fuera >= cupo:
                res.append(f"{d:%d/%m}: ya hay {fuera} de vacaciones (cupo {cupo})")
    return res[:20]


def resolver(db: Session, tenant: Tenant, sol: SolicitudAusencia, revisor: Usuario, aprobar: bool, respuesta: str, hoy: date) -> None:
    if sol.estado != "pendiente":
        raise ErrorCuadrante("Esa solicitud ya está resuelta")
    if revisor.id == sol.usuario_id:
        raise ErrorCuadrante("No puedes resolver tu propia solicitud")
    persona = db.get(Usuario, sol.usuario_id)
    sol.estado = "aprobada" if aprobar else "rechazada"
    sol.respuesta, sol.revisado_por_id = (respuesta or "").strip()[:500], revisor.id
    from app.modelos import ahora
    sol.revisado_en = ahora()
    if aprobar and sol.tipo != "librar":
        hotel = hotel_de(db, tenant, persona)
        if hotel is not None:
            for d in rango(sol.desde, sol.hasta):
                poner(db, tenant, hotel, persona, d, sol.tipo, revisor, f"Solicitud de {sol.tipo} aprobada", hoy, origen="ausencia")
    from app.modelos import TIPOS_SOLICITUD
    notificar(db, tenant, persona, f"{TIPOS_SOLICITUD[sol.tipo]} {'aprobada' if aprobar else 'rechazada'}",
              f"Del {sol.desde:%d/%m} al {sol.hasta:%d/%m}" + (f". {sol.respuesta}" if sol.respuesta else ""), "/ausencias", urgente=not aprobar)


def resumen_persona(db: Session, tenant: Tenant, persona: Usuario, desde: date, hasta: date, festivos_dia: dict) -> dict:
    tmap = {t.id: t for t in turnos_de(db, tenant, solo_activos=False)}
    celdas = dias(db, tenant.id, [persona.id], desde, hasta)
    trab = [x for x in celdas.values() if x.tipo == "turno"]
    return {
        "horas": sum(minutos(tmap[x.turno_id]) for x in trab if x.turno_id in tmap) / 60,
        "trabajados": len(trab),
        "libres": sum(1 for x in celdas.values() if x.tipo == "libre"),
        "findes": sum(1 for d in rango(desde, hasta) if d.weekday() == 5 and d + timedelta(days=1) <= hasta
                      and getattr(celdas.get((persona.id, d)), "tipo", "") == "libre"
                      and getattr(celdas.get((persona.id, d + timedelta(days=1))), "tipo", "") == "libre"),
        "festivos_trabajados": sum(1 for x in trab if x.fecha in festivos_dia),
        "ausencias": sum(1 for x in celdas.values() if x.tipo in AUSENCIAS),
    }


def turno_de_hoy(db: Session, persona: Usuario, fecha: date) -> DiaCuadrante | None:
    return db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == persona.id, DiaCuadrante.fecha == fecha)).scalar_one_or_none()


def ahora_local(tenant: Tenant) -> datetime:
    from app.web import zona
    return datetime.now(zona(tenant))


def a_hora(texto_hora: str) -> time:
    h, m = texto_hora.split(":")
    return time(int(h), int(m))
