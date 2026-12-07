"""API de la aplicación móvil: vinculación, hoja, acciones idempotentes, incidencias con foto, cuadrante y ausencias."""

import io
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.modelos import CodigoVinculacion, Habitacion, Incidencia, Servicio, SolicitudAusencia, TokenDispositivo
from app.seguridad.claves import huella
from tests.conftest import CLAVE, entrar, enviar, hoy


def _token(web, t, u, host="uno.test", codigo=None):
    from app.bd import nueva_sesion
    codigo = codigo or f"codigo-{u.id}"
    with nueva_sesion(t.id) as db:
        db.add(CodigoVinculacion(tenant_id=t.id, usuario_id=u.id, hash=huella(codigo), caduca=datetime.now(timezone.utc) + timedelta(minutes=5)))
        db.commit()
    r = web(host).post("/api/v1/vincular", json={"codigo": codigo, "dispositivo": "Móvil de prueba"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _cab(token):
    return {"Authorization": f"Bearer {token}"}


def _hoja(fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=3)
    cam = fabrica.usuario(t, "camarera", nombre="Lucía Pérez")
    db = db_de(t)
    for n, tipo in (("101", "salida"), ("102", "cliente")):
        db.add(Servicio(tenant_id=t.id, hotel_id=hid, habitacion_id=habs[n], fecha=hoy(), tipo=tipo, asignado_id=cam.id, minutos=20))
    db.commit()
    return t, hid, habs, cam, db


def test_vincular_qr_un_solo_uso_y_desvincular(web, fabrica):
    t = fabrica.empresa()
    fabrica.hotel(t)
    cam = fabrica.usuario(t, "camarera")
    token = _token(web, t, cam, codigo="codigo-de-prueba")
    c = web()
    assert c.get("/api/v1/yo", headers=_cab(token)).json()["nombre"] == cam.nombre
    # El mismo código ya no vale.
    assert c.post("/api/v1/vincular", json={"codigo": "codigo-de-prueba"}).status_code == 400
    assert c.delete("/api/v1/sesion", headers=_cab(token)).status_code == 200
    assert c.get("/api/v1/yo", headers=_cab(token)).status_code == 401


def test_qr_desde_el_perfil(web, fabrica):
    t = fabrica.empresa()
    fabrica.hotel(t)
    c = web()
    entrar(c, fabrica.usuario(t, "camarera"))
    r = enviar(c, "/perfil/movil/vincular")
    assert r.status_code == 200 and "data:image/svg+xml;base64," in r.text
    assert "Vincular un móvil con QR" in c.get("/perfil").text


def test_iniciar_sesion_y_puestos_sin_app(web, fabrica):
    t = fabrica.empresa()
    fabrica.hotel(t)
    cam = fabrica.usuario(t, "camarera")
    prev = fabrica.usuario(t, "prevencion")
    c = web()
    r = c.post("/api/v1/sesion", json={"email": cam.email, "clave": CLAVE, "dispositivo": "Móvil"})
    assert r.status_code == 200 and r.json()["token"].startswith("mk_")
    assert c.post("/api/v1/sesion", json={"email": cam.email, "clave": "mala"}).status_code == 401
    assert c.post("/api/v1/sesion", json={"email": prev.email, "clave": CLAVE}).status_code == 401


def test_token_de_otra_empresa_no_sirve(web, fabrica):
    a = fabrica.empresa("Hotel A", "a.test")
    b = fabrica.empresa("Hotel B", "b.test")
    fabrica.hotel(a)
    fabrica.hotel(b)
    token = _token(web, a, fabrica.usuario(a, "camarera"), host="a.test")
    assert web("b.test").get("/api/v1/yo", headers=_cab(token)).status_code == 401


def test_hoja_y_acciones_idempotentes(web, fabrica, db_de):
    t, hid, habs, cam, db = _hoja(fabrica, db_de)
    token = _token(web, t, cam)
    c = web()
    hoja = c.get("/api/v1/hoja", headers=_cab(token)).json()["servicios"]
    assert [x["habitacion"] for x in hoja] == ["101", "102"]
    salida = next(x for x in hoja if x["tipo"] == "salida")
    assert salida["espera_salida"] is True
    # La salida no se puede empezar sin confirmar: 409 con el motivo (la APK no reintenta en bucle).
    r = c.post(f"/api/v1/servicios/{salida['id']}", json={"accion": "empezar"}, headers=_cab(token) | {"Idempotency-Key": "k0"})
    assert r.status_code == 409 and "Recepción" in r.json()["detail"]
    cliente = next(x for x in hoja if x["tipo"] == "cliente")
    momento = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
    cab = _cab(token) | {"Idempotency-Key": "k1"}
    r1 = c.post(f"/api/v1/servicios/{cliente['id']}", json={"accion": "terminar", "observaciones": "Todo bien", "momento": momento}, headers=cab)
    assert r1.status_code == 200 and r1.json()["servicio"]["estado"] == "hecha"
    # Reintento con la misma clave (sin cobertura): misma respuesta, nada aplicado dos veces.
    r2 = c.post(f"/api/v1/servicios/{cliente['id']}", json={"accion": "terminar"}, headers=cab)
    assert r2.status_code == 200 and r2.json() == r1.json()
    db.expire_all()
    x = db.get(Servicio, __import__("uuid").UUID(cliente["id"]))
    assert x.estado == "hecha" and abs((x.fin - datetime.fromisoformat(momento)).total_seconds()) < 2
    yo = c.get("/api/v1/yo", headers=_cab(token)).json()
    assert yo["hoja"] == {"total": 2, "hechas": 1, "repasar": 0, "urgentes": 0} and yo["hace_habitaciones"]


def test_otra_camarera_no_toca_mi_hoja(web, fabrica, db_de):
    t, hid, habs, cam, db = _hoja(fabrica, db_de)
    otra = fabrica.usuario(t, "camarera")
    token = _token(web, t, otra)
    sid = db.execute(select(Servicio)).scalars().first().id
    assert web().post(f"/api/v1/servicios/{sid}", json={"accion": "terminar"}, headers=_cab(token)).status_code == 404


def test_incidencia_con_foto_desde_el_movil(web, fabrica, db_de):
    from PIL import Image
    t, hid, habs, cam, db = _hoja(fabrica, db_de)
    man = fabrica.usuario(t, "mantenimiento")
    token = _token(web, t, cam)
    c = web()
    habitaciones = c.get("/api/v1/habitaciones", headers=_cab(token)).json()["habitaciones"]
    assert len(habitaciones) == 3
    buf = io.BytesIO()
    Image.new("RGB", (30, 30), "blue").save(buf, "JPEG")
    datos = {"habitacion": str(habs["101"]), "destino": "mantenimiento", "descripcion": "Gotea el grifo", "urgente": "1", "bloquea": "1"}
    cab = _cab(token) | {"Idempotency-Key": "inc-1"}
    r = c.post("/api/v1/incidencias", data=datos, files={"foto": ("foto.jpg", buf.getvalue(), "image/jpeg")}, headers=cab)
    assert r.status_code == 200 and r.json()["numero"] == 1
    assert c.post("/api/v1/incidencias", data=datos, headers=cab).json()["numero"] == 1  # repetida: no se duplica
    assert len(db.execute(select(Incidencia)).scalars().all()) == 1
    db.expire_all()
    assert db.get(Habitacion, habs["101"]).bloqueo == "fuera_orden"
    # Mantenimiento la ve y la resuelve desde su móvil; la habitación se desbloquea.
    token_m = _token(web, t, man)
    lista = c.get("/api/v1/incidencias", headers=_cab(token_m)).json()["incidencias"]
    assert lista[0]["puedo_atender"] and lista[0]["con_foto"]
    assert c.post(f"/api/v1/incidencias/{lista[0]['id']}/estado", json={"estado": "resuelta", "nota": "Cambiado"}, headers=_cab(token_m)).status_code == 200
    db.expire_all()
    assert db.get(Habitacion, habs["101"]).bloqueo == ""


def test_fichaje_sin_cobertura_con_su_hora(web, fabrica):
    t = fabrica.empresa()
    fabrica.hotel(t)
    cam = fabrica.usuario(t, "camarera")
    token = _token(web, t, cam)
    momento = (datetime.now(timezone.utc) - timedelta(minutes=40)).isoformat()
    r = web().post("/api/v1/fichaje", json={"accion": "entrada", "momento": momento}, headers=_cab(token) | {"Idempotency-Key": "f1"})
    assert r.json()["ok"] and r.json()["fichaje"]["estado"] == "trabajando"
    assert abs((datetime.fromisoformat(r.json()["momento"]) - datetime.fromisoformat(momento)).total_seconds()) < 2


def test_cuadrante_y_ausencias(web, fabrica, db_de):
    from app.modelos import Hotel, Tenant, Usuario
    from app.servicios import cuadrante as csvc
    t = fabrica.empresa()
    hid, _ = fabrica.hotel(t)
    cam = fabrica.usuario(t, "camarera")
    gob = fabrica.usuario(t, "gobernanta")
    db = db_de(t)
    tenant, hotel = db.get(Tenant, t.id), db.get(Hotel, hid)
    m = csvc.turnos_de(db, tenant)[0]
    d = hoy() + timedelta(days=1)
    csvc.poner(db, tenant, hotel, db.get(Usuario, cam.id), d, str(m.id), db.get(Usuario, gob.id), "", hoy())
    csvc.poner(db, tenant, hotel, db.get(Usuario, gob.id), d, "libre", db.get(Usuario, gob.id), "", hoy())
    db.commit()
    token = _token(web, t, cam)
    c = web()
    mes = d.strftime("%Y-%m")
    dia = next(x for x in c.get(f"/api/v1/cuadrante?mes={mes}", headers=_cab(token)).json()["dias"] if x["fecha"] == d.isoformat())
    assert dia["texto"] == "Sin publicar"  # no publicado: no se enseña
    csvc.publicar(db, tenant, hotel, "pisos", d, d, db.get(Usuario, gob.id), hoy())
    db.commit()
    dia = next(x for x in c.get(f"/api/v1/cuadrante?mes={mes}", headers=_cab(token)).json()["dias"] if x["fecha"] == d.isoformat())
    assert dia["codigo"] == "M" and dia["horas"] == "08:00–16:00"
    r = c.post("/api/v1/ausencias", json={"tipo": "permiso", "desde": d.isoformat()}, headers=_cab(token))
    assert r.status_code == 409 and "motivo" in r.json()["detail"]
    r = c.post("/api/v1/ausencias", json={"tipo": "vacaciones", "desde": d.isoformat(), "hasta": (d + timedelta(days=2)).isoformat()},
               headers=_cab(token) | {"Idempotency-Key": "a1"})
    assert r.status_code == 200
    assert db.execute(select(SolicitudAusencia)).scalar_one().tipo == "vacaciones"
    assert db.execute(select(TokenDispositivo)).scalar_one().ultimo_uso is not None
