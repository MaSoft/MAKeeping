"""Genera presentacion_MAKeeping.html (raíz del proyecto): presentación comercial para clientes, un solo archivo con las
capturas dentro (WebP en base64), para enviarla o abrirla sin conexión.

Uso:  python gen_presentacion.py          (necesita Pillow)
Capturas: carpeta capturas/ (web = demo con datos ficticios a 1440x900; móvil = capturas de la APK).
Antes de cambiar un texto, comprobarlo en el código: no describir pantallas ni funciones que no existen.
"""
import base64
import io
import pathlib
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("Falta Pillow: pip install pillow")

AQUI = pathlib.Path(__file__).resolve().parent
CAPT = AQUI / "capturas"
SALIDA = AQUI.parent.parent / "presentacion_MAKeeping.html"
VERSION = "0.3.0"
FECHA = "Noviembre 2026"


def img(nombre: str, ancho: int) -> str:
    ruta = CAPT / f"{nombre}.png"
    if not ruta.is_file():
        sys.exit(f"Falta la captura {ruta}")
    with Image.open(ruta) as im:
        im = im.convert("RGB")
        if im.width > ancho:
            im = im.resize((ancho, round(im.height * ancho / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=84, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def web(nombre: str, url: str) -> str:
    return (f'<figure class="navegador"><div class="barra"><i></i><i></i><i></i><span>{url}</span></div>'
            f'<img src="{img(nombre, 1800)}" alt=""></figure>')


def movil(nombre: str, clase: str = "") -> str:
    return f'<figure class="movil {clase}"><img src="{img(nombre, 560)}" alt=""></figure>'


LOGO = ('<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16" fill="#1b3a5c"/>'
        '<path d="M29 12h6v15h-6z M20 30h24v4c0 1-1 2-2 2H22c-1 0-2-1-2-2z M21 37h22v14H21z" fill="none" stroke="#fff" '
        'stroke-width="3" stroke-linejoin="round"/><path d="M27 44v7 M32 44v7 M37 44v7" stroke="#fff" stroke-width="3"/></svg>')


def puntos(*items: tuple[str, str]) -> str:
    return '<ul class="puntos">' + "".join(f"<li><b>{t}</b><span>{d}</span></li>" for t, d in items) + "</ul>"


def diapo(contenido: str, clase: str = "") -> str:
    return f'<section class="diapo {clase}">{contenido}</section>'


def cabecera(etiqueta: str, titulo: str, sub: str = "") -> str:
    return (f'<header class="cab"><span class="etiqueta">{etiqueta}</span><h2>{titulo}</h2>'
            + (f"<p>{sub}</p>" if sub else "") + "</header>")


def construir() -> str:
    d = []
    # 1. Portada
    d.append(diapo(f"""
      <div class="portada-texto">
        <div class="marca">{LOGO}<span>MAKeeping</span></div>
        <h1>El departamento de pisos,<br><em>ordenado y en tiempo real</em></h1>
        <p class="lema">Habitaciones, reparto, revisión, recepción, incidencias, cuadrante de turnos y control horario
        en una sola herramienta, en el ordenador y en el móvil.</p>
        <p class="firma">Masoft.es · {FECHA}</p>
      </div>
      <div class="portada-img">{web("web_gobernanta_inicio", "hotel · Inicio")}{movil("04_hoja_claro", "flota")}</div>
    """, "portada"))

    # 2. Problema
    d.append(diapo(cabecera("El reto", "Lo que hoy complica el día a día en pisos",
                            "Lo que más se repite al hablar con gobernantas y camareras de pisos, y en las opiniones publicadas sobre los programas del sector.") + """
      <div class="rejilla3">
        <div class="tarjeta roja"><h3>Repartos que no son justos</h3><p>Cuotas fijas que no miran si la habitación es una salida, un repaso o está peor de lo normal, y recorridos con idas y venidas entre plantas.</p></div>
        <div class="tarjeta roja"><h3>Vigilancia en lugar de ayuda</h3><p>Cronómetros por habitación y localización del móvil que el equipo vive como control, no como apoyo.</p></div>
        <div class="tarjeta roja"><h3>Recepción y pisos desconectados</h3><p>Llamadas para saber si un cliente ya salió o si una habitación está lista; estados que se pierden o se pisan.</p></div>
        <div class="tarjeta roja"><h3>Avisos que se pierden</h3><p>Averías comunicadas de palabra o en papel, sin seguimiento, y habitaciones bloqueadas sin que nadie lo sepa.</p></div>
        <div class="tarjeta roja"><h3>Cuadrantes en hojas de cálculo</h3><p>Horas de cálculo cada mes, descansos que no cuadran con el convenio y cambios sin dejar constancia.</p></div>
        <div class="tarjeta roja"><h3>Puesta en marcha difícil</h3><p>Programas complejos de configurar y que el personal no termina de usar.</p></div>
      </div>
      <div class="destacado">MAKeeping nace para resolver <b>exactamente esto</b>: repartos justos, comunicación al instante entre recepción y pisos, y un equipo que trabaja sin sentirse vigilado.</div>"""))

    # 3. Solución
    d.append(diapo(cabecera("La solución", "Una herramienta para todo el departamento",
                            "Cada persona entra y ve lo suyo: lo que tiene que hacer hoy y lo que necesita saber.") + """
      <div class="rejilla-puestos">
        <div><b>Gobernanta y subgobernanta</b><span>Preparan el día, reparten, revisan, hacen el cuadrante y resuelven ausencias.</span></div>
        <div><b>Camareras de pisos y valets</b><span>Su hoja del día en el móvil, fichaje, averías con foto, su cuadrante y sus peticiones.</span></div>
        <div><b>Recepción</b><span>Confirma salidas, marca prioridades de llegadas y ve qué habitaciones están listas para vender.</span></div>
        <div><b>Mantenimiento y lencería</b><span>Reciben las incidencias que les tocan y las cierran desde el móvil.</span></div>
        <div><b>Dirección y administración</b><span>Hoteles, habitaciones, personal, ajustes, control horario e informes.</span></div>
        <div><b>Prevención</b><span>Consulta el informe trimestral de carga de trabajo (solo lectura).</span></div>
      </div>
      <div class="franja"><span>Web para ordenador y tableta</span><span>App Android para el personal</span><span>Varios hoteles en una misma cuenta</span><span>Para hoteles y para empresas externas de limpieza</span></div>
      <div class="destacado">Todo conectado: lo que marca una camarera en su móvil lo ven <b>al momento</b> la gobernanta y recepción.</div>"""))

    # 4. Inicio por puesto
    d.append(diapo(cabecera("Inicio", "Al entrar, lo importante del día de un vistazo",
                            "Cada indicador lleva directamente a la lista que hay que atender.") +
                   f'<div class="dos"><div class="grande">{web("web_gobernanta_inicio", "Inicio · Gobernanta")}</div>' +
                   puntos(("Habitaciones hechas, por revisar y sin asignar", "Se actualiza mientras el equipo trabaja."),
                          ("Salidas sin confirmar e incidencias abiertas", "Con aviso si alguna habitación está fuera de orden."),
                          ("Carga del equipo hoy", "Cuánto lleva cada persona y cuánto le queda."),
                          ("Quién trabaja hoy y próximas ausencias", "Sacado del cuadrante publicado."),
                          ("Un inicio distinto para cada puesto", "La camarera ve su hoja y su semana; recepción, sus salidas y llegadas.")) + "</div>"))

    # 5. Habitaciones
    d.append(diapo(cabecera("Habitaciones", "El estado de todo el hotel, planta por planta",
                            "Ocupada, vacía sucia, en limpieza, limpia sin revisar, lista o bloqueada, con el tipo de servicio y quién la lleva.") +
                   f'<div class="ancha">{web("web_gobernanta_pisos", "Habitaciones")}</div>'))

    # 6. Preparar y repartir
    d.append(diapo(cabecera("Reparto", "Un reparto equilibrado en segundos",
                            "Se prepara el día escribiendo las salidas y llegadas o importando el listado de recepción (Excel o CSV).") +
                   f'<div class="dos"><div class="grande">{web("web_gobernanta_reparto", "Reparto")}</div>' +
                   puntos(("Bloques seguidos por planta o sección", "Sin paseos de una punta a otra del hotel."),
                          ("Tope diario de habitaciones por persona", "Configurable; algunas comunidades obligan a fijarlo."),
                          ("Minutos de referencia, no cronómetro", "Sirven para repartir de forma justa; nadie ve un reloj corriendo."),
                          ("Jornadas distintas", "Media jornada o salida antes: se tiene en cuenta al repartir."),
                          ("Cambios a mano cuando haga falta", "Reasignar una habitación es elegir otra persona en la lista.")) + "</div>"))

    # 7. Hoja de la camarera
    d.append(diapo(cabecera("Mi hoja", "La camarera de pisos decide su orden",
                            "Su lista del día en el móvil, con lo urgente y lo que hay que repasar arriba.") + f"""
      <div class="moviles">{movil("04_hoja_claro")}{movil("07_hoja_mas_tiempo_claro")}{movil("web_lucia_movil_mi-hoja")}</div>""" +
                   puntos(("Empezar y Hecha", "Dos toques por habitación."),
                          ("«Necesita más tiempo»", "Si una habitación está peor de lo normal, su carga sube y la gobernanta lo ve."),
                          ("No molestar, rechaza el servicio, no durmió", "Recepción se entera al momento."),
                          ("Notas de recepción", "Cuna, cambio de sábanas, cliente VIP…"),
                          ("Espera de salida", "Si el cliente aún no ha salido, la app lo dice: recepción avisa."),), "lado"))

    # 8. Revisión
    d.append(diapo(cabecera("Revisión", "Revisión con lista y devolución con motivo",
                            "Las salidas se revisan y, además, una habitación al azar de cada camarera.") +
                   f'<div class="dos"><div class="grande">{web("web_gobernanta_revision_detalle", "Revisión · Habitación")}</div>' +
                   puntos(("Lista de comprobación", "Se desmarca lo que no está bien."),
                          ("Devolver para repasar", "La camarera recibe el aviso con lo que falta."),
                          ("Correcta = lista para vender", "Recepción recibe el aviso de que la habitación está lista."),) + "</div>"))

    # 9. Recepción
    d.append(diapo(cabecera("Recepción", "Recepción y pisos, por fin conectados",
                            "Recepción trabaja dentro de MAKeeping: sin llamadas para preguntar.") +
                   f'<div class="dos"><div class="grande">{web("web_recepcion_recepcion", "Recepción")}</div>' +
                   puntos(("Salidas", "Un botón «Ha salido» desbloquea la habitación para la camarera."),
                          ("Llegadas con hora y prioridad", "Urgente o preferente: sube en la hoja de la camarera."),
                          ("Vacías listas para vender", "Siempre a la vista."),
                          ("Salidas y entradas no previstas", "Se avisa al equipo en el momento.")) + "</div>"))

    # 10. Incidencias
    d.append(diapo(cabecera("Incidencias", "Averías, faltas y encargos con seguimiento",
                            "Para mantenimiento, lencería, valets u otros departamentos, desde el ordenador o el móvil.") + f"""
      <div class="dos"><div class="grande corta">{web("web_gobernanta_incidencias", "Incidencias")}</div>
      <div class="moviles mini">{movil("11_nueva_incidencia_claro")}{movil("09_incidencias_mantenimiento_claro")}</div></div>
      <div class="franja"><span>Foto desde el móvil, sin la ubicación</span><span>Urgente y «fuera de orden»: la habitación no se ocupa hasta arreglarla</span><span>Registro de objetos olvidados</span></div>"""))

    # 11. Cuadrante
    d.append(diapo(cabecera("Cuadrante", "El cuadrante del mes, optimizado y comprobado",
                            "Un botón propone la mejor combinación de turnos para dar el máximo descanso posible, de forma justa.") +
                   f'<div class="ancha">{web("web_gobernanta_cuadrante", "Cuadrante · Noviembre")}</div>' +
                   '<div class="franja"><span>Descansos, horas entre jornadas y cobertura mínima comprobados</span>'
                   '<span>Fines de semana libres repartidos con justicia</span><span>Publicar avisa a cada persona</span>'
                   '<span>Cambios después de publicar: con motivo y aviso</span><span>Excel e impresión</span></div>'))

    # 12. Ausencias y vacaciones
    d.append(diapo(cabecera("Ausencias y vacaciones", "Peticiones claras y decisiones informadas",
                            "Antes de aprobar se ve si la ausencia deja algún turno por debajo del mínimo.") + f"""
      <div class="dos-igual"><div>{web("web_gobernanta_ausencias", "Ausencias")}<p class="pie">Vacaciones, permisos y días que se prefieren librar, con el aviso de cobertura.</p></div>
      <div>{web("web_gobernanta_vacaciones", "Vacaciones")}<p class="pie">Plan de vacaciones por tramos y plazas, con sorteo transparente y su orden a la vista.</p></div></div>"""))

    # 13. Salud laboral
    d.append(diapo(cabecera("Salud laboral", "Datos reales de carga de trabajo",
                            "Informe trimestral para el Comité de Seguridad y Salud y las personas delegadas de prevención.") +
                   f'<div class="dos"><div class="grande">{web("web_gobernanta_informes_carga", "Carga de trabajo")}</div>' +
                   puntos(("Por persona", "Habitaciones, media por día, máximo, días por encima del tope y peticiones de más tiempo."),
                          ("Medición de tiempos agregada", "Por tipo de servicio y de habitación; nunca por persona, y solo con 10 mediciones o más."),
                          ("Ajuste de las referencias", "Compara la mediana real con los minutos de referencia del reparto."),
                          ("Excel e impresión", "Listo para la reunión trimestral.")) + "</div>"))

    # 14. Control horario
    d.append(diapo(cabecera("Control horario", "Registro de jornada integrado",
                            "Fichaje de entrada, pausas y salida desde la web o el móvil, conforme al art. 34.9 del Estatuto de los Trabajadores.") + f"""
      <div class="moviles">{movil("26_hoy_pregunta_fichar_claro")}{movil("03_hoy_claro")}{movil("28_hoy_fichaje_en_pausa_claro")}</div>""" +
                   puntos(("Recordatorio al entrar", "Si alguien no ha fichado, se le pregunta al abrir el programa."),
                          ("Registro protegido", "Cada fichaje queda encadenado; las correcciones se piden y se aprueban con motivo."),
                          ("Vista del equipo", "Quién está trabajando, en pausa o sin fichar, y horas del mes."),
                          ("Exportación a Excel", "Para la gestoría o una inspección.")), "lado"))

    # 15. App móvil
    d.append(diapo(cabecera("App para el personal", "Pensada para trabajar en planta",
                            "Android. Se vincula en segundos leyendo un código QR desde el perfil de la web.") + f"""
      <div class="moviles cinco">{movil("01_vincular_claro")}{movil("03_hoy_oscuro")}{movil("04_hoja_claro")}{movil("14_cuadrante_claro")}{movil("15_pedir_ausencia_claro")}</div>
      <div class="franja"><span>Funciona sin cobertura: guarda y envía al volver la señal</span><span>Tema claro y oscuro</span><span>Letra grande sin textos cortados</span><span>Sin localización del móvil</span></div>"""))

    # 16. Seguridad
    d.append(diapo(cabecera("Seguridad y privacidad", "Los datos del hotel, protegidos") + """
      <div class="rejilla3">
        <div class="tarjeta"><h3>Instalación propia</h3><p>Se instala en un servidor del cliente (Linux o Windows). Los datos se quedan en casa.</p></div>
        <div class="tarjeta"><h3>Cada empresa, aislada</h3><p>Separación de datos en la propia base de datos: una empresa nunca ve los de otra.</p></div>
        <div class="tarjeta"><h3>Acceso seguro</h3><p>Conexión cifrada, doble factor de autenticación y bloqueo tras intentos fallidos.</p></div>
        <div class="tarjeta"><h3>Permisos por puesto</h3><p>Cada persona ve y hace solo lo que corresponde a su puesto.</p></div>
        <div class="tarjeta"><h3>Sin vigilancia</h3><p>Sin localización, fotos sin ubicación y medición de tiempos solo en conjunto.</p></div>
        <div class="tarjeta"><h3>Registro de actividad</h3><p>Queda constancia de las acciones importantes: quién, qué y cuándo.</p></div>
      </div>
      <div class="destacado">Instalado en su propio servidor: <b>el sistema y la información quedan bajo su control</b>.</div>"""))

    # 17. Puesta en marcha
    d.append(diapo(cabecera("Puesta en marcha", "Cinco pasos para empezar") + """
      <ol class="pasos">
        <li><b>Instalación</b><span>En el servidor del hotel o de la empresa. El instalador lo pregunta todo.</span></li>
        <li><b>Hotel y habitaciones</b><span>Plantas, secciones y habitaciones por rangos (101-112, 201-212…).</span></li>
        <li><b>Personal</b><span>Cada persona recibe un enlace de invitación y pone su contraseña.</span></li>
        <li><b>Móviles</b><span>Se vinculan con un código QR desde el perfil.</span></li>
        <li><b>Primer día</b><span>Se prepara con el listado de recepción y se reparte con un botón.</span></li>
      </ol>""" + f'<div class="ancha baja">{web("web_direccion_admin_hoteles", "Hoteles y habitaciones")}</div>'))

    # 18. Próximamente
    d.append(diapo(cabecera("Hoja de ruta", "Lo que viene",
                            "MAKeeping crece con las demás secciones del hotel.") + """
      <div class="rejilla3">
        <div class="tarjeta azul"><h3>Lencería y amenities</h3><p>Existencias, reposición y control por planta.</p></div>
        <div class="tarjeta azul"><h3>Limpiezas a fondo</h3><p>Programación periódica por habitación y zona.</p></div>
        <div class="tarjeta azul"><h3>Registro de legionela</h3><p>Purgas y controles con su registro.</p></div>
        <div class="tarjeta azul"><h3>Informes en PDF</h3><p>Además de los de Excel e impresión que ya existen.</p></div>
        <div class="tarjeta azul"><h3>Empresas externas</h3><p>Gestión de varios hoteles de distintos clientes.</p></div>
        <div class="tarjeta azul"><h3>Más departamentos</h3><p>Mantenimiento y recepción con más funciones propias.</p></div>
      </div>"""))

    # 19. Cierre
    d.append(diapo(f"""
      <div class="cierre">
        <div class="marca grande-marca">{LOGO}<span>MAKeeping</span></div>
        <h2>Menos llamadas, repartos justos<br>y un equipo que trabaja tranquilo</h2>
        <p>Le preparamos una demostración con las habitaciones y el equipo de su hotel.</p>
        <p class="firma">Desarrollado por Masoft.es</p>
      </div>""", "portada fin"))
    return "\n".join(d)


PLANTILLA = """<!DOCTYPE html>
<html lang="es"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>MAKeeping · Presentación</title>
<style>
:root{--marino:#1b3a5c;--marino2:#0f2740;--azul:#2563eb;--verde:#16a34a;--rojo:#dc2626;--texto:#132033;--suave:#5b6b80;
--fondo:#f4f6fa;--borde:#dde3ea;--blanco:#fff}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:#0b1626;font-family:"Segoe UI",Inter,Roboto,system-ui,sans-serif;color:var(--texto);overflow:hidden}
#escena{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
#lienzo{width:1600px;height:900px;position:relative;transform-origin:center center;flex:none}
.diapo{position:absolute;inset:0;background:var(--fondo);padding:56px 72px 64px;display:flex;flex-direction:column;gap:26px;
 opacity:0;visibility:hidden;transition:opacity .35s ease;overflow:hidden;border-radius:6px}
.diapo.activa{opacity:1;visibility:visible}
.diapo::after{content:"MAKeeping · Masoft.es";position:absolute;left:72px;bottom:24px;font-size:14px;color:#94a3b8;letter-spacing:.04em}
.diapo.portada::after{display:none}
.cab .etiqueta{display:inline-block;font-size:14px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--azul);margin-bottom:10px}
.cab h2{font-size:44px;font-weight:600;line-height:1.1;color:var(--marino2)}
.cab p{font-size:21px;color:var(--suave);margin-top:10px;max-width:1300px;line-height:1.4}
/* Portada */
.portada{background:radial-gradient(1200px 700px at 85% 20%,#24527f 0%,transparent 60%),linear-gradient(135deg,#0f2740,#1b3a5c 60%,#173252);
 color:#fff;flex-direction:row;align-items:center;gap:40px}
.portada-texto{flex:0 0 700px}
.marca{display:flex;align-items:center;gap:16px;font-size:30px;font-weight:600;letter-spacing:.01em}
.marca svg{width:58px;height:58px;border-radius:16px;box-shadow:0 0 0 2px rgba(255,255,255,.25)}
.portada h1{font-size:54px;font-weight:300;line-height:1.08;margin:38px 0 24px}
.portada h1 em{font-style:normal;font-weight:600;color:#93c5fd}
.lema{font-size:22px;line-height:1.5;color:#cbd5e1}
.firma{margin-top:40px;font-size:17px;color:#93a4bb;letter-spacing:.05em}
.portada-img{flex:1;position:relative;height:620px}
.portada-img .navegador{position:absolute;right:-140px;top:30px;width:860px;transform:perspective(1800px) rotateY(-9deg)}
.portada-img .movil.flota{position:absolute;left:0;bottom:-10px;width:230px}
.fin{justify-content:center;text-align:center}
.cierre{display:flex;flex-direction:column;align-items:center;gap:26px}
.cierre h2{font-size:52px;font-weight:300;line-height:1.15}
.cierre p{font-size:23px;color:#cbd5e1}
.grande-marca{font-size:40px}.grande-marca svg{width:80px;height:80px}
/* Marcos */
.navegador{background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 30px 60px -20px rgba(15,39,64,.45),0 0 0 1px rgba(15,39,64,.08)}
.navegador .barra{height:30px;background:#e8edf3;display:flex;align-items:center;gap:7px;padding:0 12px}
.navegador .barra i{width:11px;height:11px;border-radius:50%;background:#cbd3dd}
.navegador .barra i:nth-child(1){background:#f87171}.navegador .barra i:nth-child(2){background:#fbbf24}.navegador .barra i:nth-child(3){background:#34d399}
.navegador .barra span{margin-left:14px;font-size:13px;color:#64748b;background:#fff;border-radius:6px;padding:3px 14px;flex:1;max-width:420px}
.navegador img{display:block;width:100%}
.movil{background:#111;border-radius:34px;padding:9px;box-shadow:0 30px 50px -18px rgba(15,39,64,.5)}
.movil img{display:block;width:100%;border-radius:26px}
/* Distribuciones */
.dos{display:flex;gap:40px;align-items:flex-start;flex:1;min-height:0}
.dos .grande{flex:0 0 1000px}
.dos .grande .navegador img{max-height:560px;}
.dos .grande.corta .navegador img{max-height:420px;object-fit:cover;object-position:top}
.ancha{flex:1;min-height:0;display:flex;justify-content:center;align-items:flex-start}
.ancha .navegador{width:1240px}.ancha .navegador img{max-height:520px;object-fit:cover;object-position:top}
.ancha.baja .navegador{width:1000px}.ancha.baja .navegador img{max-height:340px}
.dos-igual{display:flex;gap:36px;flex:1}.dos-igual>div{flex:1}
.dos-igual .navegador img{max-height:470px;object-fit:cover;object-position:top}
.pie{font-size:18px;color:var(--suave);margin-top:16px;line-height:1.4}
.diapo.lado{display:grid;grid-template-columns:860px 1fr;grid-template-rows:auto 1fr;column-gap:44px}
.diapo.lado .cab{grid-column:1/3}
.moviles{display:flex;gap:26px;align-items:flex-start;justify-content:center}
.moviles .movil{width:260px}
.moviles.mini{flex-direction:row;gap:18px}.moviles.mini .movil{width:200px}
.moviles.cinco .movil{width:236px}
.puntos{list-style:none;display:flex;flex-direction:column;gap:20px;flex:1}
.puntos li{display:flex;flex-direction:column;gap:5px;padding-left:22px;border-left:4px solid var(--azul)}
.puntos b{font-size:22px;color:var(--marino2);font-weight:600}
.puntos span{font-size:18px;color:var(--suave);line-height:1.4}
.franja{display:flex;flex-wrap:wrap;gap:12px}
.destacado{margin-top:auto;margin-bottom:30px;background:linear-gradient(135deg,#0f2740,#1b3a5c);color:#fff;border-radius:16px;padding:30px 40px;font-size:26px;font-weight:300;line-height:1.4}
.destacado b{font-weight:600;color:#93c5fd}
.franja span{background:#fff;border:1px solid var(--borde);border-radius:999px;padding:10px 20px;font-size:17px;color:var(--marino2)}
.franja span::before{content:"✓";color:var(--verde);font-weight:700;margin-right:9px}
.rejilla3{display:grid;grid-template-columns:repeat(3,1fr);gap:24px}
.tarjeta{background:#fff;border:1px solid var(--borde);border-radius:14px;padding:28px 30px;border-top:5px solid var(--marino)}
.tarjeta.roja{border-top-color:var(--rojo)}.tarjeta.azul{border-top-color:var(--azul)}
.tarjeta h3{font-size:24px;font-weight:600;color:var(--marino2);margin-bottom:12px}
.tarjeta p{font-size:18px;line-height:1.45;color:var(--suave)}
.rejilla-puestos{display:grid;grid-template-columns:repeat(3,1fr);gap:22px}
.rejilla-puestos div{background:#fff;border:1px solid var(--borde);border-radius:14px;padding:26px 28px;display:flex;flex-direction:column;gap:10px}
.rejilla-puestos b{font-size:23px;color:var(--marino2);font-weight:600}
.rejilla-puestos span{font-size:18px;color:var(--suave);line-height:1.45}
.pasos{list-style:none;display:grid;grid-template-columns:repeat(5,1fr);gap:18px;counter-reset:p}
.pasos li{background:#fff;border:1px solid var(--borde);border-radius:14px;padding:24px 22px;display:flex;flex-direction:column;gap:8px;counter-increment:p}
.pasos li::before{content:counter(p);width:40px;height:40px;border-radius:50%;background:var(--marino);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:19px;margin-bottom:6px}
.pasos b{font-size:21px;color:var(--marino2)}.pasos span{font-size:16.5px;color:var(--suave);line-height:1.4}
.aviso-demo{position:absolute;right:72px;bottom:22px;font-size:13px;color:#94a3b8}
.portada .aviso-demo{color:#7f91a8}
/* Controles */
#controles{position:fixed;bottom:16px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:8px;
 background:rgba(15,39,64,.82);backdrop-filter:blur(6px);padding:6px 10px;border-radius:999px;color:#fff;font-size:14px;z-index:5;transition:opacity .3s}
#controles button{background:none;border:0;color:#fff;font-size:18px;width:34px;height:34px;border-radius:50%;cursor:pointer}
#controles button:hover{background:rgba(255,255,255,.15)}
#contador{min-width:64px;text-align:center;font-variant-numeric:tabular-nums}
#progreso{position:fixed;left:0;top:0;height:3px;background:var(--azul);z-index:5;transition:width .3s}
body.quieto #controles{opacity:0}
@media print{
 @page{size:1600px 900px;margin:0}
 html,body{overflow:visible;background:#fff;height:auto}
 #escena{position:static;display:block}#lienzo{transform:none!important;width:1600px;height:auto}
 .diapo{position:relative;opacity:1;visibility:visible;width:1600px;height:900px;page-break-after:always;border-radius:0;
  -webkit-print-color-adjust:exact;print-color-adjust:exact}
 #controles,#progreso{display:none}
}
</style></head><body>
<div id="progreso"></div>
<div id="escena"><div id="lienzo">
__DIAPOS__
</div></div>
<nav id="controles" aria-label="Navegación"><button id="ant" title="Anterior (←)">‹</button><span id="contador"></span>
<button id="sig" title="Siguiente (→)">›</button><button id="pant" title="Pantalla completa (F)">⛶</button></nav>
<script>
(function(){
 const d=[...document.querySelectorAll('.diapo')],lienzo=document.getElementById('lienzo');
 d.forEach(s=>{const a=document.createElement('span');a.className='aviso-demo';a.textContent='Capturas con datos de demostración ficticios';
   if(s.querySelector('img'))s.appendChild(a);});
 let i=0;try{const h=parseInt(location.hash.slice(1));if(h>0&&h<=d.length)i=h-1;}catch(e){}
 function ver(n){i=Math.max(0,Math.min(d.length-1,n));d.forEach((s,k)=>s.classList.toggle('activa',k===i));
  document.getElementById('contador').textContent=(i+1)+' / '+d.length;
  document.getElementById('progreso').style.width=((i+1)/d.length*100)+'%';
  try{history.replaceState(null,'','#'+(i+1));}catch(e){}}
 function escala(){const k=Math.min(innerWidth/1600,innerHeight/900);lienzo.style.transform='scale('+k+')';}
 addEventListener('resize',escala);escala();ver(i);
 addEventListener('keydown',e=>{
  if(['ArrowRight','PageDown',' ','Enter'].includes(e.key)){e.preventDefault();ver(i+1);}
  else if(['ArrowLeft','PageUp','Backspace'].includes(e.key)){e.preventDefault();ver(i-1);}
  else if(e.key==='Home')ver(0);else if(e.key==='End')ver(d.length-1);
  else if(e.key==='f'||e.key==='F')pantalla();});
 document.getElementById('ant').onclick=()=>ver(i-1);document.getElementById('sig').onclick=()=>ver(i+1);
 function pantalla(){if(!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});else document.exitFullscreen();}
 document.getElementById('pant').onclick=pantalla;
 let x0=null;addEventListener('touchstart',e=>{x0=e.touches[0].clientX},{passive:true});
 addEventListener('touchend',e=>{if(x0===null)return;const dx=e.changedTouches[0].clientX-x0;if(Math.abs(dx)>50)ver(i+(dx<0?1:-1));x0=null;});
 let t;function mov(){document.body.classList.remove('quieto');clearTimeout(t);t=setTimeout(()=>document.body.classList.add('quieto'),2500);}
 addEventListener('mousemove',mov);mov();
})();
</script>
</body></html>
"""


def main() -> None:
    html = PLANTILLA.replace("__DIAPOS__", construir())
    SALIDA.write_text(html, encoding="utf-8")
    print(f"{SALIDA} ({SALIDA.stat().st_size / 1_048_576:.1f} MB)")


if __name__ == "__main__":
    main()
