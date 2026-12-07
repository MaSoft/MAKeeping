"""Importar el listado del día del programa de recepción (Opera, etc.) en Excel o CSV.

Columnas reconocidas (la primera fila son los títulos; da igual mayúsculas, tildes y orden):
  habitación | tipo (salida, llegada, salida y llegada, cliente) | hora (llegada) | vip (sí/no o cualquier texto) | notas
Solo hacen falta habitación y tipo. Lo que no se entiende se devuelve como error de esa fila; no se inventa nada.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata

from app.servicios.pisos import Previsto

MAX_BYTES = 2 * 1024 * 1024
MAX_FILAS = 5000

_TITULOS = {
    "habitacion": ("habitacion", "hab", "room", "numero", "n", "nº", "num"),
    "tipo": ("tipo", "estado", "status", "movimiento"),
    "hora": ("hora", "hora llegada", "eta", "llegada hora"),
    "vip": ("vip",),
    "notas": ("notas", "observaciones", "comentarios", "nota"),
}


def _normal(t) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower().strip()
    return re.sub(r"\s+", " ", t)


def _tipo(valor: str) -> str | None:
    v = _normal(valor)
    if not v:
        return None
    sale = any(x in v for x in ("salida", "due out", "checkout", "check out", "c/o", "dep"))
    entra = any(x in v for x in ("llegada", "entrada", "arrival", "check in", "checkin", "arr"))
    if sale and entra:
        return "salida_entrada"
    if sale:
        return "salida"
    if entra:
        return "llegada"
    if any(x in v for x in ("cliente", "estancia", "stayover", "in house", "ocupada")):
        return "cliente"
    return None


def _filas_csv(datos: bytes) -> list[list[str]]:
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = datos.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialecto = csv.Sniffer().sniff(texto[:4096], delimiters=";,\t")
    except csv.Error:
        dialecto = csv.excel
        dialecto.delimiter = ";" if texto.count(";") > texto.count(",") else ","
    return [fila for fila in csv.reader(io.StringIO(texto), dialecto)][: MAX_FILAS + 1]


def _filas_excel(datos: bytes) -> list[list[str]]:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
    ws = wb.active
    filas = []
    for i, fila in enumerate(ws.iter_rows(values_only=True)):
        if i > MAX_FILAS:
            break
        filas.append(["" if c is None else (c.strftime("%H:%M") if hasattr(c, "strftime") else str(c)) for c in fila])
    wb.close()
    return filas


def leer(nombre: str, datos: bytes) -> tuple[Previsto, list[str], int]:
    """(lo previsto, errores por fila, filas leídas)."""
    if len(datos) > MAX_BYTES:
        raise ValueError("El archivo es demasiado grande (máximo 2 MB)")
    ext = nombre.lower().rsplit(".", 1)[-1] if "." in nombre else ""
    if ext in ("xlsx", "xlsm"):
        try:
            filas = _filas_excel(datos)
        except Exception as e:  # noqa: BLE001 - archivo dañado o que no es Excel
            raise ValueError("No se ha podido leer el Excel") from e
    elif ext in ("csv", "txt"):
        filas = _filas_csv(datos)
    else:
        raise ValueError("Formato no admitido: usa Excel (.xlsx) o CSV")
    filas = [f for f in filas if any(str(c).strip() for c in f)]
    if len(filas) < 2:
        raise ValueError("El archivo no tiene filas de datos")
    cab = [_normal(c) for c in filas[0]]
    col = {}
    for clave, nombres in _TITULOS.items():
        for i, c in enumerate(cab):
            if c in nombres and clave not in col:
                col[clave] = i
    if "habitacion" not in col or "tipo" not in col:
        raise ValueError("Faltan las columnas «habitación» y «tipo» en la primera fila")
    prev = Previsto()
    errores: list[str] = []

    def celda(fila, clave):
        i = col.get(clave)
        return str(fila[i]).strip() if i is not None and i < len(fila) else ""

    for n, fila in enumerate(filas[1:], start=2):
        hab = celda(fila, "habitacion").upper()
        if hab.endswith(".0") and hab[:-2].isdigit():  # Excel guarda 101 como 101.0
            hab = hab[:-2]
        if not hab:
            continue
        tipo = _tipo(celda(fila, "tipo"))
        if tipo is None:
            errores.append(f"Fila {n}: tipo «{celda(fila, 'tipo')}» no reconocido (habitación {hab})")
            continue
        hora = celda(fila, "hora")
        m = re.search(r"(\d{1,2}):(\d{2})", hora)
        hora = f"{int(m.group(1)):02d}:{m.group(2)}" if m and int(m.group(1)) < 24 else ""
        if tipo in ("salida", "salida_entrada"):
            prev.salidas.add(hab)
        if tipo in ("llegada", "salida_entrada"):
            prev.llegadas[hab] = hora
        if tipo == "cliente":
            prev.ocupadas.add(hab)
        vip = _normal(celda(fila, "vip"))
        if vip and vip not in ("no", "n", "0", "false", "falso"):
            prev.vip.add(hab)
        if celda(fila, "notas"):
            prev.notas[hab] = celda(fila, "notas")[:300]
    return prev, errores, len(filas) - 1
