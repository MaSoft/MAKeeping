"""Preparar el día, reparto y flujo de una habitación (camarera, recepción y gobernanta)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.modelos import Habitacion, Hotel, Notificacion, Servicio, Tenant, Usuario
from app.servicios import pisos as psvc
from tests.conftest import entrar, enviar, hoy


def _cargar(db, tenant, hid):
    return db.get(Tenant, tenant.id), db.get(Hotel, hid)


def _servs(db, hid, fecha=None):
    fecha = fecha or hoy()
    return {db.get(Habitacion, x.habitacion_id).numero: x for x in db.execute(
        select(Servicio).where(Servicio.hotel_id == hid, Servicio.fecha == fecha)).scalars()}


def test_preparar_dia_tipos(fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=8)
    db = db_de(t)
    tenant, hotel = _cargar(db, t, hid)
    dia = hoy()
    # 101-103 ocupadas; 104 vacía hace 4 días; 105 vacía hace 6 días; 106 fuera de orden; 107 vacía dia; 108 vacía sucia.
    for n in ("101", "102", "103"):
        db.get(Habitacion, habs[n]).ocupacion = "ocupada"
    db.get(Habitacion, habs["104"]).ultima_limpieza = dia - timedelta(days=4)
    db.get(Habitacion, habs["105"]).ultima_limpieza = dia - timedelta(days=6)
    db.get(Habitacion, habs["106"]).bloqueo = "fuera_orden"
    db.get(Habitacion, habs["108"]).limpieza = "sucia"
    db.commit()
    prev = psvc.Previsto.de_textos(salidas="101, 102", llegadas="102 12:00, 107 15:30", vip="103")
    r = psvc.preparar_dia(db, tenant, hotel, dia, prev)
    db.commit()
    s = _servs(db, hid)
    assert s["101"].tipo == "salida" and s["101"].revisar
    assert s["102"].tipo == "salida_entrada" and s["102"].prioridad == 2 and s["102"].hora_llegada == "12:00"
    assert s["103"].tipo == "cliente" and s["103"].vip and s["103"].revisar
    assert s["104"].tipo == "vacia" and "agua" not in s["104"].notas
    assert s["105"].tipo == "vacia" and "agua" in s["105"].notas
    assert "106" not in s
    assert s["107"].tipo == "llegada" and s["107"].hora_llegada == "15:30"
    assert s["108"].tipo == "salida"
    assert r["creados"] == 7 and r["desconocidos"] == []
    # Lo empezado no se toca al volver a preparar.
    s["101"].estado = "en_curso"
    db.commit()
    psvc.preparar_dia(db, tenant, hotel, dia, psvc.Previsto.de_textos(salidas="102", llegadas="999"))
    db.commit()
    s = _servs(db, hid)
    assert s["101"].tipo == "salida" and s["101"].estado == "en_curso"


def test_numeros_desconocidos_y_rangos():
    p = psvc.Previsto.de_textos(salidas="101-103; 110b", llegadas="201 9:05, 202")
    assert p.salidas == {"101", "102", "103", "110B"}
    assert p.llegadas == {"201": "09:05", "202": ""}


def test_orden_natural_sin_regex_por_comparacion():
    nums = ["10", "2", "101B", "101", "1"]
    assert sorted(nums, key=psvc.clave_numero) == ["1", "2", "10", "101", "101B"]


def _dia_con_personal(fabrica, db_de, personas=3, por_planta=10, plantas=3, **ajustes):
    t = fabrica.empresa(**ajustes)
    hid, habs = fabrica.hotel(t, plantas=plantas, por_planta=por_planta)
    db = db_de(t)
    tenant, hotel = _cargar(db, t, hid)
    for x in db.execute(select(Habitacion).where(Habitacion.hotel_id == hid)).scalars():
        x.ocupacion = "ocupada"
    db.commit()
    gente = [fabrica.usuario(t, "camarera", nombre=f"Camarera {i}") for i in range(personas)]
    psvc.preparar_dia(db, tenant, hotel, hoy(), psvc.Previsto())
    psvc.fijar_personal(db, tenant, hotel, hoy(), {u.id: None for u in gente})
    db.commit()
    return t, db, tenant, hotel, gente, habs


def test_reparto_equilibrado_y_por_bloques(fabrica, db_de):
    t, db, tenant, hotel, gente, _ = _dia_con_personal(fabrica, db_de, revision_azar=0)
    r = psvc.repartir(db, tenant, hotel, hoy())
    db.commit()
    assert r == {"asignados": 30, "sin_sitio": 0, "minutos_sin_sitio": 0}
    servs = _servs(db, hotel.id)
    por_persona = {}
    for num, x in servs.items():
        por_persona.setdefault(x.asignado_id, []).append(num)
    assert sorted(len(v) for v in por_persona.values()) == [10, 10, 10]
    # Bloques seguidos: cada persona recibe habitaciones contiguas en el recorrido (aquí, una planta entera).
    for nums in por_persona.values():
        assert len({n[0] for n in nums}) == 1


def test_reparto_respeta_tope_y_deja_sin_asignar(fabrica, db_de):
    t, db, tenant, hotel, gente, _ = _dia_con_personal(fabrica, db_de, personas=2, max_habitaciones=12, revision_azar=0)
    r = psvc.repartir(db, tenant, hotel, hoy())
    db.commit()
    assert r["asignados"] == 24 and r["sin_sitio"] == 6
    cargas = psvc.cargas(db, tenant, hotel, hoy())
    assert all(c["habitaciones"] <= 12 for c in cargas)


def test_reparto_respeta_minutos_disponibles(fabrica, db_de):
    # 30 clientes × 15 min = 450 min; dos personas con 120 min: caben 16 y quedan 14 sin asignar.
    t, db, tenant, hotel, gente, _ = _dia_con_personal(fabrica, db_de, personas=2, revision_azar=0)
    psvc.fijar_personal(db, tenant, hotel, hoy(), {u.id: 120 for u in gente})
    r = psvc.repartir(db, tenant, hotel, hoy())
    db.commit()
    assert r["asignados"] == 16 and r["sin_sitio"] == 14 and r["minutos_sin_sitio"] == 210
    assert all(c["minutos"] <= 120 for c in psvc.cargas(db, tenant, hotel, hoy()))


def test_reparto_seccion_habitual_y_rehacer(fabrica, db_de):
    t = fabrica.empresa(revision_azar=0)
    hid, habs = fabrica.hotel(t, plantas=2, por_planta=6, secciones=True)
    db = db_de(t)
    tenant, hotel = _cargar(db, t, hid)
    from app.modelos import Seccion
    secs = {x.nombre: x.id for x in db.execute(select(Seccion).where(Seccion.hotel_id == hid)).scalars()}
    # «Zoe» (alfabéticamente la última) tiene la sección 1: debe recibir la planta 1.
    ana = fabrica.usuario(t, "camarera", nombre="Ana", seccion_id=secs["Sección 2"])
    zoe = fabrica.usuario(t, "camarera", nombre="Zoe", seccion_id=secs["Sección 1"])
    for x in db.execute(select(Habitacion).where(Habitacion.hotel_id == hid)).scalars():
        x.ocupacion = "ocupada"
    db.commit()
    psvc.preparar_dia(db, tenant, hotel, hoy(), psvc.Previsto())
    psvc.fijar_personal(db, tenant, hotel, hoy(), {ana.id: None, zoe.id: None})
    psvc.repartir(db, tenant, hotel, hoy())
    db.commit()
    s = _servs(db, hid)
    assert all(s[f"1{n:02d}"].asignado_id == zoe.id for n in range(1, 7))
    assert all(s[f"2{n:02d}"].asignado_id == ana.id for n in range(1, 7))
    # Lo empezado no se mueve al rehacer.
    s["101"].estado = "en_curso"
    db.commit()
    psvc.fijar_personal(db, tenant, hotel, hoy(), {ana.id: None})
    psvc.repartir(db, tenant, hotel, hoy(), rehacer=True)
    db.commit()
    s = _servs(db, hid)
    assert s["101"].asignado_id == zoe.id
    assert all(s[f"1{n:02d}"].asignado_id == ana.id for n in range(2, 7))


def test_sin_personal_no_reparte(fabrica, db_de):
    t = fabrica.empresa()
    hid, _ = fabrica.hotel(t)
    db = db_de(t)
    tenant, hotel = _cargar(db, t, hid)
    with pytest.raises(psvc.ErrorPisos):
        psvc.repartir(db, tenant, hotel, hoy())


def test_flujo_salida_completo_por_web(web, fabrica, db_de):
    t = fabrica.empresa(revision_azar=0)
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=3)
    gob = fabrica.usuario(t, "gobernanta")
    rec = fabrica.usuario(t, "recepcion")
    cam = fabrica.usuario(t, "camarera", nombre="Lucía Pérez")
    db = db_de(t)
    db.get(Habitacion, habs["101"]).ocupacion = "ocupada"
    db.commit()
    c_rec, c_gob, c_cam = web(), web(), web()
    entrar(c_rec, rec), entrar(c_gob, gob), entrar(c_cam, cam)
    assert enviar(c_rec, "/preparar", {"hotel": str(hid), "salidas": "101", "llegadas": "101 18:00"}).status_code == 303
    assert enviar(c_gob, "/reparto/personal", {"hotel": str(hid), "persona": str(cam.id)}).status_code == 303
    assert enviar(c_gob, "/reparto/repartir", {"hotel": str(hid)}).status_code == 303
    db.expire_all()
    s = _servs(db, hid)["101"]
    assert s.tipo == "salida_entrada" and s.asignado_id == cam.id
    hoja = c_cam.get("/mi-hoja").text
    assert "101" in hoja and "aún no ha salido" in hoja
    # No puede empezar hasta que recepción confirme la salida.
    r = enviar(c_cam, f"/servicios/{s.id}/empezar")
    assert "Recepción aún no ha confirmado" in c_cam.get(r.headers["location"]).text
    db.expire_all()
    assert db.get(Servicio, s.id).estado == "pendiente"
    assert enviar(c_rec, "/recepcion/salida", {"habitacion": str(habs["101"])}).status_code == 303
    db.expire_all()
    assert db.get(Habitacion, habs["101"]).ocupacion == "vacia"
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == cam.id, Notificacion.titulo.like("%101%"))).first()
    enviar(c_cam, f"/servicios/{s.id}/empezar")
    enviar(c_cam, f"/servicios/{s.id}/terminar", {"observaciones": "Falta una bombilla"})
    db.expire_all()
    x = db.get(Servicio, s.id)
    assert x.estado == "hecha" and db.get(Habitacion, habs["101"]).limpieza == "limpia"
    assert "101" in c_gob.get(f"/revision?hotel={hid}").text
    # Devolver para repasar: la camarera recibe un aviso urgente con lo que falla.
    assert enviar(c_gob, f"/revision/{s.id}", {"resultado": "repasar", "ok": ["0", "1", "2"]}).status_code == 303
    db.expire_all()
    assert db.get(Servicio, s.id).estado == "repasar"
    aviso = db.execute(select(Notificacion).where(Notificacion.usuario_id == cam.id, Notificacion.urgente.is_(True))).scalars().first()
    assert aviso and "Cama bien hecha" in aviso.texto
    enviar(c_cam, f"/servicios/{s.id}/terminar")
    lista = ["0", "1", "2", "3", "4", "5", "6", "7"]
    enviar(c_gob, f"/revision/{s.id}", {"resultado": "correcta", "ok": lista})
    db.expire_all()
    assert db.get(Servicio, s.id).estado == "revisada"
    h = db.get(Habitacion, habs["101"])
    assert h.limpieza == "revisada" and h.ultima_limpieza == hoy()
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == rec.id, Notificacion.titulo.like("%101 lista%"))).first()
    # Recepción da entrada al nuevo cliente.
    enviar(c_rec, "/recepcion/entrada", {"habitacion": str(habs["101"])})
    db.expire_all()
    assert db.get(Habitacion, habs["101"]).ocupacion == "ocupada"


def test_cliente_marcas_y_tiempo_extra(fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=3)
    db = db_de(t)
    tenant, hotel = _cargar(db, t, hid)
    rec = fabrica.usuario(t, "recepcion")
    gob = fabrica.usuario(t, "gobernanta")
    cam = db.get(Usuario, fabrica.usuario(t, "camarera").id)
    for n in habs:
        db.get(Habitacion, habs[n]).ocupacion = "ocupada"
    db.commit()
    psvc.preparar_dia(db, tenant, hotel, hoy(), psvc.Previsto())
    for x in _servs(db, hid).values():
        x.asignado_id = cam.id
    db.commit()
    s = _servs(db, hid)
    psvc.marcar(db, tenant, s["101"], cam, "no_molestar")
    assert s["101"].estado == "no_molestar"
    psvc.empezar(db, tenant, s["101"], cam)  # más tarde ya se puede entrar
    psvc.marcar(db, tenant, s["102"], cam, "durmio_fuera")
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == rec.id)).first()
    psvc.pedir_extra(db, tenant, s["103"], cam, 500, "Restos de fiesta")
    assert s["103"].minutos_extra == psvc.MAX_EXTRA
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == gob.id, Notificacion.titulo.like("%103%"))).first()
    with pytest.raises(psvc.ErrorPisos):
        psvc.pedir_extra(db, tenant, s["103"], cam, 10, "  ")
    otra = db.get(Usuario, fabrica.usuario(t, "camarera").id)
    with pytest.raises(psvc.ErrorPisos):
        psvc.terminar(db, tenant, s["103"], otra)


def test_salida_no_prevista_crea_servicio_y_avisa(fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=2)
    db = db_de(t)
    tenant, _ = _cargar(db, t, hid)
    gob = fabrica.usuario(t, "gobernanta")
    rec = db.get(Usuario, fabrica.usuario(t, "recepcion").id)
    h = db.get(Habitacion, habs["102"])
    h.ocupacion = "ocupada"
    db.commit()
    s = psvc.confirmar_salida(db, tenant, h, hoy(), rec)
    db.commit()
    assert s.tipo == "salida" and s.salida_hecha and s.asignado_id is None
    assert h.ocupacion == "vacia" and h.limpieza == "sucia"
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == gob.id, Notificacion.titulo.like("%no prevista%"))).first()


def test_revision_al_azar_una_por_camarera(fabrica, db_de):
    t, db, tenant, hotel, gente, _ = _dia_con_personal(fabrica, db_de, personas=3, revision_azar=1)
    psvc.repartir(db, tenant, hotel, hoy())
    db.commit()
    servs = list(_servs(db, hotel.id).values())
    for u in gente:
        assert sum(1 for x in servs if x.asignado_id == u.id and x.revisar) == 1
