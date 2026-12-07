package es.masoft.makeeping.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import es.masoft.makeeping.ui.common.FitText
import es.masoft.makeeping.ui.theme.themed
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/** Colores fijos (los mismos tonos que la web de MAKeeping). */
object Tono {
    val urgente = Color(0xFFDC2626)
    val alta = Color(0xFFEA580C)
    val media = Color(0xFF2563EB)
    val baja = Color(0xFF64748B)
    val ok = Color(0xFF16A34A)
    val aviso = Color(0xFFCA8A04)
    val gris = Color(0xFF94A3B8)
    val hoja = Color(0xFF2563EB)
    val incidencias = Color(0xFFEA580C)
    val cuadrante = Color(0xFF7C3AED)
    val cuenta = Color(0xFF1A3A5C)
    val pendientes = Color(0xFFCA8A04)
    val tema = Color(0xFF0D9488)
    val peligro = Color(0xFFDC2626)
    val cliente = Color(0xFFCA8A04)
}

/** Color de cada estado de una habitación (hoja) o de una incidencia. */
fun colorEstado(e: String) = when (e) {
    "pendiente", "abierta" -> Tono.gris
    "en_curso" -> Tono.alta
    "hecha" -> Tono.media
    "revisada", "resuelta", "aprobada" -> Tono.ok
    "repasar", "rechazada" -> Tono.urgente
    "no_molestar", "rechaza", "durmio_fuera" -> Color(0xFF7C3AED)
    else -> Tono.gris
}

/** Color del tipo de servicio (como las casillas de la web: salida roja, llegada verde, cliente amarillo). */
fun colorTipo(t: String) = when (t) {
    "salida", "salida_entrada" -> Tono.urgente
    "llegada" -> Tono.ok
    "cliente" -> Tono.cliente
    else -> Tono.gris
}

/** Color de un turno del cuadrante (los mismos nombres que la web). */
fun colorTurno(c: String, tipo: String): Color = when {
    tipo == "libre" -> Tono.ok
    tipo == "vacaciones" -> Color(0xFFCA8A04)
    tipo == "baja" -> Tono.urgente
    tipo in listOf("permiso", "formacion") -> Color(0xFF0369A1)
    tipo == "festivo" -> Color(0xFF7E22CE)
    c == "naranja" -> Color(0xFFC2410C)
    c == "morado" -> Color(0xFF6D28D9)
    c == "verde" -> Color(0xFF15803D)
    c == "rosa" -> Color(0xFFBE185D)
    c == "gris" -> Color(0xFF374151)
    tipo == "turno" -> Color(0xFF1D4ED8)
    else -> Tono.gris
}

/** Etiqueta pequeña de color (estado, prioridad). */
@Composable
fun Etiqueta(texto: String, color: Color) {
    val c = themed(color)
    Box(Modifier.clip(MaterialTheme.shapes.extraSmall).background(c.copy(alpha = 0.14f)).padding(horizontal = 8.dp, vertical = 2.dp)) {
        Text(texto, color = c, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

/** Estado vacío: icono y una línea (dentro de listas, sin scroll propio). */
@Composable
fun Vacio(icono: ImageVector, texto: String) {
    Column(Modifier.fillMaxWidth().padding(vertical = 48.dp, horizontal = 24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Icon(icono, null, Modifier.size(40.dp), tint = MaterialTheme.colorScheme.outline)
        FitText(texto, Modifier.padding(top = 10.dp), style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center)
    }
}

/** Fecha del servidor (ISO con zona) en la hora del móvil. */
fun local(iso: String?): LocalDateTime? = iso?.let { runCatching { OffsetDateTime.parse(it).atZoneSameInstant(ZoneId.systemDefault()).toLocalDateTime() }.getOrNull() }

private val FECHA = DateTimeFormatter.ofPattern("dd/MM/yyyy")
private val HORA = DateTimeFormatter.ofPattern("HH:mm")
fun fecha(d: LocalDateTime?) = d?.format(FECHA).orEmpty()
fun hora(d: LocalDateTime?) = d?.format(HORA).orEmpty()

/** «45 min», «1 h 05 min». */
fun duracion(min: Int): String = if (min < 60) "$min min" else if (min % 60 == 0) "${min / 60} h" else "%d h %02d min".format(min / 60, min % 60)

fun CoroutineScope.go(onError: (Throwable) -> Unit, block: suspend () -> Unit) = launch {
    try { block() } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Throwable) { onError(e) }
}

/** Acción con el aviso de abajo: el error se enseña en una línea y lo pendiente se anuncia («se enviará al volver…»). */
fun CoroutineScope.accion(aviso: androidx.compose.material3.SnackbarHostState, block: suspend () -> String?) = launch {
    val texto = try { block() } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Throwable) { e.message ?: "No se ha podido completar" }
    if (texto != null) aviso.showSnackbar(texto)
}

const val SE_ENVIARA = "Sin conexión: se enviará al volver la cobertura"
