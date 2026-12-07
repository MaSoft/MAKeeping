"""Cambios de turno entre compañeras, plan de vacaciones con sorteo e informe de carga de trabajo."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.modelos import DiaCuadrante, Hotel, Intercambio, PlanVacaciones, PreferenciaVacaciones, Servicio, Tenant, Usuario
from app.servicios import cuadrante as csvc, equipo as esvc
from tests.conftest import entrar, enviar, hoy


def _base(fabrica, db_de, n=3):
    t = fabrica.empresa()
    hid, habs = fabrica.hotel(t, plantas=1, por_planta=4)
    gente = [fabrica.usuario(t, "camarera", nombre=f"Camarera {i}") for i in range(n)]
    gob = fabrica.usuario(t, "gobernanta")
    db = db_de(t)
    return t, db, db.get(Tenant, t.id), db.get(Hotel, hid), gente, gob, habs


def test_cambio_de_turno_completo(web, fabrica, db_de):
    t, db, tenant, hotel, gente, gob, _ = _base(fabrica, db_de, n=2)
    turnos = csvc.turnos_de(db, tenant)
    m = turnos[0]
    d = hoy() + timedelta(days=3)
    yo = db.get(Usuario, gob.id)
    csvc.poner(db, tenant, hotel, db.get(Usuario, gente[0].id), d, str(m.id), yo, "", hoy())
    csvc.poner(db, tenant, hotel, db.get(Usuario, gente[1].id), d, "libre", yo, "", hoy())
    db.commit()
    a, b, g = web(), web(), web()
    entrar(a, gente[0]), entrar(b, gente[1]), entrar(g, gob)
    assert enviar(a, "/intercambios", {"companera": str(gente[1].id), "fecha": d.isoformat(), "comentario": "Tengo médico"}).status_code == 303
    x = db.execute(select(Intercambio)).scalar_one()
    # Gobernanza no puede aprobar hasta que acepte la compañera.
    r = enviar(g, f"/intercambios/{x.id}/aprobar")
    assert "no está pendiente" in g.get(r.headers["location"]).text
    enviar(b, f"/intercambios/{x.id}/aceptar")
    pagina = g.get("/ausencias").text
    assert "Cumple los descansos" in pagina
    enviar(g, f"/intercambios/{x.id}/aprobar")
    db.expire_all()
    assert db.get(Intercambio, x.id).estado == "aprobado"
    celda = lambda u: db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == u.id, DiaCuadrante.fecha == d)).scalar_one()  # noqa: E731
    assert celda(gente[0]).tipo == "libre" and celda(gente[1]).tipo == "turno"


def test_cambio_que_rompe_el_descanso_no_se_aprueba(fabrica, db_de):
    t, db, tenant, hotel, gente, gob, _ = _base(fabrica, db_de, n=2)
    m, tarde = csvc.turnos_de(db, tenant)[:2]
    d = hoy() + timedelta(days=3)
    yo = db.get(Usuario, gob.id)
    a, b = db.get(Usuario, gente[0].id), db.get(Usuario, gente[1].id)
    # A: tarde el día anterior y libre ese día; B: mañana ese día. Si A coge la mañana, solo descansa 9 h.
    csvc.poner(db, tenant, hotel, a, d - timedelta(days=1), str(tarde.id), yo, "", hoy())
    csvc.poner(db, tenant, hotel, a, d, "libre", yo, "", hoy())
    csvc.poner(db, tenant, hotel, b, d - timedelta(days=1), "libre", yo, "", hoy())
    csvc.poner(db, tenant, hotel, b, d, str(m.id), yo, "", hoy())
    db.commit()
    x = esvc.pedir(db, tenant, a, b, d, None, "", hoy())
    esvc.responder(db, tenant, x, b, "aceptar", "", hoy())
    fallos = esvc.problemas(db, tenant, x, yo, hoy())
    assert fallos and "descanso" in fallos[0]
    try:
        esvc.responder(db, tenant, x, yo, "aprobar", "", hoy())
        assert False, "debía negarse"
    except esvc.ErrorEquipo as e:
        assert "No se puede aprobar" in str(e)
    # La simulación no ha cambiado nada.
    db.expire_all()
    assert db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == a.id, DiaCuadrante.fecha == d)).scalar_one().tipo == "libre"


def test_cambio_valida_la_peticion(fabrica, db_de):
    t, db, tenant, hotel, gente, gob, _ = _base(fabrica, db_de, n=2)
    a, b = db.get(Usuario, gente[0].id), db.get(Usuario, gente[1].id)
    rec = db.get(Usuario, fabrica.usuario(t, "recepcion").id)
    d = hoy() + timedelta(days=2)
    for otro, texto in ((a, "compañera"), (rec, "departamento"), (b, "aún no está")):
        try:
            esvc.pedir(db, tenant, a, otro, d, None, "", hoy())
            assert False
        except esvc.ErrorEquipo as e:
            assert texto in str(e)


def test_plan_de_vacaciones_con_sorteo(web, fabrica, db_de):
    t, db, tenant, hotel, gente, gob, _ = _base(fabrica, db_de, n=3)
    anio = hoy().year + 1
    g = web()
    entrar(g, gob)
    enviar(g, "/vacaciones/plan", {"hotel": str(hotel.id), "depto": "pisos", "anio": str(anio)})
    p = db.execute(select(PlanVacaciones)).scalar_one()
    enviar(g, f"/vacaciones/{p.id}/tramo", {"desde": f"{anio}-07-01", "hasta": f"{anio}-07-15", "plazas": "1"})
    enviar(g, f"/vacaciones/{p.id}/tramo", {"desde": f"{anio}-08-01", "hasta": f"{anio}-08-15", "plazas": "1"})
    enviar(g, f"/vacaciones/{p.id}/abrir")
    db.expire_all()
    julio, agosto = esvc.tramos(db, db.get(PlanVacaciones, p.id))
    # Las tres quieren julio primero; la tercera solo julio.
    for i, prefs in enumerate(([julio, agosto], [julio, agosto], [julio])):
        c = web()
        entrar(c, gente[i])
        datos = {f"pref{n}": str(tr.id) for n, tr in enumerate(prefs, start=1)}
        assert enviar(c, f"/vacaciones/{p.id}/preferencias", datos).status_code == 303
    enviar(g, f"/vacaciones/{p.id}/sortear")
    db.expire_all()
    plan = db.get(PlanVacaciones, p.id)
    assert plan.estado == "sorteado" and len(plan.orden) == 3
    adj = db.execute(select(PreferenciaVacaciones).where(PreferenciaVacaciones.adjudicada.is_(True))).scalars().all()
    assert len(adj) == 2 and {a.tramo_id for a in adj} == {julio.id, agosto.id}
    # La primera del sorteo se lleva julio, su primera preferencia.
    primera = next(a for a in adj if str(a.usuario_id) == plan.orden[0])
    assert primera.tramo_id == julio.id
    enviar(g, f"/vacaciones/{p.id}/aplicar")
    db.expire_all()
    dias = db.execute(select(DiaCuadrante).where(DiaCuadrante.tipo == "vacaciones")).scalars().all()
    assert len(dias) == 30 and all(x.bloqueado for x in dias)
    assert "Orden del sorteo" in g.get(f"/vacaciones?anio={anio}&depto=pisos").text


def test_informe_de_carga_y_medicion_agregada(web, fabrica, db_de):
    t, db, tenant, hotel, gente, gob, habs = _base(fabrica, db_de, n=2)
    d0 = hoy() - timedelta(days=20)
    inicio = datetime.now(timezone.utc) - timedelta(days=20)
    # 12 salidas de 35 min de una camarera (suficientes para la mediana) y 3 clientes de otra.
    for i in range(12):
        db.add(Servicio(tenant_id=t.id, hotel_id=hotel.id, habitacion_id=list(habs.values())[i % 4], fecha=d0 + timedelta(days=i), tipo="salida",
                        estado="revisada", minutos=30, asignado_id=gente[0].id, hecho_por_id=gente[0].id, inicio=inicio, fin=inicio + timedelta(minutes=35)))
    for i in range(3):
        db.add(Servicio(tenant_id=t.id, hotel_id=hotel.id, habitacion_id=list(habs.values())[i], fecha=d0 + timedelta(days=15 + i), tipo="cliente",
                        estado="hecha", minutos=15, minutos_extra=10, motivo_extra="Niños", asignado_id=gente[1].id, hecho_por_id=gente[1].id,
                        inicio=inicio, fin=inicio + timedelta(minutes=20)))
    db.commit()
    r = esvc.informe_carga(db, tenant, hotel, d0, hoy())
    filas = {f["nombre"]: f for f in r["filas"]}
    assert filas["Camarera 0"]["habitaciones"] == 12 and filas["Camarera 0"]["dias"] == 12
    assert filas["Camarera 1"]["extra_pedido"] == 3 and filas["Camarera 1"]["extra_minutos"] == 30
    salida = next(x for x in r["medicion"] if x["tipo"] == "Salida")
    assert salida["suficiente"] and salida["mediana"] == 35 and salida["referencia"] == 30
    cliente = next(x for x in r["medicion"] if x["tipo"] == "Cliente (repaso)")
    assert not cliente["suficiente"]  # 3 mediciones: no se da cifra (protege a la persona)
    # Pantalla y Excel; la delegada de prevención lo ve, una camarera no.
    p = web()
    entrar(p, fabrica.usuario(t, "prevencion"))
    pagina = p.get(f"/informes/carga?desde={d0.isoformat()}&hasta={hoy().isoformat()}").text
    assert "Camarera 0" in pagina and "Medición de tiempos" in pagina
    assert p.get(f"/informes/carga.xlsx?desde={d0.isoformat()}&hasta={hoy().isoformat()}").status_code == 200
    c = web()
    entrar(c, gente[0])
    assert c.get("/informes/carga").status_code == 403


def test_trimestres():
    assert esvc.trimestre(2026, 1) == (hoy().replace(year=2026, month=1, day=1), hoy().replace(year=2026, month=3, day=31))
    assert esvc.trimestre(2026, 4)[1].isoformat() == "2026-12-31"
