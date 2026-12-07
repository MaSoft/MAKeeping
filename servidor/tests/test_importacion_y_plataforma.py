"""Importación del listado de recepción, plataforma (alta de empresa) y ajustes."""

import io
import re
from unittest import mock

import pytest
from sqlalchemy import select

from app.modelos import Dominio, Habitacion, Servicio, Tenant
from app.servicios import importacion
from tests.conftest import entrar, enviar, hoy


def test_csv_con_punto_y_coma_y_tipos_variados():
    datos = ("Habitación;Tipo;Hora;VIP;Notas\n101;Salida;;;\n102;Salida y llegada;13:30;sí;Cuna\n103;Llegada;9:15;no;\n"
             "104;Cliente;;;\n105;cosa rara;;;\n").encode("cp1252")
    prev, errores, filas = importacion.leer("listado.csv", datos)
    assert filas == 5
    assert prev.salidas == {"101", "102"} and prev.llegadas == {"102": "13:30", "103": "09:15"}
    assert prev.vip == {"102"} and prev.ocupadas == {"104"} and prev.notas["102"] == "Cuna"
    assert len(errores) == 1 and "105" in errores[0]


def test_excel_numeros_como_decimales():
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["Room", "Status", "ETA"])
    ws.append([201, "Due Out", None])
    ws.append([202.0, "Arrival", "14:00"])
    buf = io.BytesIO()
    wb.save(buf)
    prev, errores, _ = importacion.leer("x.xlsx", buf.getvalue())
    assert prev.salidas == {"201"} and prev.llegadas == {"202": "14:00"} and not errores


def test_importacion_rechaza_lo_que_no_entiende():
    with pytest.raises(ValueError, match="Formato"):
        importacion.leer("x.pdf", b"%PDF")
    with pytest.raises(ValueError, match="columnas"):
        importacion.leer("x.csv", b"a;b\n1;2\n")
    with pytest.raises(ValueError, match="Excel"):
        importacion.leer("x.xlsx", b"no es un excel")


def test_importar_por_web_avisa_de_habitaciones_que_no_existen(web, fabrica, db_de):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=3)
    c = web()
    entrar(c, fabrica.usuario(t, "recepcion"))
    csv = "habitacion,tipo\n101,salida\n999,llegada\n".encode()
    r = enviar(c, "/preparar/importar", {"hotel": str(hid)}, files={"archivo": ("l.csv", csv, "text/csv")})
    assert r.status_code == 200 and "999" in r.text
    db = db_de(t)
    s = db.execute(select(Servicio).where(Servicio.habitacion_id == habs["101"], Servicio.fecha == hoy())).scalar_one()
    assert s.tipo == "salida"
    assert db.get(Habitacion, habs["101"]).ocupacion == "ocupada"


def _superadmin(clave):
    from app.bd import nueva_sesion
    from app.modelos import SuperAdmin
    from app.seguridad.cifrado import cifrar
    from app.seguridad.claves import hash_contrasena, nueva_semilla_totp
    semilla = nueva_semilla_totp()
    with nueva_sesion() as db:
        db.add(SuperAdmin(email="sa@masoft.es", nombre="Masoft", password_hash=hash_contrasena(clave), totp_secreto=cifrar(semilla, "totp"), totp_activo=True))
        db.commit()
    return semilla


def test_plataforma_alta_de_empresa_con_doble_factor(web):
    import pyotp
    clave = "ClaveSuperAdmin-2026!"
    semilla = _superadmin(clave)
    c = web("plataforma.test")
    assert c.get("/plataforma").status_code == 303
    assert enviar(c, "/plataforma/login", {"email": "sa@masoft.es", "clave": clave, "codigo": "000000"}).status_code == 401
    r = enviar(c, "/plataforma/login", {"email": "sa@masoft.es", "clave": clave, "codigo": pyotp.TOTP(semilla).now()})
    assert r.status_code == 303
    r = enviar(c, "/plataforma/empresas", {"nombre": "Hotel Mar Azul", "slug": "mar-azul", "tipo": "hotel", "dominio": "pisos.marazul.test",
                                           "admin_nombre": "Directora", "admin_email": "direccion@marazul.test"})
    assert r.status_code == 200
    enlace = re.search(r'value="http://pisos\.marazul\.test(/acceso/invitacion/[^"]+)"', r.text).group(1)
    # En desarrollo el dominio sin verificar funciona: la persona de dirección activa su acceso.
    d = web("pisos.marazul.test")
    r = enviar(d, enlace, {"clave": "OtraFraseLarga-2026", "clave2": "OtraFraseLarga-2026", "acepto": "1"})
    assert r.status_code == 303
    assert d.get("/admin/hoteles").status_code == 200
    # La plataforma no responde en el dominio de una empresa.
    assert d.get("/plataforma/login").status_code == 404


def test_subdominio_de_la_plataforma_queda_verificado_sin_dns(web):
    """Instalación en la red local: hotel.<plataforma> no necesita TXT (el DNS es de quien instaló)."""
    import pyotp
    clave = "ClaveSuperAdmin-2026!"
    semilla = _superadmin(clave)
    c = web("plataforma.test")
    enviar(c, "/plataforma/login", {"email": "sa@masoft.es", "clave": clave, "codigo": pyotp.TOTP(semilla).now()})
    enviar(c, "/plataforma/empresas", {"nombre": "Hotel Sol", "slug": "hotel-sol", "tipo": "hotel", "dominio": "sol.plataforma.test",
                                       "admin_nombre": "Directora", "admin_email": "direccion@sol.test"})
    from app.bd import nueva_sesion
    with nueva_sesion() as db:
        t = db.execute(select(Tenant).where(Tenant.slug == "hotel-sol")).scalar_one()
        assert db.execute(select(Dominio).where(Dominio.host == "sol.plataforma.test")).scalar_one().verificado is True
    # Uno ajeno sigue necesitando el TXT; y nadie se queda con un dominio ya verificado de otra empresa.
    enviar(c, f"/plataforma/empresas/{t.id}/dominios", {"dominio": "pisos.hotelsol.test"})
    enviar(c, "/plataforma/empresas", {"nombre": "Otra", "slug": "otra-x", "tipo": "externa", "dominio": "sol.plataforma.test",
                                       "admin_nombre": "Jefa", "admin_email": "jefa@otra.test"})
    with nueva_sesion() as db:
        assert db.execute(select(Dominio).where(Dominio.host == "pisos.hotelsol.test")).scalar_one().verificado is False
        assert db.execute(select(Tenant).where(Tenant.slug == "otra-x")).scalar_one_or_none() is None


def test_verificar_dominio_consulta_el_dns(web):
    import pyotp
    clave = "ClaveSuperAdmin-2026!"
    semilla = _superadmin(clave)
    c = web("plataforma.test")
    enviar(c, "/plataforma/login", {"email": "sa@masoft.es", "clave": clave, "codigo": pyotp.TOTP(semilla).now()})
    enviar(c, "/plataforma/empresas", {"nombre": "Externa", "slug": "externa-x", "tipo": "externa", "dominio": "pisos.externa.test",
                                       "admin_nombre": "Jefa", "admin_email": "jefa@externa.test"})
    from app.bd import nueva_sesion
    with nueva_sesion() as db:
        d = db.execute(select(Dominio).where(Dominio.host == "pisos.externa.test")).scalar_one()
    with mock.patch("app.servicios.dominios.comprobar_dns", return_value=(False, "No existe el registro")):
        enviar(c, f"/plataforma/dominios/{d.id}/verificar")
    with nueva_sesion() as db:
        assert db.get(Dominio, d.id).verificado is False
    with mock.patch("app.servicios.dominios.comprobar_dns", return_value=(True, "Verificado")):
        enviar(c, f"/plataforma/dominios/{d.id}/verificar")
    with nueva_sesion() as db:
        assert db.get(Dominio, d.id).verificado is True
        assert db.execute(select(Tenant).where(Tenant.slug == "externa-x")).scalar_one().tipo == "externa"


def test_ajustes_se_guardan_y_se_validan(web, fabrica):
    t = fabrica.empresa()
    c = web()
    entrar(c, fabrica.usuario(t, "direccion"))
    assert c.get("/admin/ajustes").status_code == 200
    datos = {"jornada_minutos": "300", "max_habitaciones": "18", "dias_repaso_vacia": "2", "dias_agua_vacia": "7", "revision_azar": "2",
             "dias_objetos": "60", "fichaje_aviso_horas": "9", "inactividad_minutos": "0", "esperar_salida": "1",
             "lista_salida": "Uno\nDos", "lista_cliente": "", "legal_razon_social": "Hotel Uno S.L.", "legal_nif": "B00000000"}
    for tipo, n in (("salida", 40), ("salida_entrada", 40), ("cliente", 12), ("llegada", 8), ("vacia", 4), ("fondo", 90)):
        datos[f"min_{tipo}"] = str(n)
    assert enviar(c, "/admin/ajustes", datos).status_code == 303
    from app.bd import nueva_sesion
    with nueva_sesion() as db:
        x = db.get(Tenant, t.id)
        assert x.ajustes["max_habitaciones"] == 18 and x.ajustes["minutos"]["cliente"] == 12
        assert x.ajustes["lista_salida"] == ["Uno", "Dos"] and len(x.ajustes["lista_cliente"]) > 2
        assert x.ajustes["control_horario"] is False and x.datos_legales["nif"] == "B00000000"
    assert "Hotel Uno S.L." in web().get("/legal/aviso").text
    datos["jornada_minutos"] = "mucho"
    r = enviar(c, "/admin/ajustes", datos)
    assert "no es válido" in c.get(r.headers["location"]).text
