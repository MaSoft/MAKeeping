"""Genera los manuales de MAKeeping por perfil (estándar manual.html)."""
from gen_comun import AVISO_LEGAL, aviso, doc, ejemplo, flujo, lista, param, rasgos, tabla, tarjeta

REQ_NAVEGADOR = tabla(["Elemento", "Necesario", "Notas"], [
    ["Navegador", "Chrome, Edge, Firefox o Safari actuales", "En el ordenador, la tableta o el móvil."],
    ["Dirección", "La de tu empresa (p. ej. <code>https://pisos.mihotel.es</code>)", "Te la da quien te invita."],
    ["Cuenta", "Correo y contraseña de 12 caracteres o más", "La pones tú con el enlace de invitación."],
    ["Doble factor", "Aplicación de autenticación (opcional u obligatoria)", "Si tu empresa lo exige para tu cuenta, lo pide al entrar."],
])
REQ_MOVIL = ["Aplicación móvil", "Android 8.0 o posterior", "Se descarga desde <em>Mi perfil</em> y se vincula con un código QR."]

ACCESO = (flujo(["Enlace de invitación", "Contraseña", "Protección de datos", "Inicio"])
          + lista([
              "Abre el <strong>enlace de invitación</strong> que te han pasado (caduca a las 72 horas).",
              "Escribe tu contraseña dos veces (12 caracteres o más, sin tu nombre ni tu correo).",
              "Marca <em>He leído la información sobre protección de datos</em> y pulsa <strong>Guardar y entrar</strong>.",
              "Las siguientes veces: la dirección de tu empresa, <strong>Iniciar sesión</strong> con tu correo y contraseña.",
          ], True)
          + aviso("info", "Si tu cuenta tiene el <strong>doble factor</strong> obligatorio, después de la contraseña te pide el código de "
                          "6 cifras de tu aplicación de autenticación. Se activa en <em>Mi perfil › Verificación en dos pasos</em>."))

PERFIL = lista([
    "<strong>Mi perfil</strong>: cambiar la contraseña, activar o desactivar la verificación en dos pasos y generar códigos de recuperación.",
    "<strong>Aplicación móvil</strong>: descarga de la APK, <em>Vincular un móvil con QR</em> y lista de móviles vinculados (botón <em>Desvincular</em>).",
    "<strong>Avisos</strong> (campana de la barra superior): cuadrante publicado, cambios en un día ya publicado, respuestas a tus "
    "solicitudes, cambios de turno… <em>Marcar todos como leídos</em>.",
])

FICHAJE = (lista([
    "Si tu cuenta <em>ficha la jornada</em>, al entrar te pregunta si quieres <strong>Fichar entrada</strong> (o <em>Ahora no</em>).",
    "En la barra superior verás el tiempo trabajado de hoy. En <strong>Control horario</strong>: <em>Fichar entrada</em>, "
    "<em>Pausar fichaje</em>, <em>Reanudar</em> y <em>Finalizar jornada</em>, con tus jornadas (entrada, pausas, salida, trabajado).",
    "Si te olvidaste de fichar o fichaste por error: <strong>Pedir una corrección</strong> (qué pasó, fecha y hora, motivo). "
    "La aprueba o rechaza la dirección, la gobernanta o administración de personal. Si te la proponen a ti, la aceptas o rechazas.",
])
           + aviso("info", "El registro de jornada es obligatorio (art. 34.9 del Estatuto de los Trabajadores) y no se puede borrar "
                           "ni modificar: las correcciones quedan anotadas aparte con su motivo. Se conserva cuatro años."))

APP = (lista([
    "En la web: <em>Mi perfil › Aplicación móvil</em>, descarga la APK e instálala.",
    "En la web: <strong>Vincular un móvil con QR</strong> (el código vale 10 minutos y una sola vez). En la aplicación: "
    "<em>Vincular con QR</em> y apunta a la pantalla. También se puede <em>Entrar con correo</em> escribiendo la dirección de la empresa.",
    "Pestañas: <strong>Hoy</strong> (fichar, tu turno de hoy, tu semana), <strong>Mi hoja</strong> (solo quien hace habitaciones y "
    "gobernanza), <strong>Incidencias</strong> (con foto), <strong>Cuadrante</strong> (tu mes y tus solicitudes, botón <em>Pedir</em>) y "
    "<strong>Ajustes</strong>.",
    "Sin cobertura: lo que haces (habitación hecha, incidencia con foto, fichaje, una petición) se guarda con su hora y se envía "
    "solo al volver la conexión. En <em>Ajustes › Pendiente de enviar</em> ves lo que falta.",
    "Las fotos se envían sin la ubicación del móvil. La aplicación no usa el GPS.",
], True)
       + aviso("warning", "La aplicación solo se conecta a direcciones <code>https://</code> con certificado válido."))

AUSENCIAS_PERSONAL = lista([
    "<strong>Mi cuadrante</strong>: tu mes con cada turno (código, nombre y horas), libres, festivos y ausencias; arriba, días de "
    "trabajo, horas y libres. Solo ves lo que la gobernanza ha <em>publicado</em>. <em>Imprimir</em> lo saca en A4.",
    "<strong>Cambios comunicados</strong>: si cambian un día ya publicado, aparece con lo de antes, lo de después y el motivo, y te llega un aviso.",
    "<strong>Ausencias › Nueva solicitud</strong>: <em>Vacaciones</em>, <em>Permiso</em> (con su motivo), <em>Preferencia de librar</em> "
    "(un deseo que el optimizador intenta respetar), <em>Baja médica</em> o <em>Formación</em>; desde y hasta. Puedes <em>Anular</em> "
    "una pendiente.",
    "<strong>Cambios de turno con compañeras</strong>: <em>Proponer un cambio</em> (con quién, el día y, si quieres, el día de vuelta). "
    "Tu compañera pulsa <em>Acepto</em> o <em>No puedo</em>; después lo aprueba la gobernanza. Antes de aprobarlo, MAKeeping comprueba "
    "que nadie se queda sin su descanso legal.",
    "<strong>Vacaciones</strong>: cuando la gobernanza abre el plan del año, eliges tus tramos por orden de preferencia y pulsas "
    "<em>Guardar mis preferencias</em>. Si hay más peticiones que plazas, se sortea y el orden del sorteo queda a la vista.",
])

# ------------------------------------------------------------------ manual general
doc("manual_MAKeeping.html", "Manual de MAKeeping", "Manual general",
    "Gestión del departamento de pisos para hoteles y empresas de limpieza: habitaciones, reparto, revisión, incidencias, "
    "cuadrante con optimizador de descansos, ausencias, vacaciones, fichaje y aplicación móvil.",
    [
        ("introduccion", "Introducción y propósito",
         "<p><strong>MAKeeping</strong> es un programa de gestión de <em>housekeeping</em> (departamento de pisos) para hoteles con "
         "plantilla propia y para empresas externas de limpieza. Organiza el día de pisos —qué habitaciones hay que hacer, quién las "
         "hace, cuáles están listas para vender— y el equipo: el cuadrante mensual de turnos, las ausencias, las vacaciones y el "
         "control horario.</p>\n"
         "<p>Funciona en el navegador y con una aplicación Android para el personal. Es <strong>multiempresa</strong>: una instalación "
         "atiende a varios hoteles y empresas, cada una con sus datos separados.</p>\n"
         "<p>Está pensado a partir de las quejas habituales con otros programas del sector: aquí los minutos por habitación son "
         "solo una referencia para repartir la carga (nunca un cronómetro), el reparto se hace en bloques seguidos por planta, la "
         "camarera elige el orden, puede pedir más tiempo cuando una habitación está peor de lo normal, no hay GPS y las fotos se "
         "envían sin ubicación.</p>\n"
         + aviso("info", "Este es el manual general. El uso diario de cada puesto está en su manual: "
                         "<code>manual_superadmin_MAKeeping.html</code>, <code>manual_direccion_MAKeeping.html</code>, "
                         "<code>manual_gobernanta_MAKeeping.html</code>, <code>manual_recepcion_MAKeeping.html</code> y "
                         "<code>manual_personal_MAKeeping.html</code>. La instalación, en <code>INSTALL\\GUIA_INSTALACION_MAKeeping.html</code>."), []),
        ("caracteristicas", "Características principales", rasgos([
            ("&#128719;", "Habitaciones", "Plano por plantas con el estado de cada una: ocupada o vacía, sucia, limpia o revisada, bloqueada."),
            ("&#128197;", "Preparar el día", "Salidas, llegadas con hora y VIP escritas a mano o importadas del listado de recepción (Excel o CSV)."),
            ("&#9878;", "Reparto equilibrado", "Por carga de referencia, en bloques seguidos por planta o sección y con tope opcional de habitaciones."),
            ("&#9989;", "Revisión", "Salidas, VIP y una al azar por camarera; lista de revisión configurable; devolver para repasar."),
            ("&#128295;", "Incidencias", "Para mantenimiento, valet, lencería, pisos o recepción, con foto y opción de dejar la habitación fuera de orden."),
            ("&#128188;", "Objetos olvidados", "Registro con lugar de custodia, objetos de valor y cierre como entregado o desechado."),
            ("&#128467;", "Cuadrante mensual", "Del equipo y de cada persona, con optimizador de descansos, comprobación legal y publicación."),
            ("&#127965;", "Ausencias y vacaciones", "Solicitudes, cambios de turno entre compañeras y plan de vacaciones con plazas y sorteo."),
            ("&#9201;", "Control horario", "Fichaje inalterable (art. 34.9 ET), correcciones con motivo y acceso temporal para la Inspección."),
            ("&#128200;", "Carga de trabajo", "Informe trimestral por persona y medición agregada de tiempos para el Comité de Seguridad y Salud."),
            ("&#128241;", "Aplicación móvil", "Hoy, mi hoja, incidencias con foto y cuadrante; funciona sin cobertura y envía después."),
            ("&#128274;", "Seguridad", "Datos de cada empresa separados en la base de datos, doble factor, sesiones caducadas y registro de actividad."),
        ]), []),
        ("requisitos", "Requisitos del sistema", tabla(["Elemento", "Necesario", "Notas"], [
            ["Servidor", "Linux x86_64 o Windows 10/11/Server con WSL2; 2 GB de memoria (4 recomendados), 20 GB de disco",
             "Se instala con el paquete de <code>INSTALL</code>, también sin internet."],
            ["Dominio", "El de la plataforma y el de cada empresa", "Lo más cómodo: subdominios de la plataforma con DNS comodín."],
            ["Navegador", "Chrome, Edge, Firefox o Safari actuales", "Ordenador, tableta o móvil."],
            REQ_MOVIL,
        ]), []),
        ("instalacion", "Instalación y lanzamiento",
         "<p>MAKeeping se instala con el paquete de la carpeta <code>INSTALL</code>, que pregunta todo lo necesario (cómo se llega, "
         "dominio, certificado, superadministrador) y deja el servicio en marcha. Todo el detalle está en "
         "<code>GUIA_INSTALACION_MAKeeping.html</code>.</p>\n"
         + flujo(["Instalar el paquete", "Superadministrador", "Nueva empresa", "Dirección", "Hoteles y personal", "Día a día"])
         + lista([
             "<strong>Superadministrador</strong>: entra en <code>https://DOMINIO/plataforma/login</code> y da de alta cada empresa "
             "(ver <code>manual_superadmin_MAKeeping.html</code>).",
             "<strong>Dirección</strong>: con su enlace de invitación entra, crea hoteles, plantas, secciones y habitaciones, da de alta "
             "al personal y revisa los ajustes (ver <code>manual_direccion_MAKeeping.html</code>).",
             "<strong>Gobernanza</strong>: configura turnos y cobertura, hace el cuadrante y organiza cada día.",
         ], True), []),
        ("interfaz", "Descripción de la interfaz",
         "<p>Barra superior con el nombre de la empresa, el fichaje de hoy, la campana de avisos y tu nombre (Mi perfil, salir). "
         "A la izquierda, el menú: cada puesto ve solo lo suyo.</p>\n"
         + tabla(["Apartado", "Qué hay", "Lo ven"], [
             ["Inicio", "Resumen de tu puesto: carga del equipo hoy, quién trabaja, próximas ausencias, tu semana, tus solicitudes, lo de tu departamento.", "Todos"],
             ["Habitaciones", "Plano por plantas y ficha de cada habitación.", "Gobernanza, recepción y mantenimiento"],
             ["Preparar el día · Recepción", "Salidas, llegadas y VIP; confirmar salidas y entradas; vacías listas para vender.", "Gobernanza y recepción"],
             ["Reparto · Revisión", "Quién trabaja, reparto por carga y revisión de habitaciones hechas.", "Gobernanza"],
             ["Mi hoja", "Las habitaciones de hoy de cada persona.", "Camareras y gobernanza"],
             ["Cuadrante", "Cuadrante del equipo, optimizar, comprobar, publicar; turnos, cobertura y festivos.", "Gobernanza"],
             ["Mi cuadrante · Ausencias · Vacaciones", "Tu mes, tus solicitudes, cambios de turno y plan de vacaciones.", "Todos"],
             ["Carga de trabajo", "Informe por persona y medición agregada de tiempos.", "Dirección, gobernanta y prevención"],
             ["Incidencias · Objetos olvidados", "Averías, faltas y encargos; objetos encontrados.", "Todos"],
             ["Control horario", "Fichaje propio; el del equipo y las correcciones para quien lo gestiona.", "Quien ficha; dirección, gobernanta y administración"],
             ["Administración", "Personal y hoteles (dirección y gobernanta); ajustes y actividad (dirección).", "Dirección y gobernanta"],
         ]), []),
        ("parametros", "Referencia de puestos y ajustes",
         "<p>Cada persona tiene un <strong>puesto</strong>, que decide lo que ve y puede hacer (se comprueba siempre en el servidor).</p>\n"
         + tabla(["Puesto", "Qué hace en MAKeeping"], [
             ['<span class="param-name">Dirección</span>', "Todo lo de su empresa: administración, ajustes, actividad, cuadrante, informes."],
             ['<span class="param-name">Gobernanta/e</span>', "Organiza pisos: preparar, repartir, revisar, cuadrante, ausencias, vacaciones; da de alta a su equipo."],
             ['<span class="param-name">Subgobernanta/e</span>', "Como la gobernanta en el día a día y el cuadrante, sin administración."],
             ['<span class="param-name">Recepción</span>', "Preparar el día, confirmar salidas y entradas, prioridades, vacías listas para vender."],
             ['<span class="param-name">Camarera/o de pisos</span>', "Su hoja de habitaciones, incidencias, su cuadrante y solicitudes."],
             ['<span class="param-name">Valet · Lencería · Mantenimiento</span>', "Atienden las incidencias de su departamento."],
             ['<span class="param-name">Limpieza de zonas comunes</span>', "Incidencias, su cuadrante y solicitudes."],
             ['<span class="param-name">Administración de personal</span>', "Control horario de todo el equipo (correcciones, Inspección). Sin aplicación móvil."],
             ['<span class="param-name">Delegada/o de prevención</span>', "Solo consulta el informe de carga de trabajo. Sin aplicación móvil."],
         ])
         + "<p>Los <strong>ajustes</strong> de la empresa (minutos de referencia, tope de habitaciones, reglas del cuadrante, control "
           "horario) se describen en <code>manual_direccion_MAKeeping.html</code>.</p>\n", []),
        ("ejemplos", "Ejemplos de uso",
         ejemplo("Un día de pisos", [
             ("Recepción · Preparar el día", "Salidas 101, 105; llegadas 104 15:00; VIP 104"),
             ("Gobernanta · Reparto", "Quién trabaja: Lucía, Ana · Repartir lo pendiente"),
             ("Camarera · Mi hoja", "101 Empezar · Hecha"),
             ("Recepción · Recepción", "105 Ha salido (la camarera ya puede entrar)"),
             ("Gobernanta · Revisión", "101 Correcta → revisada, lista para vender"),
         ], "del listado de recepción a la habitación revisada")
         + ejemplo("Cuadrante del mes", [
             ("Cuadrante", "Optimizar · Respetar lo que he puesto a mano"),
             ("Comprobación legal y de cobertura", "Sin avisos"),
             ("Publicar", "Cada persona recibe el aviso y ve su mes"),
         ]), []),
        ("problemas", "Resolución de problemas", tabla(["Problema", "Causa", "Solución"], [
            ["No puedo entrar", "Contraseña o correo erróneos, o cuenta desactivada.", "Pide a dirección o a tu gobernanta un enlace nuevo (Personal › Editar)."],
            ["El enlace de invitación no vale", "Han pasado más de 72 horas o ya se usó.", "Pide uno nuevo."],
            ["No veo un apartado del menú", "Tu puesto no lo tiene.", "Consulta la tabla de puestos; el puesto lo cambia dirección."],
            ["No veo mi cuadrante", "Aún no se ha publicado.", "La gobernanza lo publica con antelación (ajuste <em>Días de antelación</em>)."],
            ["La aplicación no conecta", "Dirección sin https o certificado no válido; o sin cobertura.", "Vincula de nuevo con el QR; lo pendiente se envía al volver la cobertura."],
        ]), []),
        ("legal", "Aviso legal", AVISO_LEGAL, []),
    ])

# ------------------------------------------------------------------ superadministrador
doc("manual_superadmin_MAKeeping.html", "Manual del superadministrador", "Superadministrador",
    "La plataforma: alta de empresas, dominios y enlaces de invitación.",
    [
        ("introduccion", "Introducción y propósito",
         "<p>El <strong>superadministrador</strong> gestiona la plataforma de una instalación de MAKeeping: da de alta las empresas "
         "(hoteles y empresas de limpieza), sus dominios y la persona de dirección de cada una. No ve los datos de pisos de ninguna "
         "empresa. La plataforma solo responde en su propio dominio, nunca en el de una empresa.</p>\n", []),
        ("caracteristicas", "Qué puedes hacer", rasgos([
            ("&#127970;", "Empresas", "Alta con tipo (hotel o externa), zona horaria y persona de dirección."),
            ("&#127760;", "Dominios", "Varios por empresa; verificación con un registro TXT o al momento si es subdominio de la plataforma."),
            ("&#128279;", "Invitación", "Enlace de 72 horas para la persona de dirección."),
            ("&#9208;", "Activar o desactivar", "Una empresa desactivada no puede entrar; sus datos se conservan."),
        ]), []),
        ("requisitos", "Requisitos", tabla(["Elemento", "Necesario", "Notas"], [
            ["Cuenta", "La crea el instalador (último paso) o <code>makeeping.sh superadmin</code>", "Correo, nombre y contraseña de 12 o más caracteres."],
            ["Doble factor", "Obligatorio", "La clave se muestra al crear la cuenta: añádela a tu aplicación de autenticación."],
            ["Dirección", "<code>https://DOMINIO-DE-LA-PLATAFORMA/plataforma/login</code>", ""],
        ]), []),
        ("acceso", "Acceso", lista([
            "Entra en <code>https://DOMINIO/plataforma/login</code> con correo, contraseña y <strong>código del doble factor</strong>.",
            "Si pierdes la contraseña o la clave del doble factor: en el servidor, <code>sudo /opt/makeeping/makeeping.sh superadmin</code> "
            "con el mismo correo y responde «s» (contraseña y doble factor nuevos).",
        ], True), []),
        ("uso", "Uso de la plataforma", "", [
            ("panel", "Empresas", "<p>Lista de empresas con su tipo, sus dominios (verde: verificado; ámbar: sin verificar), estado y fecha de alta.</p>\n"),
            ("alta", "Nueva empresa", lista([
                "<strong>Nombre</strong> e <strong>identificador</strong> (minúsculas y guiones, único).",
                "<strong>Tipo</strong>: hotel (se crea su primer hotel con el mismo nombre) o empresa externa de limpieza.",
                "<strong>Hora oficial</strong>: Península y Baleares, o Canarias. Decide qué es «hoy» para esa empresa.",
                "<strong>Dominio</strong> de acceso y <strong>persona de dirección</strong> (nombre y correo).",
                "Al pulsar <strong>Crear</strong> aparece el <strong>enlace de invitación</strong>: <em>Copiar</em> y pásaselo. MAKeeping no envía correos.",
            ], True)),
            ("dominios", "Dominios y verificación", lista([
                "En la ficha de la empresa: <em>Añadir dominio</em>.",
                "Un <strong>subdominio de la plataforma</strong> (p. ej. <code>hotelsol.pisos.miempresa.es</code>) queda verificado al momento: "
                "el DNS es de quien instaló MAKeeping.",
                "Cualquier otro dominio muestra el <strong>registro TXT</strong> (nombre <code>_makeeping.dominio</code> y su valor) que la "
                "empresa debe crear en su DNS; después, <strong>Comprobar</strong>.",
                "Solo una empresa puede tener verificado un dominio. Sin verificar, la empresa no puede entrar por él ni tendrá certificado.",
            ])),
            ("activa", "Activar y desactivar", "<p>En la ficha de la empresa. Desactivarla impide el acceso a todo su personal; no borra nada.</p>\n"),
        ]),
        ("parametros", "Referencia de campos", tabla(["Campo", "Tipo", "Descripción"], [
            param("Nombre", "obligatorio", "Nombre comercial (2 a 160 caracteres)."),
            param("Identificador", "obligatorio", "Minúsculas, números y guiones; único en la plataforma."),
            param("Tipo", "obligatorio", "Hotel o empresa externa."),
            param("Hora oficial", "Península", "Península y Baleares (Europe/Madrid) o Canarias (Atlantic/Canary)."),
            param("Dominio", "obligatorio", "Dirección por la que entra su personal."),
            param("Persona de dirección · Su correo", "obligatorio", "Recibe el enlace de invitación (72 horas)."),
        ]), []),
        ("ejemplos", "Ejemplos",
         ejemplo("Hotel en la misma instalación, sin DNS propio", [
             ("Nueva empresa", "Hotel Sol · hotel-sol · Hotel · Canarias"),
             ("Dominio", "hotelsol.pisos.miempresa.es (verificado al momento)"),
             ("Persona de dirección", "Marta Díaz · direccion@hotelsol.es"),
             ("Enlace de invitación", "Copiar y enviárselo"),
         ])
         + ejemplo("Empresa con su propio dominio", [
             ("Añadir dominio", "pisos.limpiezasteide.es"),
             ("Su DNS", "TXT _makeeping.pisos.limpiezasteide.es = makeeping-verificacion=…"),
             ("Su DNS", "CNAME pisos.limpiezasteide.es → dominio de la plataforma"),
             ("Comprobar", "Verificado"),
         ]), []),
        ("problemas", "Resolución de problemas", tabla(["Problema", "Causa", "Solución"], [
            ["«Ese dominio ya es de otra empresa»", "Otra empresa lo tiene verificado.", "Usa otro dominio."],
            ["Comprobar dice que no existe el registro", "El TXT aún no está o no se ha propagado.", "Revisa el nombre y el valor; vuelve a probar en unos minutos."],
            ["El enlace de invitación no abre", "El dominio no apunta al servidor, no está verificado o caducó.", "Revisa DNS y verificación; la dirección puede generar otro desde Personal."],
            ["Perdí el doble factor", "—", "<code>makeeping.sh superadmin</code> con el mismo correo."],
        ]), []),
        ("legal", "Aviso legal", AVISO_LEGAL, []),
    ])
