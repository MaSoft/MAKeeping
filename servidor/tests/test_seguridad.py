"""Aislamiento entre empresas (RLS), permisos por puesto, acceso y registro de jornada inalterable."""


import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.bd import nueva_sesion
from app.modelos import Fichaje, Habitacion, Servicio
from app.servicios import pisos as psvc
from tests.conftest import entrar, enviar, hoy


def test_rls_una_empresa_no_ve_las_filas_de_otra(fabrica):
    a = fabrica.empresa("Hotel A", "a.test")
    b = fabrica.empresa("Hotel B", "b.test")
    fabrica.hotel(a, plantas=1, por_planta=3)
    fabrica.hotel(b, plantas=1, por_planta=5)
    with nueva_sesion(a.id) as s:
        assert len(s.execute(select(Habitacion)).scalars().all()) == 3
    with nueva_sesion(b.id) as s:
        assert len(s.execute(select(Habitacion)).scalars().all()) == 5
    # Sin empresa fijada no se ve nada (falla cerrado).
    with nueva_sesion() as s:
        assert s.execute(select(Habitacion)).scalars().all() == []


def test_rls_no_deja_escribir_en_otra_empresa(fabrica):
    a = fabrica.empresa("Hotel A", "a.test")
    b = fabrica.empresa("Hotel B", "b.test")
    hid_b, _ = fabrica.hotel(b, plantas=1, por_planta=1)
    with nueva_sesion(a.id) as s:
        s.add(Habitacion(tenant_id=b.id, hotel_id=hid_b, numero="999"))
        with pytest.raises(DBAPIError):
            s.commit()


def test_web_ficha_de_otra_empresa_da_404(web, fabrica):
    a = fabrica.empresa("Hotel A", "a.test")
    b = fabrica.empresa("Hotel B", "b.test")
    _, habs_b = fabrica.hotel(b, plantas=1, por_planta=1)
    c = web("a.test")
    entrar(c, fabrica.usuario(a, "gobernanta"))
    assert c.get(f"/habitaciones/{habs_b['101']}").status_code == 404
    # La cookie de una empresa no sirve en el dominio de otra.
    c2 = web("b.test")
    c2.cookies = c.cookies
    assert c2.get("/pisos").status_code == 303


def test_permisos_por_puesto(web, fabrica):
    t = fabrica.empresa()
    fabrica.hotel(t)
    c = web()
    entrar(c, fabrica.usuario(t, "camarera"))
    for ruta in ("/reparto", "/revision", "/preparar", "/recepcion", "/pisos", "/admin/personal", "/admin/ajustes", "/control-horario/equipo"):
        assert c.get(ruta).status_code == 403, ruta
    c = web()
    entrar(c, fabrica.usuario(t, "recepcion"))
    assert c.get("/revision").status_code == 403 and c.get("/reparto").status_code == 403
    assert c.get("/recepcion").status_code == 200 and c.get("/preparar").status_code == 200
    c = web()
    entrar(c, fabrica.usuario(t, "gobernanta"))
    assert c.get("/admin/ajustes").status_code == 403  # solo dirección
    assert c.get("/admin/personal").status_code == 200


def test_gobernanta_no_puede_dar_puestos_superiores(web, fabrica):
    t = fabrica.empresa()
    c = web()
    entrar(c, fabrica.usuario(t, "gobernanta"))
    r = enviar(c, "/admin/personal", {"nombre": "Otra", "email": "otra@ejemplo.es", "rol": "direccion"})
    assert r.status_code == 403
    d = fabrica.usuario(t, "direccion")
    assert enviar(c, f"/admin/personal/{d.id}", {"nombre": "X", "rol": "camarera", "activo": "1"}).status_code == 403


def test_camarera_no_toca_habitaciones_de_otra(web, fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=1)
    ana = fabrica.usuario(t, "camarera")
    eva = fabrica.usuario(t, "camarera")
    db = db_de(t)
    s = Servicio(tenant_id=t.id, hotel_id=hid, habitacion_id=habs["101"], fecha=hoy(), tipo="cliente", asignado_id=ana.id)
    db.add(s)
    db.commit()
    c = web()
    entrar(c, eva)
    enviar(c, f"/servicios/{s.id}/terminar")
    db.expire_all()
    assert db.get(Servicio, s.id).estado == "pendiente"


def test_bloqueo_por_intentos(web, fabrica):
    t = fabrica.empresa()
    u = fabrica.usuario(t, "gobernanta")
    c = web()
    for _ in range(5):
        assert enviar(c, "/login", {"email": u.email, "clave": "mal"}).status_code == 401
    # Ya bloqueada: ni con la contraseña buena.
    assert enviar(c, "/login", {"email": u.email, "clave": fabrica.clave}).status_code == 429


def test_csrf_obligatorio(web, fabrica):
    t = fabrica.empresa()
    u = fabrica.usuario(t, "gobernanta")
    c = web()
    entrar(c, u)
    assert c.post("/reparto/repartir", data={"hotel": ""}).status_code == 403


def test_enlace_de_invitacion_un_solo_uso(web, fabrica):
    t = fabrica.empresa()
    d = fabrica.usuario(t, "direccion")
    c = web()
    entrar(c, d)
    r = enviar(c, "/admin/personal", {"nombre": "Nueva Camarera", "email": "nueva@ejemplo.es", "rol": "camarera", "registra_jornada": "1"})
    assert r.status_code == 200 and "/acceso/invitacion/" in r.text
    import re
    enlace = re.search(r'value="http://uno\.test(/acceso/invitacion/[^"]+)"', r.text).group(1)
    nuevo = web()
    assert nuevo.get(enlace).status_code == 200
    r = enviar(nuevo, enlace, {"clave": "UnaFraseLarga-2026", "clave2": "UnaFraseLarga-2026", "acepto": "1"})
    assert r.status_code == 303 and r.headers["location"] == "/inicio"
    assert web().get(enlace).status_code == 410


def test_fichajes_inalterables_en_la_base_de_datos(web, fabrica):
    t = fabrica.empresa()
    u = fabrica.usuario(t, "camarera")
    c = web()
    entrar(c, u)
    assert enviar(c, "/fichaje/entrada").status_code == 303
    with nueva_sesion(t.id) as s:
        f = s.execute(select(Fichaje)).scalar_one()
        assert f.tipo == "entrada" and f.huella
        with pytest.raises(DBAPIError):
            s.execute(text("update fichajes set momento = momento - interval '1 hour'"))
            s.commit()
        s.rollback()
        with pytest.raises(DBAPIError):
            s.execute(text("delete from fichajes"))
            s.commit()


def test_incidencia_que_bloquea_y_desbloquea(web, fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=1)
    cam = fabrica.usuario(t, "camarera")
    man = fabrica.usuario(t, "mantenimiento")
    gob = fabrica.usuario(t, "gobernanta")
    c_cam, c_man = web(), web()
    entrar(c_cam, cam), entrar(c_man, man)
    r = enviar(c_cam, "/incidencias/nueva", {"hotel": str(hid), "habitacion": str(habs["101"]), "destino": "mantenimiento",
                                             "descripcion": "El aire acondicionado no enfría", "bloquea": "1"})
    assert r.status_code == 303
    db = db_de(t)
    h = db.get(Habitacion, habs["101"])
    assert h.bloqueo == "fuera_orden"
    from app.modelos import Incidencia, Notificacion
    i = db.execute(select(Incidencia)).scalar_one()
    assert i.numero == 1
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == man.id)).first()
    # La camarera no puede resolverla; mantenimiento sí.
    assert enviar(c_cam, f"/incidencias/{i.id}/estado", {"estado": "resuelta"}).status_code == 403
    assert enviar(c_man, f"/incidencias/{i.id}/estado", {"estado": "resuelta", "nota": "Recargado el gas"}).status_code == 303
    db.expire_all()
    h = db.get(Habitacion, habs["101"])
    assert h.bloqueo == "" and h.limpieza == "sucia"
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == gob.id, Notificacion.titulo.like("%desbloqueada%"))).first()
    # Una vez fuera de orden, no se puede dar entrada a un cliente.
    h.bloqueo = "fuera_orden"
    db.commit()
    from app.modelos import Usuario
    rec = db.get(Usuario, fabrica.usuario(t, "recepcion").id)
    with pytest.raises(psvc.ErrorPisos):
        psvc.entrada_cliente(db, h, rec)


def test_foto_de_incidencia_sin_ubicacion(web, fabrica, db_de):
    import io

    from PIL import Image
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=1)
    c = web()
    entrar(c, fabrica.usuario(t, "camarera"))
    img = Image.new("RGB", (40, 30), "red")
    exif = Image.Exif()
    exif[0x8825] = {2: (28.0, 3.0, 0.0)}  # GPSInfo con latitud
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    r = enviar(c, "/incidencias/nueva", {"hotel": str(hid), "habitacion": str(habs["101"]), "destino": "mantenimiento",
                                         "descripcion": "Grifo roto"}, files={"foto": ("f.jpg", buf.getvalue(), "image/jpeg")})
    assert r.status_code == 303
    from app.modelos import Incidencia
    i = db_de(t).execute(select(Incidencia)).scalar_one()
    foto = c.get(f"/incidencias/{i.id}/foto")
    assert foto.status_code == 200
    assert not Image.open(io.BytesIO(foto.content)).getexif()
    # Un archivo que no es imagen se rechaza.
    r = enviar(c, "/incidencias/nueva", {"hotel": str(hid), "destino": "mantenimiento", "lugar": "Pasillo", "descripcion": "Otra"},
               files={"foto": ("f.jpg", b"no soy una imagen", "image/jpeg")})
    assert "no es una imagen" in c.get(r.headers["location"]).text
