package es.masoft.makeeping.data

import kotlinx.serialization.Serializable

/** Lo que devuelve la API (/api/v1). Campos opcionales con valor por defecto: el servidor puede añadir más sin romper. */

/** Control horario (registro de jornada). [estado]: fuera | trabajando | en_pausa. */
@Serializable
data class FichajeT(val aplica: Boolean = false, val estado: String = "fuera", val nombre: String = "", val desde: String? = null,
                    val entrada: String? = null, val trabajado_seg: Long = 0, val hoy_min: Int = 0, val fichado_hoy: Boolean = false,
                    val dia: String = "")

@Serializable
data class RespuestaFichaje(val ok: Boolean = true, val error: String = "", val fichaje: FichajeT? = null)

@Serializable
data class EmpresaYo(val nombre: String = "", val color: String = "#1a3a5c", val tipo: String = "hotel")

@Serializable
data class HojaResumen(val total: Int = 0, val hechas: Int = 0, val repasar: Int = 0, val urgentes: Int = 0)

/** Un día del cuadrante tal como lo ve la persona (solo lo publicado y sus ausencias). [tipo]: turno | libre | vacaciones… */
@Serializable
data class DiaT(val fecha: String, val codigo: String = "", val texto: String = "", val tipo: String = "", val color: String = "",
                val horas: String = "", val festivo: String? = null)

@Serializable
data class Yo(
    val nombre: String = "", val email: String = "", val rol: String = "", val puesto: String = "",
    val empresa: EmpresaYo = EmpresaYo(), val hace_habitaciones: Boolean = false, val gestiona: Boolean = false, val atiende: String? = null,
    val hoja: HojaResumen = HojaResumen(), val semana: List<DiaT> = emptyList(), val fichaje: FichajeT = FichajeT(), val avisos_sin_leer: Int = 0,
)

/** Una habitación de mi hoja de hoy. */
@Serializable
data class ServicioT(
    val id: String, val habitacion: String = "", val habitacion_id: String = "", val tipo: String = "", val tipo_texto: String = "",
    val estado: String = "pendiente", val estado_texto: String = "", val prioridad: Int = 0, val prioridad_texto: String = "", val vip: Boolean = false,
    val notas: String = "", val hora_llegada: String = "", val espera_salida: Boolean = false, val terminado: Boolean = false,
    val es_cliente: Boolean = false, val minutos_extra: Int = 0, val motivo_extra: String = "", val observaciones: String = "",
)

@Serializable
data class Hoja(val fecha: String = "", val servicios: List<ServicioT> = emptyList())

@Serializable
data class IncidenciaT(
    val id: String, val numero: Int = 0, val habitacion: String? = null, val lugar: String = "", val destino: String = "",
    val destino_texto: String = "", val descripcion: String = "", val urgente: Boolean = false, val bloquea: Boolean = false,
    val estado: String = "abierta", val estado_texto: String = "", val creado: String? = null, val abrio: String = "",
    val con_foto: Boolean = false, val nota_resolucion: String = "", val puedo_atender: Boolean = false,
) {
    val donde get() = habitacion?.let { "Habitación $it" } ?: lugar
}

@Serializable
data class Opcion(val clave: String, val texto: String)

@Serializable
data class ListaIncidencias(val incidencias: List<IncidenciaT> = emptyList(), val destinos: List<Opcion> = emptyList(), val puedo_bloquear: Boolean = false)

@Serializable
data class HabitacionT(val id: String, val numero: String)

@Serializable
data class ListaHabitaciones(val hotel: String = "", val habitaciones: List<HabitacionT> = emptyList())

@Serializable
data class SolicitudT(val id: String, val tipo: String = "", val tipo_texto: String = "", val motivo: String = "", val desde: String = "",
                      val hasta: String = "", val estado: String = "pendiente", val estado_texto: String = "", val respuesta: String = "")

@Serializable
data class ResumenMes(val trabajados: Int = 0, val horas: Double = 0.0, val libres: Int = 0)

@Serializable
data class Cuadrante(val mes: String = "", val dias: List<DiaT> = emptyList(), val resumen: ResumenMes = ResumenMes(),
                     val solicitudes: List<SolicitudT> = emptyList(), val tipos: List<Opcion> = emptyList(), val motivos: List<String> = emptyList())

@Serializable
data class AvisoT(val id: String, val titulo: String = "", val texto: String = "", val enlace: String = "", val urgente: Boolean = false,
                  val leido: Boolean = false, val fecha: String? = null, val notificar: Boolean = true)

@Serializable
data class ListaAvisos(val avisos: List<AvisoT> = emptyList())

@Serializable
data class RespuestaToken(val token: String, val usuario: UsuarioT)

@Serializable
data class UsuarioT(val nombre: String = "", val rol: String = "")

/** Contenido del QR de «Vincular un móvil» (web › Mi perfil). */
@Serializable
data class QrVinculo(val makeeping: Int = 0, val url: String = "", val codigo: String = "")

object Puestos {
    val NOMBRES = mapOf(
        "direccion" to "Dirección", "gobernanta" to "Gobernanta/e", "subgobernanta" to "Subgobernanta/e", "recepcion" to "Recepción",
        "mantenimiento" to "Mantenimiento", "camarera" to "Camarera/o de pisos", "valet" to "Valet de pisos", "lenceria" to "Lencería y lavandería",
        "limpieza" to "Limpieza de zonas comunes",
    )
}
