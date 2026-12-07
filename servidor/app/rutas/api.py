"""API de la aplicación móvil (la misma estructura que la de MASupport). JSON, token por dispositivo.

- Autenticación: «Authorization: Bearer mk_<prefijo>_<secreto>»; en la base de datos solo la huella. El dominio de la
  petición fija la empresa (igual que la web) y el token debe ser de esa empresa.
- Mismos permisos que la web. Sin cookies: no aplica CSRF.
- Sin cobertura: la APK guarda las operaciones y las reenvía con «Idempotency-Key»; una clave repetida devuelve la
  respuesta guardada y no aplica nada dos veces. Las horas tomadas sin conexión («momento») valen si son de los últimos
  7 días y no del futuro.
- Una acción que el servidor ya no puede hacer (p. ej. la habitación la terminó otra persona) responde 409 con el
  motivo: la APK la deja a la vista para descartarla y no la reintenta en bucle.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ajustes_empresa import ajuste
from app.bd import get_db
from app.contexto import Sesion, ip_de, tenant_actual
from app.limites import limitador
from app.modelos import (
    CODIGOS_DIA, DESTINOS, ESTADOS_INCIDENCIA, ESTADOS_SERVICIO, ESTADOS_SOLICITUD, PRIORIDADES, TERMINADOS, TIPOS_DIA, TIPOS_SERVICIO,
    TIPOS_SOLICITUD, CodigoVinculacion, Habitacion, Incidencia, Notificacion, OperacionApi, Servicio, SolicitudAusencia, Tenant,
    TokenDispositivo, Usuario,
)
from app.permisos import DESTINO_DE_ROL, NOMBRES_ROL, ROLES_GOBERNANZA, ROLES_REPARTO, exige_2fa
from app.seguridad.cifrado import descifrar
from app.seguridad.claves import comprobar_contrasena, comprobar_totp, coste_senuelo, huella, iguales, token_seguro
from app.servicios import cuadrante as csvc, incidencias as isvc, pisos as psvc
from app.servicios.comun import auditar, auditar_sin_sesion
from app.version import VERSION
from app.web import hoy_local

router = APIRouter(prefix="/api/v1")
# La aplicación no la usan Administración de personal ni la delegada de prevención (solo consultan en la web).
ROLES_APP = ("direccion", "gobernanta", "subgobernanta", "recepcion", "mantenimiento", "camarera", "valet", "lenceria", "limpieza")
PREFIJO = "mk"


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: datetime | None) -> str | None:
    return d.astimezone(timezone.utc).isoformat() if d else None


def _momento(texto: str | None) -> datetime | None:
    """Hora tomada en el móvil (sin conexión) si es razonable; si no, None (vale la del servidor)."""
    if not texto:
        return None
    try:
        d = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None or not (ahora() - timedelta(days=7) <= d <= ahora() + timedelta(minutes=5)):
        return None
    return d


def _emitir_token(db: Session, u: Usuario, nombre: str) -> str:
    prefijo = secrets.token_hex(4)  # solo [0-9a-f]: el token se separa por «_» y el secreto sí puede llevarlo
    completo = f"{PREFIJO}_{prefijo}_{token_seguro(32)}"
    db.add(TokenDispositivo(tenant_id=u.tenant_id, usuario_id=u.id, nombre=(nombre or "Móvil")[:80], prefijo=prefijo, hash=huella(completo)))
    return completo


def sesion_api(request: Request, authorization: str = Header(""), db: Session = Depends(get_db),
               tenant: Tenant = Depends(tenant_actual)) -> Sesion:
    valor = authorization.removeprefix("Bearer ").strip()
    partes = valor.split("_", 2)
    if len(partes) != 3 or partes[0] != PREFIJO:
        raise HTTPException(401, "Falta el token del dispositivo")
    t = db.execute(select(TokenDispositivo).where(TokenDispositivo.tenant_id == tenant.id, TokenDispositivo.prefijo == partes[1],
                                                  TokenDispositivo.revocado.is_(False))).scalar_one_or_none()
    if t is None or not iguales(t.hash, huella(valor)):
        raise HTTPException(401, "Dispositivo no vinculado o desvinculado")
    u = db.get(Usuario, t.usuario_id)
    if u is None or not u.activo or u.tenant_id != tenant.id or u.rol not in ROLES_APP:
        raise HTTPException(401, "Usuario sin acceso")
    if exige_2fa(u) and not u.totp_activo:
        raise HTTPException(403, "Activa el doble factor en la web para usar la aplicación")
    if t.ultimo_uso is None or ahora() - t.ultimo_uso > timedelta(minutes=5):
        t.ultimo_uso = ahora()
        db.commit()
    s = Sesion(usuario=u, tenant=tenant, db=db, ip=ip_de(request))
    s.extra["token_id"] = t.id
    return s


def idempotente(s: Sesion, clave: str | None):
    if not clave:
        return None
    op = s.db.execute(select(OperacionApi).where(OperacionApi.tenant_id == s.tid, OperacionApi.usuario_id == s.uid,
                                                 OperacionApi.clave == clave[:80])).scalar_one_or_none()
    return JSONResponse(op.respuesta) if op is not None else None


def guardar_op(s: Sesion, clave: str | None, respuesta: dict) -> dict:
    if clave:
        s.db.add(OperacionApi(tenant_id=s.tid, usuario_id=s.uid, clave=clave[:80], respuesta=respuesta))
    s.db.commit()
    return respuesta


def _uuid(v) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except ValueError:
        raise HTTPException(404, "No encontrado") from None


def _fecha(v) -> date | None:
    try:
        return date.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


# ---- Vinculación ----------------------------------------------------------------------------------------------------

@router.get("/info")
def info(tenant: Tenant = Depends(tenant_actual)):
    return {"nombre": tenant.nombre, "color": tenant.color, "version": VERSION}


@router.post("/vincular")
@limitador.limit("10/minute")
async def vincular(request: Request, db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)):
    datos = await request.json()
    c = db.execute(select(CodigoVinculacion).where(CodigoVinculacion.tenant_id == tenant.id,
                                                   CodigoVinculacion.hash == huella(str(datos.get("codigo", ""))))).scalar_one_or_none()
    if c is None or c.usado or c.caduca < ahora():
        raise HTTPException(400, "El código QR no es válido o ha caducado. Genera otro en la web.")
    u = db.get(Usuario, c.usuario_id)
    if u is None or not u.activo or u.rol not in ROLES_APP:
        raise HTTPException(400, "Usuario sin acceso")
    c.usado = True
    token = _emitir_token(db, u, str(datos.get("dispositivo", "Móvil")))
    auditar_sin_sesion(db, tenant.id, "movil_vinculado_qr", u, ip_de(request), dispositivo=str(datos.get("dispositivo", ""))[:80])
    db.commit()
    return {"token": token, "usuario": {"nombre": u.nombre, "rol": u.rol}}


@router.post("/sesion")
@limitador.limit("10/minute")
async def iniciar_sesion(request: Request, db: Session = Depends(get_db), tenant: Tenant = Depends(tenant_actual)):
    datos = await request.json()
    email = str(datos.get("email", "")).strip().lower()
    clave = str(datos.get("clave", ""))
    u = db.execute(select(Usuario).where(Usuario.tenant_id == tenant.id, Usuario.email == email)).scalar_one_or_none()
    if u is None or not u.activo or not u.password_hash or u.rol not in ROLES_APP:
        coste_senuelo(clave)
        raise HTTPException(401, "Correo o contraseña incorrectos")
    if u.bloqueado_hasta and u.bloqueado_hasta > ahora():
        raise HTTPException(429, "Demasiados intentos. Espera unos minutos.")
    if not comprobar_contrasena(clave, u.password_hash):
        u.intentos_fallidos += 1
        if u.intentos_fallidos >= 5:
            u.bloqueado_hasta, u.intentos_fallidos = ahora() + timedelta(minutes=15), 0
        db.commit()
        raise HTTPException(401, "Correo o contraseña incorrectos")
    if exige_2fa(u) and not u.totp_activo:
        raise HTTPException(403, "Activa el doble factor en la web antes de usar la aplicación")
    if u.totp_activo:
        if not datos.get("codigo"):
            return JSONResponse({"detail": "Falta el código del doble factor", "necesita_codigo": True}, status_code=401)
        if not comprobar_totp(descifrar(u.totp_secreto, "totp"), str(datos.get("codigo"))):
            u.intentos_fallidos += 1
            db.commit()
            raise HTTPException(401, "Código incorrecto")
    u.intentos_fallidos = 0
    token = _emitir_token(db, u, str(datos.get("dispositivo", "Móvil")))
    auditar_sin_sesion(db, tenant.id, "movil_vinculado_clave", u, ip_de(request))
    db.commit()
    return {"token": token, "usuario": {"nombre": u.nombre, "rol": u.rol}}


@router.delete("/sesion")
def cerrar_sesion(s: Sesion = Depends(sesion_api)):
    s.db.execute(update(TokenDispositivo).where(TokenDispositivo.id == s.extra["token_id"]).values(revocado=True))
    auditar(s, "movil_desvinculado_desde_app", "dispositivo", s.extra["token_id"])
    s.db.commit()
    return {"ok": True}


# ---- Yo, fichaje y avisos -----------------------------------------------------------------------------------------

def _fichaje_json(s: Sesion) -> dict:
    from app.servicios import fichajes
    f = fichajes.estado(s.db, s.tenant, s.usuario)
    if not f.get("aplica"):
        return {"aplica": False}
    return {"aplica": True, "estado": f["estado"], "nombre": f["nombre"], "desde": _iso(f["desde"]), "entrada": _iso(f["entrada"]),
            "trabajado_seg": f["trabajado_seg"], "hoy_min": f["hoy_min"], "fichado_hoy": f["fichado_hoy"],
            "dia": fichajes.date_local(s.tenant).isoformat()}


def _dia_json(x, tmap: dict, festivo: str | None) -> dict:
    if x is None:
        return {"codigo": "", "texto": "Sin publicar", "tipo": "", "color": "", "horas": "", "festivo": festivo}
    if x.tipo == "turno" and x.turno_id in tmap:
        t = tmap[x.turno_id]
        horas = f"{t.inicio}–{t.fin}" + (f" y {t.inicio2}–{t.fin2}" if t.inicio2 else "")
        return {"codigo": t.codigo, "texto": t.nombre, "tipo": "turno", "color": t.color, "horas": horas, "festivo": festivo}
    return {"codigo": CODIGOS_DIA.get(x.tipo, "?"), "texto": TIPOS_DIA.get(x.tipo, x.tipo), "tipo": x.tipo, "color": "", "horas": "", "festivo": festivo}


def _visible_cuadrante(s: Sesion, desde: date, hasta: date) -> tuple[dict, dict, dict]:
    """Mis días publicados (y mis ausencias, aunque no esté publicado) + turnos + festivos."""
    h = csvc.hotel_de(s.db, s.tenant, s.usuario)
    tmap = {t.id: t for t in csvc.turnos_de(s.db, s.tenant, solo_activos=False)}
    celdas = {d: x for (_u, d), x in csvc.dias(s.db, s.tid, [s.uid], desde, hasta).items()}
    fest = csvc.festivos(s.db, s.tid, h.id, desde, hasta) if h else {}
    depto = csvc.departamento_de(s.rol)
    visibles = {}
    for d, x in celdas.items():
        pub = csvc.publicado(s.db, s.tid, h.id, depto, d) if h else None
        if pub is not None or x.tipo in csvc.AUSENCIAS:
            visibles[d] = x
    return visibles, tmap, fest


@router.get("/yo")
def yo(s: Sesion = Depends(sesion_api)):
    hoy = hoy_local(s.tenant)
    servs = s.db.execute(select(Servicio).where(Servicio.tenant_id == s.tid, Servicio.asignado_id == s.uid, Servicio.fecha == hoy)).scalars().all()
    no_leidos = len(s.db.execute(select(Notificacion.id).where(Notificacion.tenant_id == s.tid, Notificacion.usuario_id == s.uid,
                                                               Notificacion.leida.is_(False))).all())
    visibles, tmap, fest = _visible_cuadrante(s, hoy, hoy + timedelta(days=6))
    semana = [{"fecha": d.isoformat(), **_dia_json(visibles.get(d), tmap, fest.get(d))} for d in csvc.rango(hoy, hoy + timedelta(days=6))]
    return {"nombre": s.usuario.nombre, "email": s.usuario.email, "rol": s.rol, "puesto": NOMBRES_ROL.get(s.rol, s.rol),
            "empresa": {"nombre": s.tenant.nombre, "color": s.tenant.color, "tipo": s.tenant.tipo},
            "hace_habitaciones": s.rol in ROLES_REPARTO + ROLES_GOBERNANZA, "gestiona": s.rol in ROLES_GOBERNANZA,
            "atiende": DESTINO_DE_ROL.get(s.rol),
            "hoja": {"total": len(servs), "hechas": sum(1 for x in servs if x.estado in TERMINADOS),
                     "repasar": sum(1 for x in servs if x.estado == "repasar"),
                     "urgentes": sum(1 for x in servs if x.prioridad == 2 and x.estado not in TERMINADOS)},
            "semana": semana, "fichaje": _fichaje_json(s), "avisos_sin_leer": no_leidos}


@router.get("/fichaje")
def fichaje(s: Sesion = Depends(sesion_api)):
    return _fichaje_json(s)


@router.post("/fichaje")
async def fichar(request: Request, idempotency_key: str | None = Header(None), s: Sesion = Depends(sesion_api)):
    """Fichar desde la aplicación. Sin cobertura, la operación se guarda en el móvil y llega después con su hora."""
    from app.servicios import fichajes
    if (r := idempotente(s, idempotency_key)) is not None:
        return r
    datos = await request.json()
    try:
        f = fichajes.registrar(s.db, s.tenant, s.usuario, str(datos.get("accion", "")), origen="app", ip=s.ip,
                               motivo=str(datos.get("motivo", ""))[:300], momento=_momento(datos.get("momento")))
    except fichajes.ErrorFichaje as e:
        s.db.rollback()
        # Repetida desde el móvil (p. ej. ya fichó en la web): se responde con el estado actual, sin error en bucle.
        return guardar_op(s, idempotency_key, {"ok": False, "error": str(e), "fichaje": _fichaje_json(s)})
    s.db.flush()
    return guardar_op(s, idempotency_key, {"ok": True, "momento": _iso(f.momento), "fichaje": _fichaje_json(s)})


@router.get("/avisos")
def avisos(s: Sesion = Depends(sesion_api)):
    lista = s.db.execute(select(Notificacion).where(Notificacion.tenant_id == s.tid, Notificacion.usuario_id == s.uid)
                         .order_by(Notificacion.creado.desc()).limit(60)).scalars().all()
    return {"avisos": [{"id": str(n.id), "titulo": n.titulo, "texto": n.texto, "enlace": n.enlace, "urgente": n.urgente, "leido": n.leida,
                        "fecha": _iso(n.creado), "notificar": True} for n in lista]}


@router.post("/avisos/leidos")
def avisos_leidos(s: Sesion = Depends(sesion_api)):
    s.db.execute(update(Notificacion).where(Notificacion.tenant_id == s.tid, Notificacion.usuario_id == s.uid,
                                            Notificacion.leida.is_(False)).values(leida=True))
    s.db.commit()
    return {"ok": True}


# ---- Mi hoja --------------------------------------------------------------------------------------------------------

def _servicio_json(s: Sesion, x: Servicio, h: Habitacion | None) -> dict:
    espera = x.tipo in psvc.TIPOS_CON_SALIDA and not x.salida_hecha and bool(ajuste(s.tenant, "esperar_salida")) and x.estado not in TERMINADOS
    return {"id": str(x.id), "habitacion": h.numero if h else "?", "habitacion_id": str(x.habitacion_id), "tipo": x.tipo,
            "tipo_texto": TIPOS_SERVICIO.get(x.tipo, x.tipo), "estado": x.estado, "estado_texto": ESTADOS_SERVICIO.get(x.estado, x.estado),
            "prioridad": x.prioridad, "prioridad_texto": PRIORIDADES.get(x.prioridad, ""), "vip": x.vip, "notas": x.notas,
            "hora_llegada": x.hora_llegada, "espera_salida": espera, "terminado": x.estado in TERMINADOS, "es_cliente": x.tipo == "cliente",
            "minutos_extra": x.minutos_extra, "motivo_extra": x.motivo_extra, "observaciones": x.observaciones}


@router.get("/hoja")
def hoja(s: Sesion = Depends(sesion_api)):
    hoy = hoy_local(s.tenant)
    servs = list(s.db.execute(select(Servicio).where(Servicio.tenant_id == s.tid, Servicio.asignado_id == s.uid, Servicio.fecha == hoy)).scalars())
    habs = {h.id: h for h in s.db.execute(select(Habitacion).where(Habitacion.id.in_([x.habitacion_id for x in servs]))).scalars()} if servs else {}
    orden = {"en_curso": 0, "repasar": 1, "pendiente": 2, "no_molestar": 3}
    servs.sort(key=lambda x: (orden.get(x.estado, 9), -x.prioridad, psvc.clave_numero(habs[x.habitacion_id].numero) if x.habitacion_id in habs else ()))
    return {"fecha": hoy.isoformat(), "servicios": [_servicio_json(s, x, habs.get(x.habitacion_id)) for x in servs]}


@router.post("/servicios/{sid}")
async def accion_servicio(sid: str, request: Request, idempotency_key: str | None = Header(None), s: Sesion = Depends(sesion_api)):
    if (r := idempotente(s, idempotency_key)) is not None:
        return r
    x = s.db.execute(select(Servicio).where(Servicio.tenant_id == s.tid, Servicio.id == _uuid(sid))).scalar_one_or_none()
    if x is None or not psvc.puede_trabajar(x, s.usuario):
        raise HTTPException(404, "Esa habitación ya no está en tu lista")
    datos = await request.json()
    accion = str(datos.get("accion", ""))
    try:
        if accion == "empezar":
            psvc.empezar(s.db, s.tenant, x, s.usuario)
        elif accion == "terminar":
            psvc.terminar(s.db, s.tenant, x, s.usuario, str(datos.get("observaciones", ""))[:500])
            if (m := _momento(datos.get("momento"))) is not None:
                x.fin = m  # la hora real si se hizo sin cobertura
        elif accion == "extra":
            psvc.pedir_extra(s.db, s.tenant, x, s.usuario, int(datos.get("minutos") or 0), str(datos.get("motivo", "")))
        elif accion in psvc.CLIENTE_MARCAS:
            psvc.marcar(s.db, s.tenant, x, s.usuario, accion)
        else:
            raise HTTPException(400, "Acción no válida")
    except (psvc.ErrorPisos, ValueError) as e:
        s.db.rollback()
        raise HTTPException(409, str(e)) from None
    auditar(s, "servicio_" + accion, "servicio", x.id, desde="app")
    h = s.db.get(Habitacion, x.habitacion_id)
    return guardar_op(s, idempotency_key, {"ok": True, "servicio": _servicio_json(s, x, h)})


# ---- Incidencias ---------------------------------------------------------------------------------------------------

def _incidencia_json(i: Incidencia, habs: dict, nombres: dict) -> dict:
    return {"id": str(i.id), "numero": i.numero, "habitacion": habs.get(i.habitacion_id), "lugar": i.lugar, "destino": i.destino,
            "destino_texto": DESTINOS.get(i.destino, i.destino), "descripcion": i.descripcion, "urgente": i.urgente, "bloquea": i.bloquea,
            "estado": i.estado, "estado_texto": ESTADOS_INCIDENCIA.get(i.estado, i.estado), "creado": _iso(i.creado),
            "abrio": nombres.get(i.creado_por_id, ""), "con_foto": bool(i.foto_ruta), "nota_resolucion": i.nota_resolucion}


@router.get("/incidencias")
def incidencias(s: Sesion = Depends(sesion_api)):
    hoteles = [h.id for h in s.hoteles()]
    q = select(Incidencia).where(Incidencia.tenant_id == s.tid, Incidencia.hotel_id.in_(hoteles))
    if s.rol not in ROLES_GOBERNANZA:
        destino = DESTINO_DE_ROL.get(s.rol)
        q = q.where((Incidencia.destino == destino) | (Incidencia.creado_por_id == s.uid)) if destino else q.where(Incidencia.creado_por_id == s.uid)
    lista = s.db.execute(q.where((Incidencia.estado != "resuelta") | (Incidencia.creado >= ahora() - timedelta(days=7)))
                         .order_by(Incidencia.urgente.desc(), Incidencia.creado.desc()).limit(100)).scalars().all() if hoteles else []
    habs = dict(s.db.execute(select(Habitacion.id, Habitacion.numero).where(Habitacion.tenant_id == s.tid)).all())
    nombres = dict(s.db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.tenant_id == s.tid)).all())
    destino = DESTINO_DE_ROL.get(s.rol)
    return {"incidencias": [_incidencia_json(i, habs, nombres) | {"puedo_atender": s.rol in ROLES_GOBERNANZA or destino == i.destino} for i in lista],
            "destinos": [{"clave": k, "texto": v} for k, v in DESTINOS.items()], "puedo_bloquear": s.rol in isvc.ROLES_BLOQUEAN}


@router.get("/habitaciones")
def habitaciones(s: Sesion = Depends(sesion_api)):
    """Habitaciones del hotel de la persona (para elegir en una incidencia)."""
    h = s.hotel()
    lista = psvc.plano(s.db, s.tid, h).habitaciones
    return {"hotel": h.nombre, "habitaciones": [{"id": str(x.id), "numero": x.numero} for x in lista]}


@router.post("/incidencias")
async def incidencia_nueva(request: Request, idempotency_key: str | None = Header(None), s: Sesion = Depends(sesion_api)):
    """Multipart (con foto opcional), como el parte de MASupport."""
    if (r := idempotente(s, idempotency_key)) is not None:
        return r
    f = await request.form()
    h = s.hotel()
    hab = None
    if f.get("habitacion"):
        hab = s.db.execute(select(Habitacion).where(Habitacion.tenant_id == s.tid, Habitacion.hotel_id == h.id,
                                                    Habitacion.id == _uuid(f.get("habitacion")))).scalar_one_or_none()
        if hab is None:
            raise HTTPException(404, "Habitación no encontrada")
    archivo = f.get("foto")
    foto = await archivo.read(isvc.FOTO_MAX + 1) if archivo is not None and getattr(archivo, "filename", "") else None
    try:
        i = isvc.crear(s, h, hab, str(f.get("lugar", "")), str(f.get("destino", "")), str(f.get("descripcion", "")),
                       str(f.get("urgente", "")) in ("1", "true"), str(f.get("bloquea", "")) in ("1", "true"), foto)
    except isvc.ErrorIncidencia as e:
        s.db.rollback()
        raise HTTPException(409, str(e)) from None
    return guardar_op(s, idempotency_key, {"ok": True, "numero": i.numero})


@router.post("/incidencias/{iid}/estado")
async def incidencia_estado(iid: str, request: Request, idempotency_key: str | None = Header(None), s: Sesion = Depends(sesion_api)):
    if (r := idempotente(s, idempotency_key)) is not None:
        return r
    i = s.db.execute(select(Incidencia).where(Incidencia.tenant_id == s.tid, Incidencia.id == _uuid(iid))).scalar_one_or_none()
    if i is None or i.hotel_id not in {h.id for h in s.hoteles()} or not (s.rol in ROLES_GOBERNANZA or DESTINO_DE_ROL.get(s.rol) == i.destino):
        raise HTTPException(404, "Incidencia no encontrada")
    datos = await request.json()
    nuevo = str(datos.get("estado", ""))
    if nuevo not in ESTADOS_INCIDENCIA:
        raise HTTPException(400, "Estado no válido")
    i.estado = nuevo
    if nuevo == "en_curso" and i.asignado_id is None:
        i.asignado_id = s.uid
    if nuevo == "resuelta":
        i.resuelta_por_id, i.resuelta_en, i.nota_resolucion = s.uid, ahora(), str(datos.get("nota", "")).strip()[:500]
        if i.creado_por_id and i.creado_por_id != s.uid:
            from app.servicios.comun import notificar
            notificar(s.db, s.tenant, s.db.get(Usuario, i.creado_por_id), f"Incidencia {i.numero} resuelta", i.nota_resolucion, f"/incidencias/{i.id}")
    s.db.flush()
    if i.habitacion_id and i.bloquea:
        psvc.actualizar_bloqueo(s.db, s.tenant, s.db.get(Habitacion, i.habitacion_id))
    auditar(s, "incidencia_" + nuevo, "incidencia", i.id, desde="app")
    return guardar_op(s, idempotency_key, {"ok": True, "estado": nuevo})


# ---- Cuadrante y ausencias ------------------------------------------------------------------------------------------

@router.get("/cuadrante")
def cuadrante(mes: str = "", s: Sesion = Depends(sesion_api)):
    hoy = hoy_local(s.tenant)
    try:
        a, m = (int(x) for x in mes.split("-")[:2])
        desde, hasta = csvc.mes(a, m)
    except ValueError:
        desde, hasta = csvc.mes(hoy.year, hoy.month)
    visibles, tmap, fest = _visible_cuadrante(s, desde, hasta)
    dias = [{"fecha": d.isoformat(), **_dia_json(visibles.get(d), tmap, fest.get(d))} for d in csvc.rango(desde, hasta)]
    trab = [x for x in visibles.values() if x.tipo == "turno" and x.turno_id in tmap]
    sols = s.db.execute(select(SolicitudAusencia).where(SolicitudAusencia.tenant_id == s.tid, SolicitudAusencia.usuario_id == s.uid)
                        .order_by(SolicitudAusencia.creado.desc()).limit(30)).scalars().all()
    return {"mes": desde.strftime("%Y-%m"), "dias": dias,
            "resumen": {"trabajados": len(trab), "horas": round(sum(csvc.minutos(tmap[x.turno_id]) for x in trab) / 60, 1),
                        "libres": sum(1 for x in visibles.values() if x.tipo == "libre")},
            "solicitudes": [{"id": str(x.id), "tipo": x.tipo, "tipo_texto": TIPOS_SOLICITUD[x.tipo], "motivo": x.motivo, "desde": x.desde.isoformat(),
                             "hasta": x.hasta.isoformat(), "estado": x.estado, "estado_texto": ESTADOS_SOLICITUD[x.estado], "respuesta": x.respuesta}
                            for x in sols],
            "tipos": [{"clave": k, "texto": v} for k, v in TIPOS_SOLICITUD.items()], "motivos": ajuste(s.tenant, "motivos_permiso")}


@router.post("/ausencias")
async def ausencia(request: Request, idempotency_key: str | None = Header(None), s: Sesion = Depends(sesion_api)):
    if (r := idempotente(s, idempotency_key)) is not None:
        return r
    datos = await request.json()
    try:
        x = csvc.pedir_ausencia(s.db, s.tenant, s.usuario, str(datos.get("tipo", "")), _fecha(datos.get("desde")), _fecha(datos.get("hasta")),
                                str(datos.get("motivo", "")), str(datos.get("comentario", "")), hoy_local(s.tenant))
    except csvc.ErrorCuadrante as e:
        s.db.rollback()
        raise HTTPException(409, str(e)) from None
    auditar(s, "ausencia_pedida", "solicitud", x.id, tipo=x.tipo, desde="app")
    return guardar_op(s, idempotency_key, {"ok": True, "id": str(x.id)})
