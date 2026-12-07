package es.masoft.makeeping

import es.masoft.makeeping.net.Api
import es.masoft.makeeping.net.ApiError
import es.masoft.makeeping.net.JSON
import es.masoft.makeeping.net.Parte
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneOffset

/**
 * Servidor falso para capturas y pruebas: datos realistas de un hotel (como la demo de la web).
 * [vacio]: listas vacías. [sinRed]: todo falla como sin cobertura. [rol]: camarera | mantenimiento…
 * Guarda lo que se le envía en [enviados] (ruta, clave de idempotencia).
 */
class FakeApi(var vacio: Boolean = false, var sinRed: Boolean = false, var rol: String = "camarera",
              /** Control horario: trabajando | en_pausa | fuera. [fichadoHoy] = false con «fuera»: sale la pregunta de fichar. */
              var jornada: String = "trabajando", var fichadoHoy: Boolean = true) : Api("https://pisos.prueba.es", "t") {
    val enviados = mutableListOf<Pair<String, String?>>()
    private val claves = mutableSetOf<String>()

    private fun iso(minutos: Long): String = OffsetDateTime.now(ZoneOffset.UTC).plusMinutes(minutos).toString()
    private fun dia(i: Long) = LocalDate.now().plusDays(i).toString()
    private val camarera get() = rol == "camarera"

    private fun semana(): String = (0L..6L).joinToString(",", "[", "]") { i ->
        when (i) {
            2L, 3L -> """{"fecha":"${dia(i)}","codigo":"L","texto":"Libre","tipo":"libre"}"""
            6L -> """{"fecha":"${dia(i)}","codigo":"","texto":"Sin publicar","tipo":""}"""
            else -> """{"fecha":"${dia(i)}","codigo":"M","texto":"Mañana","tipo":"turno","color":"azul","horas":"08:00–16:00"}"""
        }
    }

    override fun get(ruta: String): JsonElement {
        if (sinRed) throw ApiError(0, "Sin conexión con el servidor. Se enviará cuando vuelva la cobertura.")
        val r = ruta.substringBefore('?')
        val texto = when (r) {
            "/yo" -> """{"nombre":"${if (camarera) "Lucía Pérez" else "Antonio León"}","email":"lucia@demo.es","rol":"$rol",
                "puesto":"${if (camarera) "Camarera/o de pisos" else "Mantenimiento"}","empresa":{"nombre":"Hotel Demo","color":"#1a3a5c"},
                "hace_habitaciones":$camarera,"gestiona":false,"atiende":${if (camarera) "null" else "\"mantenimiento\""},
                "hoja":{"total":7,"hechas":2,"repasar":1,"urgentes":1},"semana":${semana()},
                "fichaje":{"aplica":true,"estado":"$jornada","nombre":"","desde":${if (jornada == "fuera") "null" else "\"${iso(-35)}\""},
                    "entrada":${if (jornada == "fuera") "null" else "\"${iso(-230)}\""},"trabajado_seg":${if (jornada == "fuera") 0 else 11400},"hoy_min":${if (fichadoHoy && jornada == "fuera") 470 else 190},
                    "fichado_hoy":$fichadoHoy,"dia":"${LocalDate.now()}"},"avisos_sin_leer":2}"""
            "/hoja" -> if (vacio) """{"fecha":"${dia(0)}","servicios":[]}""" else """{"fecha":"${dia(0)}","servicios":[
                {"id":"s1","habitacion":"102","habitacion_id":"h102","tipo":"salida_entrada","tipo_texto":"Salida con entrada","estado":"en_curso","estado_texto":"En curso","prioridad":2,"prioridad_texto":"Urgente","hora_llegada":"12:30"},
                {"id":"s2","habitacion":"107","habitacion_id":"h107","tipo":"cliente","tipo_texto":"Cliente (repaso)","estado":"repasar","estado_texto":"A repasar","es_cliente":true,"notas":"Cambio de sábanas hoy"},
                {"id":"s3","habitacion":"104","habitacion_id":"h104","tipo":"llegada","tipo_texto":"Llegada","estado":"pendiente","estado_texto":"Pendiente","vip":true,"notas":"Cuna para bebé"},
                {"id":"s4","habitacion":"105","habitacion_id":"h105","tipo":"salida","tipo_texto":"Salida","estado":"pendiente","estado_texto":"Pendiente","espera_salida":true},
                {"id":"s5","habitacion":"106","habitacion_id":"h106","tipo":"cliente","tipo_texto":"Cliente (repaso)","estado":"no_molestar","estado_texto":"No molestar","es_cliente":true,"minutos_extra":20,"motivo_extra":"Muchos restos de comida"},
                {"id":"s6","habitacion":"101","habitacion_id":"h101","tipo":"salida","tipo_texto":"Salida","estado":"revisada","estado_texto":"Revisada","terminado":true},
                {"id":"s7","habitacion":"103","habitacion_id":"h103","tipo":"cliente","tipo_texto":"Cliente (repaso)","estado":"hecha","estado_texto":"Hecha","terminado":true,"es_cliente":true}]}"""
            "/incidencias" -> if (vacio) """{"incidencias":[],"destinos":[],"puedo_bloquear":true}""" else """{"incidencias":[
                {"id":"i1","numero":1,"habitacion":"409","destino":"mantenimiento","destino_texto":"Mantenimiento","descripcion":"Fuga de agua debajo del lavabo","urgente":true,"bloquea":true,"estado":"abierta","estado_texto":"Abierta","creado":"${iso(-90)}","abrio":"Sofía Torres","con_foto":true,"puedo_atender":${!camarera}},
                {"id":"i2","numero":3,"lugar":"Office planta 2","destino":"lenceria","destino_texto":"Lencería","descripcion":"Faltan 10 toallas de baño","estado":"en_curso","estado_texto":"En curso","creado":"${iso(-200)}","abrio":"Lucía Pérez"},
                {"id":"i3","numero":2,"habitacion":"104","destino":"valet","destino_texto":"Valet de pisos","descripcion":"Subir una cuna","estado":"resuelta","estado_texto":"Resuelta","creado":"${iso(-400)}","abrio":"Javier Soto","nota_resolucion":"Cuna montada"}],
                "destinos":[{"clave":"mantenimiento","texto":"Mantenimiento"},{"clave":"valet","texto":"Valet de pisos"}],"puedo_bloquear":true}"""
            "/habitaciones" -> """{"hotel":"Hotel Demo","habitaciones":[{"id":"h101","numero":"101"},{"id":"h102","numero":"102"},{"id":"h103","numero":"103"},{"id":"h104","numero":"104"}]}"""
            "/cuadrante" -> {
                val hoy = LocalDate.now()
                val inicio = hoy.withDayOfMonth(1)
                val dias = (0 until hoy.lengthOfMonth()).joinToString(",", "[", "]") { i ->
                    val d = inicio.plusDays(i.toLong())
                    when {
                        d.dayOfWeek.value >= 6 -> """{"fecha":"$d","codigo":"L","texto":"Libre","tipo":"libre"}"""
                        d.dayOfMonth == 12 -> """{"fecha":"$d","codigo":"P","texto":"Permiso","tipo":"permiso","festivo":"Fiesta Nacional de España"}"""
                        else -> """{"fecha":"$d","codigo":"M","texto":"Mañana","tipo":"turno","color":"azul","horas":"08:00–16:00"}"""
                    }
                }
                """{"mes":"${inicio.toString().take(7)}","dias":$dias,"resumen":{"trabajados":21,"horas":168.0,"libres":8},
                "solicitudes":[{"id":"x1","tipo":"permiso","tipo_texto":"Permiso","motivo":"Traslado de domicilio","desde":"${dia(10)}","hasta":"${dia(10)}","estado":"aprobada","estado_texto":"Aprobada","respuesta":"Aprobado"},
                    {"id":"x2","tipo":"vacaciones","tipo_texto":"Vacaciones","desde":"${dia(20)}","hasta":"${dia(26)}","estado":"pendiente","estado_texto":"Pendiente"}],
                "tipos":[{"clave":"vacaciones","texto":"Vacaciones"},{"clave":"permiso","texto":"Permiso"},{"clave":"librar","texto":"Preferencia de librar"}],
                "motivos":["Matrimonio","Traslado de domicilio","Otro"]}"""
            }
            "/avisos" -> """{"avisos":[{"id":"a1","titulo":"Tienes habitaciones asignadas","texto":"7 habitaciones nuevas para hoy","urgente":false,"leido":false,"notificar":true}]}"""
            else -> throw ApiError(404, "No encontrado")
        }
        return JSON.parseToJsonElement(texto)
    }

    private fun enviar(ruta: String, clave: String?): JsonElement {
        if (sinRed) throw ApiError(0, "Sin conexión con el servidor. Se enviará cuando vuelva la cobertura.")
        if (clave != null && !claves.add(clave)) return JsonObject(emptyMap())  // idempotencia como el servidor
        enviados += ruta to clave
        return JsonObject(emptyMap())
    }

    override fun post(ruta: String, cuerpo: JsonObject?, clave: String?): JsonElement {
        if (ruta == "/sesion" || ruta == "/vincular") return JSON.parseToJsonElement("""{"token":"mk_ab12cd34_secreto","usuario":{"nombre":"Lucía Pérez","rol":"camarera"}}""")
        return enviar(ruta, clave)
    }

    override fun multipart(ruta: String, partes: List<Parte>, clave: String?): JsonElement = enviar(ruta, clave)

    override fun delete(ruta: String): JsonElement = JsonObject(emptyMap())
}
