"""Piezas comunes para generar los manuales de MAKeeping con el estándar manual.html (CSS de la guía de instalación)."""
import html
import os

VERSION = "0.3.0"
FECHA = "31/10/2026"
CSS = open(os.path.join(os.path.dirname(__file__), "manual.css"), encoding="utf-8").read()
DESTINO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))  # raíz del proyecto


def tabla(cab, filas):
    t = "<table>\n  <tr>" + "".join(f"<th>{c}</th>" for c in cab) + "</tr>\n"
    for f in filas:
        t += "  <tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>\n"
    return t + "</table>\n"


def param(nombre, tipo, desc):
    clase = {"obligatorio": "badge-required", "opcional": "badge-optional"}.get(tipo, "badge-default")
    return (f'<span class="param-name">{nombre}</span>', f'<span class="badge {clase}">{tipo}</span>', desc)


def rasgos(lista):
    t = '<div class="feature-list">\n'
    for ic, tit, txt in lista:
        t += f'  <div class="feature-item"><div class="feature-icon">{ic}</div><div class="feature-text"><strong>{tit}</strong><span>{txt}</span></div></div>\n'
    return t + "</div>\n"


def flujo(pasos):
    return '<div class="flow">' + "".join(f'<div class="flow-step">{p}</div>' for p in pasos) + "</div>\n"


def aviso(tipo, txt):
    return f'<div class="alert-{tipo}">{txt}</div>\n'


def tarjeta(titulo, cuerpo):
    return f'<div class="card"><div class="card-header">{titulo}</div>{cuerpo}</div>\n'


def lista(items, ordenada=False):
    e = "ol" if ordenada else "ul"
    return f"<{e}>\n" + "".join(f"  <li>{i}</li>\n" for i in items) + f"</{e}>\n"


def ejemplo(titulo, filas, comentario=None):
    """Caso paso a paso: filas (pantalla o botón, valor)."""
    ancho = max(len(a) for a, _ in filas) + 2
    t = f"<h3>{titulo}</h3>\n<pre>"
    if comentario:
        t += f'<span class="comment"># {html.escape(comentario)}</span>\n'
    for a, b in filas:
        t += f'<span class="cmd">{html.escape(a)}</span>{" " * (ancho - len(a))}<span class="string">{html.escape(b)}</span>\n'
    return t.rstrip("\n") + "</pre>\n"


def doc(fichero, titulo, nav_sub, tagline, secciones):
    nav = ""
    cuerpo = ""
    for i, (sid, tit, contenido, subs) in enumerate(secciones, 1):
        nav += f'    <li><a href="#{sid}">{i}. {tit}</a></li>\n'
        cuerpo += f'<section id="{sid}">\n<h2>{i}. {tit}</h2>\n{contenido}'
        for j, (ssid, stit, scont) in enumerate(subs, 1):
            nav += f'    <li><a class="sub" href="#{ssid}">{i}.{j} {stit}</a></li>\n'
            cuerpo += f'<h3 id="{ssid}">{i}.{j} {stit}</h3>\n{scont}'
        cuerpo += "</section>\n\n"
    page = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{titulo}</title>
<style>{CSS}</style>
</head>
<body>
<nav>
  <div class="nav-title">MAKeeping</div>
  <div class="nav-subtitle">{nav_sub} · versión {VERSION}</div>
  <ul>
    <li class="section-title">Manual</li>
{nav}  </ul>
</nav>
<main>
<header class="page-header">
  <h1>{titulo}</h1>
  <div class="version">Versión {VERSION} · Masoft.es · {FECHA}</div>
  <div class="tagline">{tagline}</div>
</header>

{cuerpo}<footer>MAKeeping · {titulo} · versión {VERSION} · actualizado el {FECHA} · Desarrollado por <a href="https://masoft.es">Masoft.es</a></footer>
</main>
</body>
</html>
"""
    with open(os.path.join(DESTINO, fichero), "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    print("escrito", fichero, len(page))


AVISO_LEGAL = (aviso("warning", "<strong>Responsabilidad.</strong> Cada empresa (hotel o empresa de limpieza) es responsable del tratamiento "
                     "de los datos de su personal; quien opera la instalación es encargado del tratamiento. MAKeeping ayuda a cumplir "
                     "las normas laborales, pero las cifras del cuadrante son ajustes que cada empresa debe adaptar a <strong>su</strong> convenio.")
               + tarjeta("Limitaciones", lista([
                   "Software libre y gratuito con licencia MIT (LICENCIA.txt).",
                   "Los minutos por tipo de habitación son una referencia para repartir la carga: no son un cronómetro ni una cuota.",
                   "Las reglas del cuadrante vienen preparadas con el convenio de hostelería de Santa Cruz de Tenerife 2025-2028; en otra "
                   "provincia hay que revisar los ajustes.",
                   "El registro de jornada no se puede borrar ni modificar: las correcciones quedan anotadas aparte, con su motivo.",
                   "MAKeeping no envía correos: las invitaciones se pasan con un enlace.",
               ])))
