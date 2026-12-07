"""Cuadrante: optimizador con las reglas legales, ausencias, publicación con cambios por escrito y enlace con el reparto."""

from datetime import timedelta

from sqlalchemy import select

from app.modelos import CambioCuadrante, Cobertura, DiaCuadrante, Hotel, Notificacion, SolicitudAusencia, Tenant, Usuario
from app.servicios import cuadrante as csvc, pisos as psvc
from tests.conftest import entrar, enviar, hoy


def _lunes_siguiente():
    d = hoy() + timedelta(days=1)
    return d + timedelta(days=(7 - d.weekday()) % 7)


def _equipo(fabrica, db_de, n=6, cobertura=(4, 4, 4, 4, 4, 3, 3), **ajustes):
    t = fabrica.empresa(**ajustes)
    hid, _ = fabrica.hotel(t, plantas=1, por_planta=2)
    gente = [fabrica.usuario(t, "camarera", nombre=f"Camarera {i}") for i in range(n)]
    db = db_de(t)
    tenant, hotel = db.get(Tenant, t.id), db.get(Hotel, hid)
    turnos = csvc.turnos_de(db, tenant)
    m = turnos[0]
    for ds, minimo in enumerate(cobertura):
        db.add(Cobertura(tenant_id=t.id, hotel_id=hid, rol="camarera", turno_id=m.id, dia_semana=ds, minimo=minimo))
    db.commit()
    return t, db, tenant, hotel, gente, turnos


def test_tope_de_dias_seguidos_opcional(fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=6, max_dias_seguidos=6)
    desde = _lunes_siguiente()
    csvc.optimizar(db, tenant, hotel, "pisos", desde, desde + timedelta(days=27), segundos=10)
    db.commit()
    assert not any("días seguidos" in a.texto for a in csvc.comprobar(db, tenant, hotel, "pisos", desde, desde + timedelta(days=27)))


def test_optimizador_cumple_reglas_y_reparte_descanso(fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de)
    desde = _lunes_siguiente()
    hasta = desde + timedelta(days=27)  # cuatro semanas completas
    r = csvc.optimizar(db, tenant, hotel, "pisos", desde, hasta, segundos=15)
    db.commit()
    assert r.faltas == [], r.faltas
    avisos = csvc.comprobar(db, tenant, hotel, "pisos", desde, hasta)
    assert [a.texto for a in avisos if a.grave] == []
    celdas = csvc.dias(db, t.id, [u.id for u in gente], desde, hasta)
    for u in gente:
        for s in range(4):
            semana = [desde + timedelta(days=7 * s + i) for i in range(7)]
            libres = [d for d in semana if celdas[(u.id, d)].tipo == "libre"]
            assert len(libres) >= 2
            # Un solo bloque de libres por semana (puede empezar el domingo anterior).
            inicios = [d for d in libres if (u.id, d - timedelta(days=1)) not in celdas or celdas[(u.id, d - timedelta(days=1))].tipo != "libre"]
            assert len(inicios) <= 1, "libres no seguidos"
    # Fines de semana libres repartidos de forma justa (diferencia como mucho de uno).
    assert max(r.findes.values()) - min(r.findes.values()) <= 1
    assert sum(r.findes.values()) >= 1


def test_descanso_entre_jornadas_se_detecta_y_se_evita(fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=2, cobertura=(0,) * 7)
    m, tarde = turnos[0], turnos[1]
    u = db.get(Usuario, gente[0].id)
    d = _lunes_siguiente()
    rec = db.get(Usuario, fabrica.usuario(t, "direccion").id)
    csvc.poner(db, tenant, hotel, u, d, str(tarde.id), rec, "", hoy())   # tarde hasta las 23:00
    csvc.poner(db, tenant, hotel, u, d + timedelta(days=1), str(m.id), rec, "", hoy())  # mañana a las 08:00: 9 h
    db.commit()
    avisos = csvc.comprobar(db, tenant, hotel, "pisos", d, d + timedelta(days=1))
    assert any("9 h de descanso" in a.texto for a in avisos)
    # Si no se respeta lo puesto a mano, el optimizador no repite ese par.
    db.query(DiaCuadrante).filter(DiaCuadrante.usuario_id == u.id).update({"origen": "optimizador"})
    db.commit()
    csvc.optimizar(db, tenant, hotel, "pisos", d, d + timedelta(days=6), respetar_manual=False, segundos=5)
    db.commit()
    assert not any("descanso entre jornadas" in a.texto for a in csvc.comprobar(db, tenant, hotel, "pisos", d, d + timedelta(days=6)))


def test_falta_personal_se_avisa_sin_romper(fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=3, cobertura=(5,) * 7)
    d = _lunes_siguiente()
    r = csvc.optimizar(db, tenant, hotel, "pisos", d, d + timedelta(days=6), segundos=5)
    assert r.faltas and "faltan" in r.faltas[0]


def test_solicitud_de_vacaciones_con_impacto_y_paso_al_cuadrante(web, fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=5, cobertura=(4,) * 7)
    gob = fabrica.usuario(t, "gobernanta")
    d = _lunes_siguiente()
    csvc.optimizar(db, tenant, hotel, "pisos", d, d + timedelta(days=13), segundos=8)
    db.commit()
    cam = gente[0]
    c_cam, c_gob = web(), web()
    entrar(c_cam, cam), entrar(c_gob, gob)
    # Buscar un día en que trabaje para que haya impacto.
    trabaja = next(x.fecha for x in db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == cam.id, DiaCuadrante.tipo == "turno")
                                               .order_by(DiaCuadrante.fecha)).scalars())
    assert enviar(c_cam, "/ausencias", {"tipo": "vacaciones", "desde": trabaja.isoformat(), "hasta": trabaja.isoformat()}).status_code == 303
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == gob.id)).first()
    pagina = c_gob.get("/ausencias").text
    assert "Si la apruebas" in pagina and "quedarían 3" in pagina
    sol = db.execute(select(SolicitudAusencia)).scalar_one()
    # Nadie aprueba lo suyo.
    assert enviar(c_cam, f"/ausencias/{sol.id}/aprobar").status_code == 403
    assert enviar(c_gob, f"/ausencias/{sol.id}/aprobar", {"respuesta": "Disfruta"}).status_code == 303
    db.expire_all()
    x = db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == cam.id, DiaCuadrante.fecha == trabaja)).scalar_one()
    assert x.tipo == "vacaciones" and x.bloqueado
    # El optimizador la respeta.
    csvc.optimizar(db, tenant, hotel, "pisos", d, d + timedelta(days=13), respetar_manual=False, segundos=5)
    db.commit()
    db.expire_all()
    assert db.get(DiaCuadrante, x.id).tipo == "vacaciones"


def test_deseo_de_librar(fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=6, cobertura=(3,) * 7)
    d = _lunes_siguiente() + timedelta(days=2)  # un miércoles
    db.add(SolicitudAusencia(tenant_id=t.id, usuario_id=gente[0].id, tipo="librar", desde=d, hasta=d))
    db.commit()
    r = csvc.optimizar(db, tenant, hotel, "pisos", d - timedelta(days=2), d + timedelta(days=4), segundos=5)
    db.commit()
    assert r.deseos == (1, 1)
    assert db.execute(select(DiaCuadrante).where(DiaCuadrante.usuario_id == gente[0].id, DiaCuadrante.fecha == d)).scalar_one().tipo == "libre"


def test_publicar_y_cambios_por_escrito(web, fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=4, cobertura=(2,) * 7)
    gob = fabrica.usuario(t, "gobernanta")
    c = web()
    entrar(c, gob)
    sig = (hoy().replace(day=28) + timedelta(days=4)).replace(day=1)
    mes = sig.strftime("%Y-%m")
    # Sin completar no se publica.
    r = enviar(c, "/cuadrante/publicar", {"hotel": str(hotel.id), "depto": "pisos", "mes": mes})
    assert "sin asignar" in c.get(r.headers["location"]).text
    enviar(c, "/cuadrante/optimizar", {"hotel": str(hotel.id), "depto": "pisos", "mes": mes, "respetar": "1"})
    r = enviar(c, "/cuadrante/publicar", {"hotel": str(hotel.id), "depto": "pisos", "mes": mes})
    assert r.status_code == 303
    cam = gente[1]
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == cam.id, Notificacion.titulo == "Cuadrante publicado")).first()
    # Cambiar un día publicado sin motivo: no; con motivo: queda por escrito y se avisa.
    dia = sig + timedelta(days=3)
    r = enviar(c, "/cuadrante/celda", {"hotel": str(hotel.id), "persona": str(cam.id), "fecha": dia.isoformat(), "valor": "permiso"})
    assert "explica el motivo" in c.get(r.headers["location"]).text
    enviar(c, "/cuadrante/celda", {"hotel": str(hotel.id), "persona": str(cam.id), "fecha": dia.isoformat(), "valor": "permiso",
                                   "motivo": "Lo ha pedido por teléfono"})
    cambio = db.execute(select(CambioCuadrante)).scalar_one()
    assert cambio.despues == "Permiso" and cambio.motivo == "Lo ha pedido por teléfono"
    assert db.execute(select(Notificacion).where(Notificacion.usuario_id == cam.id, Notificacion.urgente.is_(True))).first()
    # La camarera ve su cuadrante publicado y el cambio comunicado.
    cc = web()
    entrar(cc, cam)
    pagina = cc.get(f"/cuadrante/mio?mes={mes}").text
    assert "Cambios comunicados" in pagina and "Lo ha pedido por teléfono" in pagina
    assert c.get(f"/cuadrante/excel?hotel={hotel.id}&mes={mes}&depto=pisos").status_code == 200


def test_mi_cuadrante_no_enseña_lo_no_publicado(web, fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=2, cobertura=(1,) * 7)
    d = hoy() + timedelta(days=2)
    rec = db.get(Usuario, fabrica.usuario(t, "direccion").id)
    csvc.poner(db, tenant, hotel, db.get(Usuario, gente[0].id), d, str(turnos[1].id), rec, "", hoy())
    db.commit()
    c = web()
    entrar(c, gente[0])
    assert "turno-c" not in c.get("/inicio").text.split("Mi semana")[1].split("Mis solicitudes")[0]


def test_reparto_toma_el_personal_del_cuadrante(fabrica, db_de):
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=3, cobertura=(0,) * 7)
    rec = db.get(Usuario, fabrica.usuario(t, "direccion").id)
    for u in gente[:2]:
        csvc.poner(db, tenant, hotel, db.get(Usuario, u.id), hoy(), str(turnos[0].id), rec, "", hoy())
    csvc.poner(db, tenant, hotel, db.get(Usuario, gente[2].id), hoy(), "libre", rec, "", hoy())
    db.commit()
    personal = psvc.personal_dia(db, tenant, hotel, hoy())
    assert sorted(u.nombre for u, _ in personal) == ["Camarera 0", "Camarera 1"]


def test_permisos_del_cuadrante(web, fabrica, db_de):
    t = fabrica.empresa()
    fabrica.hotel(t)
    c = web()
    entrar(c, fabrica.usuario(t, "camarera"))
    assert c.get("/cuadrante").status_code == 403 and c.get("/cuadrante/configuracion").status_code == 403
    assert c.get("/cuadrante/mio").status_code == 200 and c.get("/ausencias").status_code == 200
    g = web()
    entrar(g, fabrica.usuario(t, "gobernanta"))
    rec = fabrica.usuario(t, "recepcion")
    r = enviar(g, "/cuadrante/celda", {"persona": str(rec.id), "fecha": hoy().isoformat(), "valor": "libre"})
    assert r.status_code == 403
    assert g.get(f"/cuadrante/persona/{rec.id}").status_code == 403


def test_configuracion_turnos_cobertura_y_festivos(web, fabrica, db_de):
    t = fabrica.empresa()
    hid, _ = fabrica.hotel(t)
    c = web()
    entrar(c, fabrica.usuario(t, "gobernanta"))
    assert c.get("/cuadrante/configuracion").status_code == 200
    r = enviar(c, "/cuadrante/turnos", {"codigo": "pa", "nombre": "Partido", "inicio": "08:00", "fin": "12:00", "inicio2": "17:00", "fin2": "21:00", "color": "verde"})
    assert "Turno PA guardado" in c.get(r.headers["location"]).text
    for codigo in ("L", "P"):  # L libre, P permiso
        r = enviar(c, "/cuadrante/turnos", {"codigo": codigo, "nombre": "Raro", "inicio": "08:00", "fin": "12:00"})
        assert "ya se usa" in c.get(r.headers["location"]).text
    db = db_de(t)
    from app.modelos import Turno
    p = db.execute(select(Turno).where(Turno.codigo == "PA")).scalar_one()
    assert csvc.minutos(p) == 480
    enviar(c, "/cuadrante/cobertura", {"hotel": str(hid), "depto": "pisos", f"c|camarera|{p.id}|0": "3", f"c|camarera|{p.id}|6": "2"})
    assert len(db.execute(select(Cobertura)).scalars().all()) == 2
    anio = hoy().year
    enviar(c, "/cuadrante/festivos", {"hotel": str(hid), "anio": str(anio), "nacionales": "1"})
    from app.modelos import Festivo
    assert len(db.execute(select(Festivo)).scalars().all()) == 9
    enviar(c, "/cuadrante/festivos", {"hotel": str(hid), "fecha": f"{anio}-05-30", "nombre": "Día de Canarias"})
    assert len(db.execute(select(Festivo)).scalars().all()) == 10


def test_semanas_partidas_por_el_mes(fabrica, db_de):
    """Caso real de la demo (noviembre de 2026 empieza en domingo y acaba en lunes): salía todo el mundo libre esos días
    porque las horas de una semana de un día se prorrateaban y no cabía ni un turno."""
    t, db, tenant, hotel, gente, turnos = _equipo(fabrica, db_de, n=6, cobertura=(3,) * 7)
    domingo = _lunes_siguiente() + timedelta(days=6)
    r = csvc.optimizar(db, tenant, hotel, "pisos", domingo, domingo + timedelta(days=8), segundos=8)
    db.commit()
    assert r.faltas == [], r.faltas
    assert not [a.texto for a in csvc.comprobar(db, tenant, hotel, "pisos", domingo, domingo + timedelta(days=8)) if a.grave]
