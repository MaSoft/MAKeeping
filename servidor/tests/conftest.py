"""Pruebas contra PostgreSQL REAL (contenedor makeeping-pg-test, puerto 55434): la seguridad por filas no existe en
SQLite. La aplicación se conecta con el rol sin privilegios (makeeping_app), igual que en producción.

Nunca dos ejecuciones de pytest a la vez: comparten la base de datos y se pisan.
"""

import os
import tempfile

os.environ.update({
    "APP_ENV": "development",
    "APP_SECRET_KEY": "clave-de-pruebas-no-usar-en-produccion-aaaaaaaa",
    "JWT_SECRET_KEY": "clave-jwt-de-pruebas-no-usar-en-produccion-bbbb",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://makeeping_app:app_dev@127.0.0.1:55434/makeeping_test"),
    "DATABASE_URL_MIGRACIONES": os.environ.get("TEST_DATABASE_URL_MIG", "postgresql+psycopg://makeeping_owner:owner_dev@127.0.0.1:55434/makeeping_test"),
    "PLATAFORMA_HOST": "plataforma.test",
    "ESQUEMA_PUBLICO": "http",
    "ALMACEN_RUTA": tempfile.mkdtemp(prefix="makeeping_almacen_"),
})

import re  # noqa: E402
import uuid  # noqa: E402
from datetime import date  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.config import ajustes  # noqa: E402

SUPER = os.environ.get("TEST_DATABASE_URL_SUPER", "postgresql+psycopg://owner:owner@127.0.0.1:55434/makeeping_test")
CLAVE = "ClaveDePrueba-2026!"


def hoy() -> date:
    """El día de la empresa de prueba (zona de Madrid), no el del ordenador: a las 23:30 en Canarias ya es mañana allí."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Europe/Madrid")).date()


@pytest.fixture(scope="session", autouse=True)
def _esquema():
    from alembic import command
    from alembic.config import Config

    motor = create_engine(ajustes().database_url_migraciones)
    with motor.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public; GRANT USAGE ON SCHEMA public TO makeeping_app"))
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "migrations"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _limpiar():
    from app.limites import limitador
    limitador.reset()
    yield
    import app.bd as bd
    if bd._motor is not None:
        bd._motor.dispose()
    with create_engine(SUPER, isolation_level="AUTOCOMMIT").connect() as c:
        c.execute(text("select pg_terminate_backend(pid) from pg_stat_activity where datname = current_database() and pid <> pg_backend_pid()"))
    motor = create_engine(ajustes().database_url_migraciones)
    with motor.begin() as c:
        tablas = c.execute(text("select tablename from pg_tables where schemaname='public' and tablename <> 'alembic_version'")).scalars().all()
        # El disparador impide borrar fichajes al rol de la aplicación; aquí borra el propietario.
        c.execute(text("TRUNCATE " + ", ".join(tablas) + " CASCADE"))


class Fabrica:
    clave = CLAVE

    def empresa(self, nombre="Hotel Uno", host="uno.test", tipo="hotel", **ajustes_emp):
        from app.bd import nueva_sesion
        from app.modelos import Dominio, Tenant
        db = nueva_sesion()
        t = Tenant(nombre=nombre, slug=re.sub(r"[^a-z0-9]+", "-", nombre.lower()) + uuid.uuid4().hex[:4], tipo=tipo, ajustes=ajustes_emp)
        db.add(t)
        db.flush()
        db.add(Dominio(tenant_id=t.id, host=host, verificado=True, token_verificacion="x", principal=True))
        db.commit()
        db.close()
        return t

    def usuario(self, tenant, rol="camarera", nombre=None, email=None, **kw):
        from app.bd import nueva_sesion
        from app.modelos import Usuario
        from app.seguridad.claves import hash_contrasena
        db = nueva_sesion(tenant.id)
        u = Usuario(tenant_id=tenant.id, email=email or f"{rol}{uuid.uuid4().hex[:5]}@ejemplo.es", nombre=nombre or rol.capitalize(),
                    rol=rol, password_hash=hash_contrasena(CLAVE), **kw)
        db.add(u)
        db.commit()
        db.close()
        return u

    def hotel(self, tenant, nombre="Hotel Uno", plantas=2, por_planta=10, secciones=False):
        """Hotel con plantas «Planta N» y habitaciones N01..N{por_planta}. Devuelve (hotel, {numero: habitacion})."""
        from app.bd import nueva_sesion
        from app.modelos import Habitacion, Hotel, Planta, Seccion
        db = nueva_sesion(tenant.id)
        h = Hotel(tenant_id=tenant.id, nombre=nombre)
        db.add(h)
        db.flush()
        habs = {}
        for p in range(1, plantas + 1):
            pl = Planta(tenant_id=tenant.id, hotel_id=h.id, nombre=f"Planta {p}", orden=p)
            db.add(pl)
            se = None
            if secciones:
                se = Seccion(tenant_id=tenant.id, hotel_id=h.id, nombre=f"Sección {p}", orden=p)
                db.add(se)
            db.flush()
            for n in range(1, por_planta + 1):
                num = f"{p}{n:02d}"
                x = Habitacion(tenant_id=tenant.id, hotel_id=h.id, planta_id=pl.id, seccion_id=se.id if se else None, numero=num,
                               ultima_limpieza=hoy())
                db.add(x)
                habs[num] = x
        db.commit()
        habs = {k: v.id for k, v in habs.items()}
        hid = h.id
        db.close()
        return hid, habs


@pytest.fixture
def fabrica():
    return Fabrica()


@pytest.fixture
def web():
    from fastapi.testclient import TestClient

    from app.main import app

    def cliente(host="uno.test"):
        return TestClient(app, base_url=f"http://{host}", follow_redirects=False)

    return cliente


def csrf_de(c) -> str:
    """Token CSRF de la visita (lo crea la primera página que se carga)."""
    valor = c.cookies.get("mas_csrf")
    for pagina in ("/login", "/plataforma/login"):
        if valor:
            break
        c.get(pagina)
        valor = c.cookies.get("mas_csrf")
    return valor


def entrar(c, u, clave=CLAVE):
    r = c.post("/login", data={"email": u.email, "clave": clave, "csrf": csrf_de(c)})
    assert r.status_code == 303, r.text[:500]
    return r


def enviar(c, url, datos=None, files=None):
    datos = dict(datos or {})
    datos["csrf"] = csrf_de(c)
    return c.post(url, data=datos, files=files)


@pytest.fixture
def db_de():
    """Sesión de base de datos fijada a una empresa (para preparar o comprobar datos)."""
    from app.bd import nueva_sesion
    abiertas = []

    def abrir(tenant):
        s = nueva_sesion(tenant.id)
        abiertas.append(s)
        return s

    yield abrir
    for s in abiertas:
        s.close()
