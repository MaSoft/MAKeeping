"""Prepara y reparte el día de hoy en la demo (como la gobernanta), sin tocar nada más. La demo solo prepara el día en que se carga.
Uso (desde servidor/, con las variables de la demo): python -m scripts.demo_preparar_hoy"""
from datetime import date
from sqlalchemy import select
from app.bd import nueva_sesion, fijar_tenant
from app.modelos import Dominio, Tenant, Hotel, Usuario
from app.servicios import pisos as psvc

hoy = date.today()
with nueva_sesion() as db:
    d = db.execute(select(Dominio).where(Dominio.host == "localhost")).scalar_one()
    fijar_tenant(db, d.tenant_id)
    t = db.get(Tenant, d.tenant_id)
    h = db.execute(select(Hotel).where(Hotel.tenant_id == t.id)).scalars().first()
    if psvc.servicios_dia(db, t.id, h.id, hoy):
        raise SystemExit("Hoy ya está preparado: no se toca nada.")
    gente = {u.email.split("@")[0]: u for u in db.execute(select(Usuario).where(Usuario.tenant_id == t.id)).scalars()}
    prev = psvc.Previsto.de_textos(salidas="101, 102, 105, 203, 207, 302, 309, 401, 411", llegadas="102 12:30, 104, 207 15:00, 309 13:00, 404, 411 17:00",
                                   vip="411, 305")
    prev.notas = {"305": "Cliente de larga estancia: cambio de sábanas hoy", "104": "Cuna para bebé"}
    psvc.preparar_dia(db, t, h, hoy, prev)
    psvc.fijar_personal(db, t, h, hoy, {gente[u].id: (240 if u == "nerea" else None) for u in ("lucia", "ana", "elena", "sofia", "nerea")})
    psvc.repartir(db, t, h, hoy)
    db.commit()
    print("Preparado:", len(psvc.servicios_dia(db, t.id, h.id, hoy)), "habitaciones")
