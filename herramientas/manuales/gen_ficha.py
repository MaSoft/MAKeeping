"""Ficha técnica de MAKeeping con la cabecera (CSS) de la ficha de MASupport."""
import os
import re

# Carpeta que contiene MAKEEPING y MASUPPORT (la ficha toma la cabecera de la de MASupport)
BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
m = open(os.path.join(BASE, "MASUPPORT", "ficha_MASupport.html"), encoding="utf-8").read()
cab = m[:m.index("<body>")].replace("MASupport", "MAKeeping")
cab = re.sub(r"--accent:\s*#[0-9a-fA-F]{6}", "--accent:#1d4ed8", cab)
fin = m[m.index("</table>", m.index("<h2>Estado</h2>")) + len("</table>"):]

cuerpo = """<body>
<header>
  <h1>MAKeeping</h1>
  <div class="version"><span class="version">v0.3.0</span> · Gestión de pisos (housekeeping) multiempresa · Masoft.es</div>
</header>
<main>
<div class="resumen">
  <div class="summary-card"><div class="label">Versión</div><div class="value">0.3.0</div><div class="sub">31/10/2026 · Habitaciones y reparto (0.1.0) · cuadrante con optimizador de descansos, ausencias y publicación (0.2.0) · cambios de turno, plan de vacaciones con sorteo e informe de carga (0.3.0) · APK 0.1.0 · paquete de instalación limpia</div></div>
  <div class="summary-card"><div class="label">Servidor</div><div class="value">FastAPI</div><div class="sub">Python 3.12 · PostgreSQL 16 · Redis · Docker · Caddy</div></div>
  <div class="summary-card"><div class="label">Aplicación móvil</div><div class="value">Android</div><div class="sub">Kotlin + Compose · Android 8+ · es.masoft.makeeping</div></div>
  <div class="summary-card"><div class="label">Pruebas</div><div class="value">Servidor y APK</div><div class="sub">65 del servidor (PostgreSQL real) y 123 de la APK (capturas, textos, lógica y prueba real)</div></div>
</div>

<h2>Qué hace</h2>
<p>Gestión del departamento de pisos para hoteles con plantilla propia y empresas externas de limpieza: plano de habitaciones por plantas con su estado (ocupada o vacía; sucia, limpia o revisada; fuera de servicio u orden), preparar el día con salidas, llegadas con hora y VIP (a mano o importando el listado de recepción en Excel o CSV), vacías que entran cada pocos días con aviso de dejar correr el agua, reparto por carga de referencia en bloques seguidos por planta con tope opcional, hoja de cada camarera en el orden que ella elija con «necesita más tiempo», revisión de salidas, VIP y una al azar con lista configurable, recepción dentro del programa (ha salido, entra, listas para vender), incidencias con foto para cada departamento, objetos olvidados, cuadrante mensual del equipo y de cada persona con optimizador de descansos (OR-Tools CP-SAT) y comprobación legal, publicación con cambios comunicados por escrito, turnos, cobertura y festivos, ausencias con su efecto en la cobertura, cambios de turno entre compañeras comprobados antes de aprobarlos, plan de vacaciones con tramos, plazas y sorteo, informe trimestral de carga para el Comité de Seguridad y Salud, control horario inalterable con acceso para la Inspección, plataforma para dar de alta empresas con su dominio y aplicación móvil que funciona sin cobertura.</p>

<h2>Arquitectura</h2>
<table>
  <tr><th>Pieza</th><th>Tecnología</th><th>Notas</th></tr>
  <tr><td>Web</td><td>FastAPI, Jinja2, htmx, CSS propio</td><td>Sin scripts ni estilos en línea (CSP estricta). Diseño responsive e impresión A4.</td></tr>
  <tr><td>Base de datos</td><td>PostgreSQL 16 con seguridad por filas</td><td>Tres roles: superusuario, propietario (migraciones) y aplicación (sin BYPASSRLS).</td></tr>
  <tr><td>Migraciones</td><td>Alembic 0001–0004</td><td>Servicio «migrar» de un solo uso.</td></tr>
  <tr><td>Optimizador</td><td>OR-Tools CP-SAT (Apache 2.0)</td><td>Reglas legales por encima de la cobertura; descanso de calidad.</td></tr>
  <tr><td>Proxy</td><td>Caddy 2.8.4</td><td>HTTPS a demanda solo para dominios verificados.</td></tr>
  <tr><td>APK</td><td>Kotlin, Compose, Room, WorkManager</td><td>Estructura de MASupport: sesión cifrada, cola sin cobertura con idempotencia, QR de vinculación. 0.1.0 firmada en ANDROID/install.</td></tr>
  <tr><td>Copias</td><td>pg_dump + tar, cifrado con age</td><td>Diaria, 14 días; clave privada fuera del servidor.</td></tr>
</table>

<h2>Estructura</h2>
<div class="dir-tree"><span class="folder">MAKEEPING/</span>
&#9500;&#9472;&#9472; <span class="folder">servidor/</span>   <span class="file">app/ (rutas, servicios, seguridad, plantillas, estaticos, descargas) · migrations/ · scripts/ · tests/</span>
&#9500;&#9472;&#9472; <span class="folder">paquete/</span>    <span class="file">makeeping.sh · docker-compose.yml · Caddyfile(.propio/.prueba) · windows/ · construir_paquete.sh · guía</span>
&#9500;&#9472;&#9472; <span class="folder">INSTALL/</span>    <span class="file">makeeping-0.3.0.tar.gz (+ .sha256) · INSTALAR_EN_WINDOWS.bat · windows/ · guía · LEEME</span>
&#9500;&#9472;&#9472; <span class="folder">ANDROID/</span>    <span class="file">app/ (core, net, data, trabajos, ui) · install/MAKeeping-0.1.0.apk</span>
&#9492;&#9472;&#9472; <span class="file">manual_MAKeeping.html · manuales por perfil (superadmin, dirección, gobernanta, recepción, personal) · ficha_MAKeeping.html · CLAUDE.md</span></div>

<h2>Modelo de datos</h2>
<table>
  <tr><th>Ámbito</th><th>Tablas</th></tr>
  <tr><td>Plataforma (sin RLS)</td><td>tenants, dominios, superadmins, auditoria_plataforma</td></tr>
  <tr><td>Personas</td><td>usuarios, codigos_recuperacion, tokens_acceso, notificaciones, auditoria</td></tr>
  <tr><td>Hoteles</td><td>hoteles, plantas, secciones, tipos_habitacion, habitaciones</td></tr>
  <tr><td>Día de pisos</td><td>servicios, jornadas_pisos, revisiones, incidencias, objetos_olvidados, contadores</td></tr>
  <tr><td>Cuadrante</td><td>turnos, dias_cuadrante, publicaciones_cuadrante, cambios_cuadrante, coberturas, festivos, solicitudes_ausencia</td></tr>
  <tr><td>Equipo</td><td>intercambios, planes_vacaciones, tramos_vacaciones, preferencias_vacaciones</td></tr>
  <tr><td>Control horario</td><td>fichajes, correcciones_fichaje</td></tr>
  <tr><td>Móvil</td><td>tokens_dispositivo, codigos_vinculacion, operaciones_api</td></tr>
</table>

<h2>Seguridad y normativa</h2>
<table>
  <tr><th>Tema</th><th>Medida</th></tr>
  <tr><td>Aislamiento</td><td>Filtro por empresa + RLS (FORCE) en todas las tablas de empresa.</td></tr>
  <tr><td>Accesos</td><td>bcrypt, 12+ caracteres, límite por IP, doble factor (obligatorio por cuenta), sesiones anulables, cierre por inactividad.</td></tr>
  <tr><td>Web</td><td>CSRF, CSP sin scripts en línea, cabeceras de seguridad.</td></tr>
  <tr><td>Móvil</td><td>Token por dispositivo (hash), QR de un uso, solo HTTPS, sin GPS, fotos sin metadatos, idempotencia.</td></tr>
  <tr><td>Cuadrante</td><td>ET arts. 34.3, 34.6 y 37.1; RD 1561/1995 arts. 6, 7 y 9; convenio de hostelería de S/C de Tenerife 2025-2028 arts. 22, 26 y 27 (cifras configurables).</td></tr>
  <tr><td>Jornada</td><td>Registro inalterable (ET 34.9), correcciones aparte con motivo, conservación de cuatro años, acceso temporal para la Inspección.</td></tr>
  <tr><td>Carga de trabajo</td><td>Medición solo agregada (mediana, 10 o más mediciones); nunca el tiempo de una persona.</td></tr>
</table>

<h2>Estado</h2>
<table>
  <tr><th>Elemento</th><th>Estado</th></tr>
  <tr><td>Servidor</td><td>0.3.0; 65 pruebas contra PostgreSQL real.</td></tr>
  <tr><td>APK</td><td>0.1.0 firmada con su propia clave (keystore fuera de Git) y descargable desde el perfil. Aparte, «MAKeeping demo» acepta http, solo para probar en la red local.</td></tr>
  <tr><td>Paquete INSTALL</td><td>0.3.0 (31/10/2026), instalación limpia sin datos de demostración; probados los servicios en modo prueba (HTTPS interno, roles, base vacía, superadministrador) y la huella SHA-256. Sin probar todavía en un Linux limpio ni en Windows.</td></tr>
  <tr><td>Pendiente</td><td>Lencería y amenities, limpiezas a fondo programadas, registro de legionela, informes PDF/Excel, correo de la plataforma.</td></tr>
</table>"""
fin = fin.replace("MASupport", "MAKeeping")
fin = re.sub(r"v\d+\.\d+\.\d+", "v0.3.0", fin)
fin = re.sub(r"\d{2}/\d{2}/2026", "31/10/2026", fin)
open(os.path.join(BASE, "MAKEEPING", "ficha_MAKeeping.html"), "w", encoding="utf-8", newline="\n").write(cab + cuerpo + fin)
print(fin)
