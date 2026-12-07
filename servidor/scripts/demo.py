"""Empresa de demostración con un día de trabajo a medias: python -m scripts.demo <dominio>

Crea «Hotel Demo» (4 plantas, 48 habitaciones, tipos y secciones), su personal, el día de hoy preparado y repartido,
habitaciones en todos los estados, incidencias y objetos olvidados. Datos ficticios y fijos (sin azar): siempre sale lo
mismo para poder enseñarlo y comprobarlo. La contraseña de todas las cuentas se pide por teclado (o DEMO_CLAVE).

Si la empresa de demostración ya existe, no hace nada (no borra datos).
"""

from __future__ import annotations

import getpass
import os
import sys
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from app.bd import fijar_tenant, nueva_sesion
from app.modelos import (
    Dominio, Habitacion, Hotel, Incidencia, ObjetoOlvidado, Planta, Seccion, Tenant, TipoHabitacion, Usuario,
)
from app.seguridad.claves import hash_contrasena, problema_contrasena
from app.servicios import pisos as psvc

PERSONAL = [
    ("direccion", "Marta Díaz", "direccion"), ("gobernanta", "Carmen Ruiz", "gobernanta"), ("subgobernanta", "Rosa Medina", "subgobernanta"),
    ("recepcion", "Javier Soto", "recepcion"), ("recepcion", "Laura Mesa", "laura"), ("mantenimiento", "Antonio León", "mantenimiento"), ("valet", "Iván Cruz", "valet"),
    ("camarera", "Lucía Pérez", "lucia"), ("camarera", "Ana Gómez", "ana"), ("camarera", "Elena Martín", "elena"),
    ("camarera", "Sofía Torres", "sofia"), ("camarera", "Nerea Vidal", "nerea"), ("administracion", "Pilar Ortega", "personal"),
]


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Uso: python -m scripts.demo <dominio>   (p. ej. localhost)")
    host = sys.argv[1].strip().lower()
    clave = os.environ.get("DEMO_CLAVE") or getpass.getpass("Contraseña para todas las cuentas de la demo (mín. 12): ")
    if problema := problema_contrasena(clave):
        sys.exit(problema)
    hoy = date.today()
    with nueva_sesion() as db:
        if db.execute(select(Dominio).where(Dominio.host == host)).first():
            sys.exit(f"Ya hay una empresa con el dominio {host}: no se toca nada.")
        t = Tenant(nombre="Hotel Demo", slug="hotel-demo", tipo="hotel", zona_horaria="Atlantic/Canary", ajustes={"max_habitaciones": 16},
                   datos_legales={"razon_social": "Hotel Demo (datos ficticios)"})
        db.add(t)
        db.flush()
        db.add(Dominio(tenant_id=t.id, host=host, verificado=True, token_verificacion="demo", principal=True))
        fijar_tenant(db, t.id)
        h = Hotel(tenant_id=t.id, nombre="Hotel Demo", direccion="Avenida del Mar 1")
        db.add(h)
        db.flush()
        tipos = {n: TipoHabitacion(tenant_id=t.id, nombre=n, factor=f, camas=c) for n, f, c in
                 (("Doble", 100, 2), ("Individual", 80, 1), ("Familiar", 130, 4), ("Suite", 150, 2))}
        db.add_all(tipos.values())
        habs: dict[str, Habitacion] = {}
        for p in range(1, 5):
            pl = Planta(tenant_id=t.id, hotel_id=h.id, nombre=f"Planta {p}", orden=p)
            sa = Seccion(tenant_id=t.id, hotel_id=h.id, nombre=f"Planta {p} · ala A", orden=p * 2 - 1)
            sb = Seccion(tenant_id=t.id, hotel_id=h.id, nombre=f"Planta {p} · ala B", orden=p * 2)
            db.add_all([pl, sa, sb])
            db.flush()
            for n in range(1, 13):
                num = f"{p}{n:02d}"
                tipo = "Suite" if (p == 4 and n > 10) else "Familiar" if n in (1, 12) else "Individual" if n == 6 else "Doble"
                x = Habitacion(tenant_id=t.id, hotel_id=h.id, planta_id=pl.id, seccion_id=(sa if n <= 6 else sb).id, tipo_id=tipos[tipo].id,
                               numero=num, ultima_limpieza=hoy - timedelta(days=1), ocupacion="ocupada" if (n % 4) else "vacia")
                db.add(x)
                habs[num] = x
        habs["210"].ultima_limpieza = hoy - timedelta(days=6)  # vacía sin uso: aviso del agua
        habs["308"].ocupacion, habs["308"].limpieza = "vacia", "revisada"
        gente = {}
        for rol, nombre, usuario in PERSONAL:
            u = Usuario(tenant_id=t.id, email=f"{usuario}@demo.makeeping.es", nombre=nombre, rol=rol, password_hash=hash_contrasena(clave),
                        hotel_id=h.id)
            db.add(u)
            gente[usuario] = u
        db.flush()
        secs = {s.nombre: s.id for s in db.execute(select(Seccion).where(Seccion.hotel_id == h.id)).scalars()}
        for usuario, sec in (("lucia", "Planta 1 · ala A"), ("ana", "Planta 2 · ala A"), ("elena", "Planta 3 · ala A"), ("sofia", "Planta 4 · ala A")):
            gente[usuario].seccion_id = secs[sec]
        db.commit()
        # Día de hoy: salidas, llegadas, VIP, reparto.
        prev = psvc.Previsto.de_textos(salidas="101, 102, 105, 203, 207, 302, 309, 401, 411", llegadas="102 12:30, 104, 207 15:00, 309 13:00, 404, 411 17:00",
                                       vip="411, 305")
        prev.notas = {"305": "Cliente de larga estancia: cambio de sábanas hoy", "104": "Cuna para bebé"}
        psvc.preparar_dia(db, t, h, hoy, prev)
        psvc.fijar_personal(db, t, h, hoy, {gente[u].id: (240 if u == "nerea" else None) for u in ("lucia", "ana", "elena", "sofia", "nerea")})
        psvc.repartir(db, t, h, hoy)
        db.commit()
        servs = {db.get(Habitacion, s.habitacion_id).numero: s for s in psvc.servicios_dia(db, t.id, h.id, hoy)}
        cuando = datetime.combine(hoy, time(9, 0), timezone.utc)

        def hecha(num, minutos):
            s = servs[num]
            s.salida_hecha = s.salida_hecha or s.tipo in ("salida", "salida_entrada")
            hab = habs[num]
            if s.tipo in ("salida", "salida_entrada"):
                hab.ocupacion = "vacia"
            s.estado, s.inicio, s.fin, s.hecho_por_id = "hecha", cuando, cuando + timedelta(minutes=minutos), s.asignado_id
            hab.limpieza = "limpia" if s.revisar or hab.ocupacion == "ocupada" else "revisada"
            hab.ultima_limpieza = hoy

        for num in ("101", "103", "203", "302"):
            hecha(num, 25)
        for num in ("101",):
            servs[num].estado = "revisada"
            habs[num].limpieza = "revisada"
        servs["102"].salida_hecha = True
        habs["102"].ocupacion, habs["102"].limpieza = "vacia", "en_curso"
        servs["102"].estado, servs["102"].inicio = "en_curso", cuando
        servs["106"].estado = "no_molestar"
        servs["205"].minutos_extra, servs["205"].motivo_extra = 20, "Muchos restos de comida y arena"
        habs["409"].bloqueo, habs["409"].bloqueo_motivo = "fuera_orden", "Incidencia abierta"
        db.add(Incidencia(tenant_id=t.id, numero=1, hotel_id=h.id, habitacion_id=habs["409"].id, destino="mantenimiento", urgente=True, bloquea=True,
                          descripcion="Fuga de agua debajo del lavabo", creado_por_id=gente["sofia"].id))
        db.add(Incidencia(tenant_id=t.id, numero=2, hotel_id=h.id, habitacion_id=habs["104"].id, destino="valet", descripcion="Subir una cuna",
                          creado_por_id=gente["recepcion"].id))
        db.add(Incidencia(tenant_id=t.id, numero=3, hotel_id=h.id, lugar="Office planta 2", destino="lenceria", descripcion="Faltan 10 toallas de baño",
                          creado_por_id=gente["ana"].id))
        db.add(ObjetoOlvidado(tenant_id=t.id, numero=1, hotel_id=h.id, habitacion_id=habs["203"].id, descripcion="Cargador de móvil blanco",
                              encontrado_por_id=gente["ana"].id, guardado_en="Armario de gobernanta, caja 1"))
        from app.modelos import Contador
        db.add_all([Contador(tenant_id=t.id, clave="incidencia", valor=3), Contador(tenant_id=t.id, clave="objeto", valor=1)])
        db.commit()
        from scripts.demo_cuadrante import cargar
        cargar(db, t, h, hoy)
        from scripts.demo_equipo import cargar as cargar_equipo
        cargar_equipo(db, t, h, hoy)
    print(f"Demo creada en {host}. Cuentas: " + ", ".join(f"{u}@demo.makeeping.es" for _, _, u in PERSONAL))


if __name__ == "__main__":
    main()
