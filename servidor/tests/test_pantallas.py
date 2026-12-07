"""Barrido de pantallas: con datos de un día real, cada puesto abre todas sus pantallas sin errores y las que no son
suyas le dan 403. También las fichas y formularios que se abren desde ellas."""


from sqlalchemy import select

from app.modelos import Habitacion, Hotel, Incidencia, ObjetoOlvidado, Servicio, Tenant
from app.servicios import pisos as psvc
from tests.conftest import entrar, enviar, hoy

PANTALLAS = {
    "direccion": ["/inicio", "/cuadrante/mio", "/ausencias", "/vacaciones", "/informes/carga", "/cuadrante", "/cuadrante?depto=recepcion", "/cuadrante/configuracion", "/pisos", "/preparar", "/recepcion", "/reparto", "/revision", "/revision?todas=1", "/mi-hoja", "/incidencias",
                  "/incidencias?estado=resueltas", "/incidencias/nueva", "/objetos", "/objetos?estado=cerrados", "/control-horario",
                  "/control-horario/equipo", "/admin/personal", "/admin/hoteles", "/admin/ajustes", "/admin/actividad", "/perfil",
                  "/perfil/doble-factor", "/avisos", "/legal/aviso", "/legal/privacidad", "/legal/cookies"],
    "gobernanta": ["/inicio", "/cuadrante/mio", "/ausencias", "/vacaciones", "/informes/carga", "/cuadrante", "/cuadrante/configuracion", "/pisos", "/preparar", "/recepcion", "/reparto", "/revision", "/mi-hoja", "/incidencias", "/objetos",
                   "/control-horario", "/control-horario/equipo", "/admin/personal", "/admin/hoteles", "/perfil", "/avisos"],
    "subgobernanta": ["/inicio", "/cuadrante/mio", "/ausencias", "/pisos", "/reparto", "/revision", "/mi-hoja", "/incidencias", "/objetos", "/control-horario"],
    "recepcion": ["/inicio", "/cuadrante/mio", "/ausencias", "/pisos", "/preparar", "/recepcion", "/incidencias", "/objetos", "/control-horario", "/perfil"],
    "camarera": ["/inicio", "/cuadrante/mio", "/ausencias", "/vacaciones", "/mi-hoja", "/incidencias", "/incidencias/nueva", "/objetos", "/control-horario", "/perfil", "/avisos"],
    "mantenimiento": ["/inicio", "/cuadrante/mio", "/ausencias", "/pisos", "/incidencias", "/objetos", "/control-horario"],
    "valet": ["/inicio", "/cuadrante/mio", "/ausencias", "/incidencias", "/objetos", "/control-horario"],
    "lenceria": ["/inicio", "/cuadrante/mio", "/ausencias", "/incidencias", "/objetos", "/control-horario"],
    "limpieza": ["/inicio", "/cuadrante/mio", "/ausencias", "/incidencias", "/objetos", "/control-horario"],
    "administracion": ["/inicio", "/cuadrante/mio", "/ausencias", "/control-horario", "/control-horario/equipo", "/incidencias", "/objetos"],
}
PROHIBIDAS = {
    "camarera": ["/informes/carga", "/cuadrante", "/cuadrante/configuracion", "/pisos", "/reparto", "/revision", "/preparar", "/recepcion", "/admin/personal", "/admin/hoteles", "/control-horario/equipo"],
    "recepcion": ["/reparto", "/revision", "/admin/personal", "/admin/ajustes"],
    "mantenimiento": ["/reparto", "/preparar", "/mi-hoja", "/admin/hoteles"],
    "administracion": ["/pisos", "/reparto", "/admin/personal"],
    "gobernanta": ["/admin/ajustes", "/admin/actividad"],
}


def _dia_completo(fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=2, por_planta=5, secciones=True)
    db = db_de(t)
    tenant, hotel = db.get(Tenant, t.id), db.get(Hotel, hid)
    gente = {r: fabrica.usuario(t, r, nombre=f"Persona {r}") for r in PANTALLAS}
    cam2 = fabrica.usuario(t, "camarera", nombre="Otra Camarera")
    for n in ("101", "102", "103", "201", "202"):
        db.get(Habitacion, habs[n]).ocupacion = "ocupada"
    db.commit()
    psvc.preparar_dia(db, tenant, hotel, hoy(), psvc.Previsto.de_textos("101, 201", "201 12:00, 104", "102"))
    psvc.fijar_personal(db, tenant, hotel, hoy(), {gente["camarera"].id: None, cam2.id: 120})
    psvc.repartir(db, tenant, hotel, hoy())
    db.commit()
    db.add(Incidencia(tenant_id=t.id, numero=1, hotel_id=hid, habitacion_id=habs["105"], destino="mantenimiento", descripcion="Persiana rota",
                      creado_por_id=gente["camarera"].id))
    db.add(ObjetoOlvidado(tenant_id=t.id, numero=1, hotel_id=hid, habitacion_id=habs["101"], descripcion="Gafas", encontrado_por_id=cam2.id))
    db.commit()
    return t, hid, habs, gente, db


def test_cada_puesto_abre_sus_pantallas(web, fabrica, db_de):
    t, hid, habs, gente, db = _dia_completo(fabrica, db_de)
    for rol, rutas in PANTALLAS.items():
        c = web()
        entrar(c, gente[rol])
        for ruta in rutas:
            r = c.get(ruta)
            assert r.status_code == 200, f"{rol} {ruta}: {r.status_code} {r.text[:300]}"
            assert "Traceback" not in r.text
        for ruta in PROHIBIDAS.get(rol, []):
            assert c.get(ruta).status_code == 403, f"{rol} debería tener prohibido {ruta}"


def test_fichas_y_formularios(web, fabrica, db_de):
    t, hid, habs, gente, db = _dia_completo(fabrica, db_de)
    c = web()
    entrar(c, gente["direccion"])
    i = db.execute(select(Incidencia)).scalar_one()
    rutas = [f"/habitaciones/{habs['101']}", f"/habitaciones/{habs['102']}", f"/incidencias/{i.id}", f"/admin/hoteles/{hid}",
             f"/pisos?hotel={hid}&fecha={hoy().isoformat()}", f"/incidencias/nueva?habitacion={habs['103']}"]
    s = db.execute(select(Servicio).where(Servicio.habitacion_id == habs["102"])).scalar_one()
    s.estado = "hecha"
    db.commit()
    rutas.append(f"/revision/{s.id}")
    for ruta in rutas:
        r = c.get(ruta)
        assert r.status_code == 200, f"{ruta}: {r.status_code} {r.text[:300]}"
    # La hoja de la camarera muestra sus habitaciones con los botones de trabajo.
    cam = web()
    entrar(cam, gente["camarera"])
    hoja = cam.get("/mi-hoja").text
    assert "Empezar" in hoja and "Hecha" in hoja and "Necesita más tiempo" in hoja


def test_alta_de_hotel_y_habitaciones_por_web(web, fabrica, db_de):
    t = fabrica.empresa()
    c = web()
    entrar(c, fabrica.usuario(t, "direccion"))
    r = enviar(c, "/admin/hoteles", {"nombre": "Hotel Nuevo", "direccion": "Calle Mayor 1"})
    assert r.status_code == 303
    hid = r.headers["location"].rsplit("/", 1)[1]
    assert enviar(c, f"/admin/hoteles/{hid}/plantas", {"nombre": "Planta 1", "orden": "1"}).status_code == 303
    assert enviar(c, "/admin/tipos", {"nombre": "Suite", "factor": "150", "camas": "2"}).status_code == 303
    db = db_de(t)
    from app.modelos import Planta, TipoHabitacion
    planta = db.execute(select(Planta)).scalar_one()
    tipo = db.execute(select(TipoHabitacion)).scalar_one()
    r = enviar(c, f"/admin/hoteles/{hid}/habitaciones/alta", {"numeros": "101-105, 101", "planta": str(planta.id), "tipo": str(tipo.id)})
    assert "5 habitaciones añadidas" in c.get(r.headers["location"]).text
    habs = db.execute(select(Habitacion)).scalars().all()
    assert len(habs) == 5 and all(h.tipo_id == tipo.id for h in habs)
    # La carga de referencia usa el factor del tipo (suite al 150 %).
    tenant = db.get(Tenant, t.id)
    assert psvc.carga(tenant, "salida", 150) == 45
