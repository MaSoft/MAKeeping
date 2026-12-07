"""Puestos (roles) y qué puede hacer cada uno. Se comprueba SIEMPRE en el servidor, no solo en pantalla.

Puestos del área de pisos según el VI Acuerdo Laboral de Hostelería (ALEH VI, modificado por la Resolución de
25/08/2026, BOE-A-2026-18630, anexo de clasificación): «Gobernanta/e o Encargada/o general» (grupo 1.º) y «Camarera/o
pisos» (grupo 2.º), que incluye las antiguas lencera, planchadora, costurera y lavandera. Subgobernanta/e, valet y
limpieza de zonas comunes NO aparecen así en ese texto: se usan porque son los nombres habituales en los hoteles
(decisión del usuario, 30/10/2026); cada empresa los asigna según su convenio provincial.
"""

from __future__ import annotations

NOMBRES_ROL = {
    "direccion": "Dirección",
    "gobernanta": "Gobernanta/e",
    "subgobernanta": "Subgobernanta/e",
    "recepcion": "Recepción",
    "mantenimiento": "Mantenimiento",
    "camarera": "Camarera/o de pisos",
    "valet": "Valet de pisos",
    "lenceria": "Lencería y lavandería",
    "limpieza": "Limpieza de zonas comunes",
    "administracion": "Administración de personal",
    # Delegada/o de prevención (art. 36 LPRL): solo consulta el informe de carga de trabajo. El convenio de Tenerife pide
    # informarle periódicamente de las condiciones y partes de trabajo de las camareras de pisos.
    "prevencion": "Delegada/o de prevención",
}
ROLES = tuple(NOMBRES_ROL)

# Organizan pisos: preparar el día, repartir, revisar, ver todo.
ROLES_GOBERNANZA = ("direccion", "gobernanta", "subgobernanta")
# Hacen habitaciones (reciben reparto).
ROLES_REPARTO = ("camarera",)
# Ven y atienden incidencias de su departamento.
DESTINO_DE_ROL = {"mantenimiento": "mantenimiento", "valet": "valet", "lenceria": "lenceria", "recepcion": "recepcion"}
# Recepción: llegadas, salidas y prioridades.
ROLES_RECEPCION = ("direccion", "gobernanta", "subgobernanta", "recepcion")
# Gestionan el control horario de todos (aprobar correcciones, exportar, enlace de Inspección).
ROLES_JORNADA = ("direccion", "gobernanta", "administracion")
ROL_ADMINISTRACION = "administracion"
# Quién ficha (todo el personal; Administración también).
ROLES_EQUIPO = ROLES
# Administración de la empresa (usuarios, hoteles, ajustes).
ROLES_ADMIN = ("direccion",)
# Informe de carga de trabajo (Comité de Seguridad y Salud).
ROLES_CARGA = ("direccion", "gobernanta", "prevencion")
# Configuración de hoteles, plantas y habitaciones.
ROLES_CONFIG_HOTEL = ("direccion", "gobernanta")


def es_gobernanza(rol: str) -> bool:
    return rol in ROLES_GOBERNANZA


def gestiona_jornada(rol: str) -> bool:
    return rol in ROLES_JORNADA


def exige_2fa(usuario) -> bool:
    """Doble factor obligatorio solo si se ha marcado para esa cuenta (Administración › Usuarios)."""
    return bool(usuario.exige_2fa)


# Rol que puede dar de alta cada rol (nadie se crea un superior).
PUEDE_CREAR = {
    "direccion": ROLES,
    "gobernanta": ("subgobernanta", "camarera", "valet", "lenceria", "limpieza"),
}
