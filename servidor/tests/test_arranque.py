"""Arranque: la aplicación carga, las migraciones se aplican y el dominio decide la empresa."""


def test_salud(web):
    r = web().get("/salud")
    assert r.status_code == 200 and r.json()["estado"] == "ok"


def test_dominio_desconocido(web):
    assert web("nadie.test").get("/login").status_code == 404


def test_login_y_redireccion_por_puesto(web, fabrica):
    from tests.conftest import entrar
    t = fabrica.empresa()
    fabrica.hotel(t)
    for rol, destino in (("camarera", "/mi-hoja"), ("gobernanta", "/pisos"), ("recepcion", "/recepcion"), ("mantenimiento", "/incidencias")):
        c = web()
        u = fabrica.usuario(t, rol)
        assert entrar(c, u).headers["location"] == "/inicio"
        assert c.get("/inicio").status_code == 200 and c.get(destino).status_code == 200
