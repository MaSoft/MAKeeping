"""Manuales de dirección, gobernanza, recepción y personal."""
from gen_comun import AVISO_LEGAL, aviso, doc, ejemplo, flujo, lista, param, rasgos, tabla, tarjeta
from gen_manuales import ACCESO, APP, AUSENCIAS_PERSONAL, FICHAJE, PERFIL, REQ_MOVIL, REQ_NAVEGADOR

REQ = REQ_NAVEGADOR.replace("</table>", "  <tr>" + "".join(f"<td>{c}</td>" for c in REQ_MOVIL) + "</tr>\n</table>")

# ------------------------------------------------------------------ dirección
doc("manual_direccion_MAKeeping.html", "Manual de dirección", "Dirección",
    "Puesta en marcha y administración de tu empresa: hoteles y habitaciones, personal, ajustes, control horario y actividad.",
    [
        ("introduccion", "Introducción y propósito",
         "<p>La persona de <strong>dirección</strong> administra su empresa en MAKeeping: crea los hoteles y sus habitaciones, da de "
         "alta al personal con su puesto, fija los ajustes (reparto, cuadrante, control horario, datos legales) y consulta la "
         "actividad. Además puede hacer todo lo de la gobernanza (ver <code>manual_gobernanta_MAKeeping.html</code>).</p>\n", []),
        ("caracteristicas", "Qué puedes hacer", rasgos([
            ("&#127976;", "Hoteles", "Hoteles, plantas, secciones, tipos de habitación y habitaciones (alta en bloque)."),
            ("&#128101;", "Personal", "Alta con puesto, hotel, horas de contrato, sección habitual, fichaje y doble factor."),
            ("&#9881;", "Ajustes", "Minutos de referencia, tope, revisión, reglas del cuadrante, control horario y sesión."),
            ("&#9201;", "Control horario", "Fichajes del equipo, correcciones y acceso temporal para la Inspección de Trabajo."),
            ("&#128200;", "Carga de trabajo", "Informe trimestral para el Comité de Seguridad y Salud."),
            ("&#128220;", "Actividad", "Quién hizo qué, cuándo y desde qué IP."),
        ]), []),
        ("requisitos", "Requisitos", REQ, []),
        ("acceso", "Acceso y puesta en marcha", ACCESO + flujo(["Hotel", "Plantas y secciones", "Tipos", "Habitaciones", "Personal", "Ajustes", "Turnos y cuadrante"])
         + lista([
             "<strong>Hoteles y habitaciones › Nuevo hotel</strong> (si la empresa es un hotel, el primero ya está creado).",
             "En el hotel: plantas y secciones (con su orden), después <strong>Añadir habitaciones</strong>.",
             "<strong>Tipos de habitación</strong>: nombre, <em>factor</em> (multiplica los minutos de referencia: una suite con 1,5 "
             "cuenta un 50 % más) y camas.",
             "<strong>Personal › Dar de alta</strong> a cada persona y pásale su enlace de invitación.",
             "<strong>Ajustes</strong>: revisa minutos, tope y las reglas del cuadrante según tu convenio.",
             "La gobernanza configura turnos, cobertura y festivos y hace el primer cuadrante.",
         ], True), []),
        ("uso", "Uso", "", [
            ("hoteles", "Hoteles y habitaciones", lista([
                "<strong>Hoteles</strong>: nombre, dirección, número de habitaciones y estado (activo o no).",
                "En cada hotel: <strong>Datos del hotel</strong>, plantas y secciones, y la tabla de habitaciones (número, planta, "
                "sección, tipo, orden y activa). El <em>orden</em> es el recorrido dentro de la planta y lo usa el reparto.",
                "<strong>Añadir habitaciones</strong>: escribe números o rangos separados por comas (<code>101-120, 125</code>), "
                "su planta, sección y tipo. Los repetidos se ignoran.",
                "Una habitación desactivada no sale en el plano ni en el reparto; su historia se conserva.",
            ])),
            ("personal", "Personal", lista([
                "<strong>Dar de alta</strong>: nombre, correo, teléfono, <strong>puesto</strong>, hotel (o todos), horas semanales de "
                "contrato (las usa el cuadrante), sección habitual, <em>Ficha la jornada</em> y <em>Doble factor obligatorio</em>.",
                "Al darla de alta aparece su <strong>enlace de invitación</strong> (72 horas): <em>Copiar</em> y pásaselo.",
                "<strong>Editar</strong>: cambiar puesto, hotel, horas, sección, desactivar la cuenta, generar un enlace nuevo o "
                "<em>cerrar sus sesiones</em> (en todos sus dispositivos).",
                "Nadie puede crear un puesto superior al suyo: la gobernanta da de alta subgobernantas, camareras, valet, lencería y limpieza.",
            ])),
            ("ajustes", "Ajustes", "<p>Todos los valores se guardan por empresa con <strong>Guardar ajustes</strong>. Ver la referencia en el apartado 6.</p>\n"),
            ("jornada", "Control horario del equipo", lista([
                "<strong>Ahora</strong>: quién está trabajando, en pausa o fuera, desde qué hora y lo trabajado hoy.",
                "Jornadas de cada persona por fechas y <strong>Proponer una corrección</strong> (añadir o anular un fichaje, con motivo): "
                "la persona la acepta o la rechaza.",
                "<strong>Correcciones pendientes</strong> pedidas por el personal: <em>Aprobar</em> o <em>Rechazar</em>.",
                "<strong>Acceso para la Inspección</strong>: enlace de solo lectura al registro de un periodo (desde, hasta, para "
                "quién), válido 30 días.",
            ]) + aviso("info", "Art. 34.9 del Estatuto de los Trabajadores: registro diario con el inicio y el final de la jornada, "
                               "conservado cuatro años y a disposición de las personas trabajadoras, sus representantes y la Inspección.")),
            ("actividad", "Actividad", "<p>Registro de lo que se hace en la empresa: cuándo, quién, acción, detalle e IP. Solo lectura.</p>\n"),
            ("resto", "Lo demás", "<p>Dirección ve también Inicio, Habitaciones, Preparar, Recepción, Reparto, Revisión, Cuadrante, "
                                  "Ausencias, Vacaciones, Carga de trabajo, Incidencias y Objetos olvidados, como la gobernanza.</p>\n" + PERFIL),
        ]),
        ("parametros", "Referencia de ajustes", tabla(["Ajuste", "Por defecto", "Descripción"], [
            param("Minutos por tipo de servicio", "30/30/15/10/5/60", "Salida, salida con entrada, cliente, llegada, vacía y limpieza a fondo. Referencia para repartir; no es cronómetro ni cuota."),
            param("Minutos de habitaciones por jornada", "360", "Lo que cabe en una jornada sin contar office, carro ni descansos."),
            param("Tope de habitaciones por persona", "0", "0 = sin tope. Algunos convenios obligan a fijarlo."),
            param("Esperar a que recepción confirme la salida", "sí", "Una salida no se empieza hasta que recepción marca «Ha salido»."),
            param("Repasar una vacía cada (días)", "3", "Las vacías entran en el día cada N días."),
            param("Aviso de dejar correr el agua tras (días)", "5", "Prevención de legionela en habitaciones sin uso."),
            param("Revisiones al azar por camarera y día", "1", "Además de las salidas y las VIP."),
            param("Días de custodia de objetos olvidados", "90", "Pasados esos días, el objeto sale marcado para decidir qué se hace."),
            param("Listas de revisión", "salidas y clientes", "Lo que se comprueba al revisar; una línea por punto."),
            param("Horas mínimas entre jornadas", "12", "Art. 34.3 ET y art. 26.3 del convenio de Tenerife."),
            param("Días libres por semana · seguidos", "2 · sí", "Art. 26.5 del convenio de Tenerife (dos días consecutivos)."),
            param("Máximo de días seguidos trabajando", "0", "Opcional; no lo exige el ET ni ese convenio. Con 6 no se pueden rotar los fines de semana."),
            param("Días de antelación para publicarlo", "7", "Art. 22 del convenio de Tenerife: turnos expuestos con una semana de antelación."),
            param("Personas del mismo puesto de vacaciones a la vez", "0", "0 = sin límite; solo avisa al aprobar."),
            param("Motivos de permiso", "lista", "Los que el personal puede elegir al pedir un permiso."),
            param("Control horario · aviso de jornada abierta", "sí · 10 h", "Avisa si una jornada sigue abierta tras esas horas."),
            param("Cerrar la sesión tras (minutos sin uso)", "120", "0 = no se cierra por inactividad."),
            param("Hora oficial · Datos legales", "—", "Zona horaria («hoy»), razón social, NIF, domicilio, contacto y datos registrales para el aviso legal."),
        ]), []),
        ("ejemplos", "Ejemplos",
         ejemplo("Alta de una camarera", [
             ("Personal › Dar de alta", "Lucía Pérez · lucia@mihotel.es · Camarera/o de pisos"),
             ("Hotel · Horas semanales", "Hotel Sol · 40"),
             ("Sección habitual", "Planta 1 · ala A"),
             ("Ficha la jornada", "sí"),
             ("Enlace de invitación", "Copiar y enviárselo"),
         ])
         + ejemplo("Habitaciones de un hotel nuevo", [
             ("Plantas", "Planta 1 (orden 1), Planta 2 (orden 2)"),
             ("Añadir habitaciones", "101-120 · Planta 1 · Doble"),
             ("Añadir habitaciones", "201-218, 220 · Planta 2 · Doble"),
         ]), []),
        ("problemas", "Resolución de problemas", tabla(["Problema", "Causa", "Solución"], [
            ["Una persona no ve el reparto", "Su puesto no es de gobernanza.", "Cambia el puesto en Personal."],
            ["Nadie de pisos aparece en el cuadrante", "Faltan horas semanales o están desactivadas.", "Revisa Personal."],
            ["El reparto da demasiadas habitaciones a alguien", "Minutos de referencia o tope mal ajustados.", "Ajustes › Reparto."],
            ["El enlace de una persona caducó", "72 horas.", "Personal › Editar › enlace nuevo."],
        ]), []),
        ("legal", "Aviso legal", AVISO_LEGAL, []),
    ])

# ------------------------------------------------------------------ gobernanza
doc("manual_gobernanta_MAKeeping.html", "Manual de gobernanta y subgobernanta", "Gobernanza",
    "Organizar pisos: preparar el día, repartir, revisar, cuadrante con optimizador, ausencias, vacaciones e informe de carga.",
    [
        ("introduccion", "Introducción y propósito",
         "<p>Este manual es para la <strong>gobernanta</strong> y la <strong>subgobernanta</strong> (la dirección puede hacer lo mismo). "
         "Cubre el día de pisos —preparar, repartir, revisar— y el equipo: cuadrante mensual, ausencias, cambios de turno, "
         "vacaciones e informe de carga. La gobernanta además da de alta a su equipo y configura los hoteles.</p>\n", []),
        ("caracteristicas", "Qué puedes hacer", rasgos([
            ("&#9878;", "Reparto por carga", "Bloques seguidos por planta, con tope y la carga de cada persona a la vista."),
            ("&#9989;", "Revisión", "Salidas, VIP y una al azar por camarera; devolver para repasar con nota."),
            ("&#128467;", "Cuadrante", "Optimizar el descanso, comprobar la ley y la cobertura, publicar y cambiar con motivo."),
            ("&#128172;", "Ausencias", "Aprobar o rechazar viendo cómo queda la cobertura; cambios de turno comprobados."),
            ("&#127965;", "Vacaciones", "Plan del año con tramos, plazas y sorteo."),
            ("&#128200;", "Carga", "Informe trimestral para el Comité de Seguridad y Salud."),
        ]), []),
        ("requisitos", "Requisitos", REQ, []),
        ("acceso", "Acceso", ACCESO, []),
        ("dia", "El día de pisos", flujo(["Preparar el día", "Quién trabaja", "Repartir", "Mi hoja (camareras)", "Revisión", "Lista para vender"]), [
            ("inicio", "Inicio", "<p>Carga del equipo hoy, quién trabaja, próximas ausencias y solicitudes por resolver.</p>\n"),
            ("habitaciones", "Habitaciones", lista([
                "Plano por plantas con el estado de cada habitación (ocupada o vacía; sucia, limpia o revisada; bloqueada).",
                "Ficha de la habitación: últimos servicios, incidencias, <strong>Corregir el estado</strong> (ocupación y limpieza), "
                "<strong>Bloqueo</strong> (fuera de servicio o fuera de orden, con motivo) y <strong>notas fijas</strong> que ve siempre la camarera.",
            ])),
            ("preparar", "Preparar el día", "<p>Igual que recepción: ver <code>manual_recepcion_MAKeeping.html</code>. Las vacías entran "
                                           "solas cada N días y avisan de dejar correr el agua si llevan más de M sin uso.</p>\n"),
            ("reparto", "Reparto", lista([
                "<strong>Quién trabaja</strong>: sale del cuadrante publicado; puedes cambiarlo y, a quien tenga jornada reducida, "
                "ponerle sus minutos. <em>Guardar</em>.",
                "<strong>Repartir lo pendiente</strong>: asigna lo que falta por carga de referencia, en bloques seguidos por planta "
                "o sección y respetando el tope. <strong>Rehacer reparto</strong> vuelve a empezar.",
                "En la tabla puedes cambiar a quién va cada habitación y su prioridad (normal, preferente, urgente).",
                "<strong>Carga de cada persona</strong>: minutos de referencia asignados frente a su jornada.",
            ])),
            ("revision", "Revisión", lista([
                "<strong>Pendientes de revisar</strong>: salidas, VIP y una al azar por camarera, ya hechas.",
                "Al abrir una: la lista de revisión (salida o cliente). <strong>Correcta</strong> la deja revisada y lista para vender; "
                "<strong>Devolver para repasar</strong> (con nota) la vuelve a la hoja de la camarera.",
                "<strong>Revisadas este día</strong>: resultado, quién revisó y los fallos anotados.",
            ])),
            ("hoja", "Mi hoja", "<p>Si también haces habitaciones, tu hoja funciona como la de las camareras (ver <code>manual_personal_MAKeeping.html</code>).</p>\n"),
        ]),
        ("equipo", "El equipo", "", [
            ("configuracion", "Turnos, cobertura y festivos", lista([
                "<strong>Turnos</strong>: código, nombre, inicio, fin, <em>2.º tramo</em> (turno partido), color y activo. De partida: "
                "M Mañana 08:00–16:00, T Tarde 15:00–23:00 y N Noche 23:00–07:00.",
                "<strong>Cobertura mínima</strong>: cuántas personas de cada puesto hacen falta en cada turno.",
                "<strong>Festivos</strong>: <em>Añadir los nacionales de fecha fija</em> del año y, a mano, los autonómicos y locales.",
            ])),
            ("cuadrante", "Cuadrante del mes", lista([
                "Una fila por persona y una columna por día, con horas, libres, fines de semana y festivos del mes.",
                "Toca una casilla para poner un turno, un libre o una ausencia, o <em>Dejar sin asignar</em>.",
                "<strong>Optimizar</strong>: busca el reparto de turnos con el mayor descanso posible —fines de semana libres repartidos "
                "con justicia, libres juntos, deseos de librar, pocos cambios de turno— cumpliendo antes las reglas legales y después "
                "la cobertura. Con <em>Respetar lo que he puesto a mano</em> no toca tus casillas.",
                "<strong>Comprobación legal y de cobertura</strong>: descanso entre jornadas, libres por semana y seguidos, horas de "
                "contrato y faltas de personal. Si falta gente, sale como falta de personal, nunca como un cuadrante que incumple.",
                "<strong>Publicar</strong>: cada persona recibe un aviso y ya ve su mes. <strong>Imprimir</strong> lo saca en A4 apaisado "
                "para exponerlo (art. 22 del convenio de Tenerife: copia a la representación del personal).",
                "Cambiar un día ya publicado pide un <strong>motivo del cambio</strong>; queda comunicado por escrito y la persona recibe un aviso.",
            ])),
            ("ausencias", "Ausencias y cambios de turno", lista([
                "<strong>Por resolver</strong>: cada solicitud muestra cómo queda la cobertura esos días. <em>Aprobar</em> la pone en el "
                "cuadrante (la preferencia de librar solo se tiene en cuenta al optimizar); <em>Rechazar</em> con respuesta.",
                "Si se supera el máximo de personas del mismo puesto de vacaciones a la vez, avisa antes de aprobar.",
                "<strong>Cambios de turno</strong> aceptados por la compañera: <em>Aprobar</em> o <em>Denegar</em>. MAKeeping lo simula "
                "antes y no deja aprobar uno que deje a alguien sin su descanso legal.",
            ])),
            ("vacaciones", "Plan de vacaciones", flujo(["Crear el plan", "Tramos y plazas", "Abrir para que elijan", "Sortear", "Pasar al cuadrante"])
             + lista([
                 "<strong>Crear el plan</strong> del año y añadir sus <strong>tramos</strong> (nombre, días y plazas).",
                 "<strong>1. Abrir para que elijan</strong>: cada persona ordena sus preferencias.",
                 "<strong>2. Sortear</strong>: si un tramo tiene más peticiones que plazas, decide un sorteo; el orden queda guardado y a la vista.",
                 "<strong>3. Pasar al cuadrante</strong>: lo adjudicado entra como vacaciones.",
             ]) + aviso("info", "El convenio de hostelería de Santa Cruz de Tenerife (art. 27) prevé el calendario de vacaciones en "
                                "noviembre y diciembre, con cupos y sorteo cuando coinciden.")),
            ("carga", "Carga de trabajo", lista([
                "Solo dirección, gobernanta y la delegada o delegado de prevención. Por trimestre; <em>Imprimir</em>.",
                "<strong>Por persona</strong>: días, habitaciones, media y máximo por día, salidas, clientes, llegadas, carga media, "
                "días por encima de la jornada o del tope y veces que pidió más tiempo.",
                "<strong>Medición de tiempos</strong>: por tipo de servicio y de habitación, mediana y el 75 % frente a la referencia "
                "actual. Solo agregada y con 10 o más mediciones: nunca el tiempo de una persona concreta.",
             ]) + aviso("info", "Sirve para el análisis trimestral de la carga de las camareras de pisos que el convenio de Tenerife "
                                "encarga al Comité de Seguridad y Salud.")),
            ("resto", "Incidencias, objetos, fichaje y perfil", "<p>Como el resto del personal (ver <code>manual_personal_MAKeeping.html</code>); "
                                                            "la gobernanza ve todas las incidencias. La gobernanta gestiona además el control "
                                                            "horario del equipo (ver <code>manual_direccion_MAKeeping.html</code>).</p>\n"),
        ]),
        ("parametros", "Referencia de campos", tabla(["Campo", "Tipo", "Descripción"], [
            param("Turno · Código", "obligatorio", "Una o dos letras que salen en la casilla (M, T, N, P…)."),
            param("Inicio · Fin · 2.º tramo", "obligatorio", "Horas del turno; el 2.º tramo es para turnos partidos."),
            param("Cobertura mínima", "opcional", "Personas por puesto y turno; la usa el optimizador y la comprobación."),
            param("Motivo del cambio", "obligatorio en publicado", "Queda en «Cambios comunicados» de la persona."),
            param("Tramo de vacaciones · Plazas", "obligatorio", "Cuántas personas pueden disfrutar ese tramo."),
            param("Prioridad", "Normal", "Normal, Preferente o Urgente; el reparto y la hoja las ordenan."),
            param("Nota al devolver", "opcional", "Lo que hay que repasar; la ve la camarera."),
        ]), []),
        ("ejemplos", "Ejemplos",
         ejemplo("Mañana con una camarera menos", [
             ("Reparto › Quién trabaja", "Quitar a Ana (baja) · Guardar"),
             ("Repartir lo pendiente", "Las de Ana pasan a quien tiene menos carga"),
             ("Carga de cada persona", "Revisar que nadie supera su jornada"),
         ])
         + ejemplo("Cambiar un día publicado", [
             ("Cuadrante › casilla", "Elena, día 14: T → L"),
             ("Motivo del cambio", "Cambio pedido por la trabajadora"),
             ("Resultado", "Elena recibe el aviso; queda en sus Cambios comunicados"),
         ]), []),
        ("problemas", "Resolución de problemas", tabla(["Problema", "Causa", "Solución"], [
            ["El optimizador deja días sin cubrir", "No hay gente suficiente cumpliendo la ley.", "Es una falta de personal: refuerza o cambia la cobertura."],
            ["Todos libran el mismo día al cambiar de mes", "Lo puesto a mano en los días de contexto.", "Optimiza el mes completo o revisa lo puesto a mano."],
            ["No puedo aprobar un cambio de turno", "Dejaría a alguien sin descanso legal.", "Proponed otro día."],
            ["Una salida no se puede empezar", "Recepción aún no ha confirmado la salida.", "Recepción › Ha salido."],
        ]), []),
        ("legal", "Aviso legal", AVISO_LEGAL, []),
    ])

# ------------------------------------------------------------------ recepción
doc("manual_recepcion_MAKeeping.html", "Manual de recepción", "Recepción",
    "Preparar el día de pisos, confirmar salidas y entradas, prioridades y habitaciones listas para vender.",
    [
        ("introduccion", "Introducción y propósito",
         "<p><strong>Recepción</strong> trabaja dentro de MAKeeping: dice a pisos qué salidas y llegadas hay, confirma cuándo se va "
         "un cliente (para que la camarera pueda entrar), marca las prioridades y ve qué habitaciones están listas para vender.</p>\n", []),
        ("caracteristicas", "Qué puedes hacer", rasgos([
            ("&#128197;", "Preparar el día", "Escribir o importar salidas, llegadas con hora y VIP."),
            ("&#128682;", "Salidas", "«Ha salido»: desde ese momento la camarera puede empezar."),
            ("&#128273;", "Llegadas", "Hora, si está lista, prioridad y «Entra»."),
            ("&#9989;", "Listas para vender", "Vacías revisadas al momento."),
        ]), []),
        ("requisitos", "Requisitos", REQ, []),
        ("acceso", "Acceso", ACCESO, []),
        ("uso", "Uso", "", [
            ("preparar", "Preparar el día", lista([
                "<strong>Escribir salidas y llegadas</strong>: números separados por comas; en llegadas, la hora detrás "
                "(<code>102 12:30, 104</code>); y las VIP. <strong>Preparar el día</strong>.",
                "O <strong>Importar el listado de recepción</strong> (Excel .xlsx o CSV de tu programa de reservas), con la primera fila de títulos: "
                "<em>Habitación</em> y <em>Tipo</em> (salida, llegada, salida y llegada, cliente) y, si quieres, <em>Hora</em>, <em>VIP</em> "
                "y <em>Notas</em>. Avisa de las habitaciones que no existen en MAKeeping.",
                "Lo que no es salida ni llegada y está ocupado entra como <em>cliente</em> (repaso).",
            ])),
            ("recepcion", "Recepción", lista([
                "<strong>Salidas</strong>: habitación, estado y camarera. <em>Ha salido</em> cuando el cliente entrega la llave.",
                "<strong>Llegadas</strong>: hora, si está lista y prioridad. Sube la prioridad si el cliente llega antes. <em>Entra</em> "
                "cuando el cliente sube.",
                "<strong>Vacías listas para vender</strong>: limpias y revisadas.",
                "<strong>Salida o entrada no prevista</strong>: elige la habitación y <em>Ha salido</em> o <em>Entra un cliente</em>.",
            ])),
            ("habitaciones", "Habitaciones e incidencias", "<p>Recepción ve el plano de habitaciones y las incidencias dirigidas a recepción. "
                                                         "Puede abrir incidencias para otros departamentos y "
                                                         "registrar objetos olvidados.</p>\n"),
            ("resto", "Cuadrante, ausencias, fichaje y perfil", AUSENCIAS_PERSONAL + FICHAJE + PERFIL),
        ]),
        ("parametros", "Referencia de campos", tabla(["Campo", "Tipo", "Descripción"], [
            param("Salidas", "opcional", "Números separados por comas."),
            param("Llegadas", "opcional", "Número y, si se sabe, hora HH:MM."),
            param("VIP", "opcional", "Se revisan siempre y salen destacadas."),
            param("Archivo", "Excel o CSV", "Listado del programa de reservas; separador coma o punto y coma."),
        ]), []),
        ("ejemplos", "Ejemplos",
         ejemplo("Preparar el día a mano", [
             ("Salidas", "101, 102, 105, 203"),
             ("Llegadas", "102 12:30, 104, 207 15:00"),
             ("VIP", "104"),
             ("Preparar el día", "37 habitaciones para hoy"),
         ])
         + ejemplo("Cliente que llega antes", [
             ("Llegadas › 102", "Prioridad: Urgente"),
             ("Resultado", "Sale la primera en la hoja de la camarera"),
         ]), []),
        ("problemas", "Resolución de problemas", tabla(["Problema", "Causa", "Solución"], [
            ["La importación avisa de habitaciones que no existen", "Números distintos en MAKeeping.", "Dirección › Hoteles y habitaciones."],
            ["La camarera no puede empezar una salida", "Falta confirmar la salida.", "<em>Ha salido</em>."],
            ["Una habitación no está entre las listas", "No está revisada o está bloqueada.", "Consulta a la gobernanza."],
        ]), []),
        ("legal", "Aviso legal", AVISO_LEGAL, []),
    ])

# ------------------------------------------------------------------ personal
doc("manual_personal_MAKeeping.html", "Manual del personal", "Personal",
    "Camareras, valet, lencería, mantenimiento y limpieza: mi hoja, incidencias, objetos, cuadrante, ausencias, fichaje y aplicación móvil.",
    [
        ("introduccion", "Introducción y propósito",
         "<p>Este manual es para el personal: <strong>camareras y camareros de pisos</strong>, <strong>valet</strong>, "
         "<strong>lencería</strong>, <strong>mantenimiento</strong> y <strong>limpieza de zonas comunes</strong>. Explica la hoja "
         "de habitaciones, las incidencias, los objetos olvidados, tu cuadrante, cómo pedir días y cómo fichar, en la web y en la "
         "aplicación móvil.</p>\n"
         + aviso("success", "Los minutos de cada habitación son una referencia para repartir la carga de forma justa: no hay "
                            "cronómetro, no hay GPS y tú eliges el orden."), []),
        ("caracteristicas", "Qué puedes hacer", rasgos([
            ("&#128203;", "Mi hoja", "Tus habitaciones de hoy, en el orden que tú quieras."),
            ("&#9203;", "Más tiempo", "Si una habitación está peor de lo normal, lo dices y cuenta en tu carga."),
            ("&#128295;", "Incidencias", "Averías, faltas y encargos con foto."),
            ("&#128467;", "Mi cuadrante", "Tu mes publicado y los cambios comunicados."),
            ("&#127965;", "Pedir días", "Vacaciones, permisos, preferencias de librar y cambios con compañeras."),
            ("&#128241;", "Aplicación", "Funciona sin cobertura y envía después."),
        ]), []),
        ("requisitos", "Requisitos", REQ, []),
        ("acceso", "Acceso", ACCESO, []),
        ("uso", "Uso", "", [
            ("hoja", "Mi hoja (camareras)", lista([
                "Cada habitación muestra su tipo (salida, salida con entrada, cliente, llegada, vacía, a fondo), el estado, la prioridad, "
                "si es VIP, la hora de llegada del cliente y las notas de recepción o de la gobernanta.",
                "<strong>Empezar</strong> y <strong>Hecha</strong> (puedes dejar una nota para la gobernanta).",
                "Una salida con <em>El cliente aún no ha salido</em> espera a que recepción confirme la salida.",
                "<strong>Más opciones</strong>: <em>No molestar</em> (queda para más tarde), <em>Rechaza el servicio</em>, <em>No durmió</em> "
                "(avisa a recepción) y <strong>Necesita más tiempo</strong> (+10 a +60 minutos con el motivo: lo ve la gobernanta y "
                "sube tu carga del día).",
                "Si la gobernanta te la devuelve, sale como <em>A repasar</em> con su nota.",
            ])),
            ("incidencias", "Incidencias", lista([
                "<strong>Nueva incidencia</strong>: hotel, habitación o zona común (escribe el lugar), para quién (mantenimiento, valet, "
                "lencería, pisos o recepción), qué pasa, foto opcional, urgente.",
                "Camareras, gobernanza y mantenimiento pueden marcar <em>La habitación no se puede usar hasta arreglarlo</em> (fuera de orden).",
                "Valet, lencería, mantenimiento y recepción ven las de su departamento: <strong>Me encargo</strong>, <em>Qué se ha hecho</em> "
                "y <strong>Resuelta</strong>; <em>Reabrir</em> si vuelve a pasar.",
            ])),
            ("objetos", "Objetos olvidados", lista([
                "<strong>Registrar un objeto</strong>: hotel, habitación o zona común, qué es y dónde se guarda.",
                "Si es de valor (joyas, dinero, documentos) se entrega en el momento.",
                "Al cerrar: <em>Entregado</em> o <em>Desechado</em>. Los que superan los días de custodia (Ajustes) salen marcados para decidir qué se hace.",
            ])),
            ("cuadrante", "Mi cuadrante, ausencias y vacaciones", AUSENCIAS_PERSONAL),
            ("fichaje", "Control horario", FICHAJE),
            ("app", "Aplicación móvil", APP),
            ("perfil", "Mi perfil y avisos", PERFIL),
        ]),
        ("parametros", "Referencia de campos", tabla(["Campo", "Tipo", "Descripción"], [
            param("Nota al terminar", "opcional", "Para la gobernanta (hasta 500 caracteres)."),
            param("Más tiempo · Motivo", "obligatorio", "+10, +20, +30, +45 o +60 minutos y qué pasa (muy sucia, niños…)."),
            param("Incidencia · Para", "obligatorio", "Mantenimiento, valet, lencería, pisos o recepción."),
            param("Incidencia · Qué pasa", "obligatorio", "Al menos 3 caracteres."),
            param("Foto", "opcional", "Sin la ubicación del móvil."),
            param("Solicitud · Qué pides", "obligatorio", "Vacaciones, permiso (con motivo), preferencia de librar, baja médica o formación."),
            param("Cambio de turno · Día de vuelta", "opcional", "Si la compañera te devuelve el día."),
        ]), []),
        ("ejemplos", "Ejemplos",
         ejemplo("Habitación muy sucia", [
             ("Mi hoja › 106 › Más opciones", "Necesita más tiempo"),
             ("Minutos · Motivo", "+20 · Muchos restos de comida"),
             ("Resultado", "La gobernanta lo ve y cuenta en tu carga del día"),
         ])
         + ejemplo("Grifo que gotea, sin cobertura", [
             ("App › Incidencias › Nueva", "Habitación 409 · Para Mantenimiento"),
             ("Qué pasa · Foto", "Gotea el grifo del lavabo · foto"),
             ("Enviar", "Se guarda y se envía al volver la cobertura"),
         ])
         + ejemplo("Cambiar un día con una compañera", [
             ("Ausencias › Proponer un cambio", "Con Ana · día 14 · vuelta el 21"),
             ("Ana", "Acepto"),
             ("Gobernanza", "Aprueba (comprobado el descanso de las dos)"),
         ]), []),
        ("problemas", "Resolución de problemas", tabla(["Problema", "Causa", "Solución"], [
            ["No puedo empezar una salida", "Recepción aún no ha confirmado que el cliente se fue.", "Espera el aviso o habla con recepción."],
            ["No veo mi cuadrante", "Aún no está publicado.", "Se publica con antelación."],
            ["La aplicación dice que no llega al servidor", "Sin cobertura o dirección mal escrita.", "Lo hecho se envía solo; si es al vincular, revisa la dirección."],
            ["Me equivoqué al fichar", "—", "Control horario › Pedir una corrección."],
        ]), []),
        ("legal", "Aviso legal", AVISO_LEGAL, []),
    ])
