package es.masoft.makeeping.ui.hoy

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import es.masoft.makeeping.Graph
import es.masoft.makeeping.data.DiaT
import es.masoft.makeeping.data.Hecho
import es.masoft.makeeping.trabajos.Sincronizar
import es.masoft.makeeping.ui.Pestana
import es.masoft.makeeping.ui.SE_ENVIARA
import es.masoft.makeeping.ui.Tono
import es.masoft.makeeping.ui.accion
import es.masoft.makeeping.ui.colorTurno
import es.masoft.makeeping.ui.common.BarraMarca
import es.masoft.makeeping.ui.common.EstadoDeCarga
import es.masoft.makeeping.ui.common.FitText
import es.masoft.makeeping.ui.common.GroupHeader
import es.masoft.makeeping.ui.common.rememberCarga
import es.masoft.makeeping.ui.theme.themed
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.time.LocalDate

private val DIAS = listOf("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")

/** Mi día: fichar, mis habitaciones de hoy (cifras que llevan a la hoja) y mi semana del cuadrante. */
@Composable
fun HoyTab(g: Graph, nav: NavHostController, irA: (Pestana) -> Unit) {
    val scope = rememberCoroutineScope()
    val avisos = remember { SnackbarHostState() }
    val yo = rememberCarga("yo") { g.repo.yo() }
    var confirmarSalida by remember { mutableStateOf(false) }
    var preguntaCerrada by remember { mutableStateOf(false) }
    yo.datos?.fichaje?.let { f ->
        if (f.aplica && f.estado == "fuera" && !f.fichado_hoy && !preguntaCerrada && !yo.deCache && !PreguntaFichaje.omitida(g.ctx, f.dia))
            PreguntarFichar(yo.datos?.nombre.orEmpty(), onFichar = {
                preguntaCerrada = true
                scope.accion(avisos) { fichar(g, "entrada").also { yo.recargar() } }
            }, onAhoraNo = { preguntaCerrada = true; PreguntaFichaje.omitir(g.ctx, f.dia) })
    }
    if (confirmarSalida) ConfirmarSalida(onSi = {
        confirmarSalida = false
        scope.accion(avisos) { fichar(g, "salida").also { yo.recargar() } }
    }, onNo = { confirmarSalida = false })
    Scaffold(topBar = { BarraMarca("Hoy", yo.datos?.empresa?.nombre, onRecargar = { yo.recargar() }) }, snackbarHost = { SnackbarHost(avisos) }) { pad ->
        LazyColumn(Modifier.padding(pad).fillMaxSize()) {
            item { EstadoDeCarga(yo) }
            yo.datos?.let { y ->
                item {
                    FitText("Hola, ${y.nombre.substringBefore(' ')}", Modifier.padding(start = 16.dp, end = 16.dp, top = 14.dp),
                        style = MaterialTheme.typography.titleLarge, maxLines = 1)
                    FitText(y.puesto, Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
                }
                if (y.fichaje.aplica) item {
                    TarjetaJornada(y.fichaje, false) { a ->
                        if (a == "salida") confirmarSalida = true
                        else scope.accion(avisos) { fichar(g, a).also { yo.recargar() } }
                    }
                }
                y.semana.firstOrNull()?.let { hoy -> item { TarjetaTurno(hoy) } }
                if (y.hace_habitaciones) item {
                    GroupHeader("Mis habitaciones de hoy")
                    Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Cifra("Hechas", "${y.hoja.hechas}/${y.hoja.total}", null, Modifier.weight(1f)) { irA(Pestana.HOJA) }
                        Cifra("Repasar", y.hoja.repasar.toString(), if (y.hoja.repasar > 0) Tono.urgente else null, Modifier.weight(1f)) { irA(Pestana.HOJA) }
                        Cifra("Urgentes", y.hoja.urgentes.toString(), if (y.hoja.urgentes > 0) Tono.alta else null, Modifier.weight(1f)) { irA(Pestana.HOJA) }
                    }
                }
                if (y.semana.isNotEmpty()) item {
                    GroupHeader("Mi semana")
                    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        for (d in y.semana) DiaMini(d, Modifier.weight(1f))
                    }
                    FitText("«—» = aún sin publicar por gobernanza", Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

@Composable
private fun TarjetaTurno(d: DiaT) {
    val texto = when {
        d.tipo == "turno" -> "Hoy: ${d.texto} · ${d.horas}"
        d.tipo.isNotEmpty() -> "Hoy: ${d.texto}"
        else -> "Tu turno de hoy aún no está publicado"
    }
    Card(Modifier.fillMaxWidth().padding(start = 12.dp, end = 12.dp, top = 10.dp),
         colors = CardDefaults.cardColors(containerColor = themed(colorTurno(d.color, d.tipo)).copy(alpha = 0.12f))) {
        FitText(texto, Modifier.padding(14.dp), style = MaterialTheme.typography.titleSmall, color = themed(colorTurno(d.color, d.tipo)), maxLines = 1)
    }
}

@Composable
private fun Cifra(etiqueta: String, valor: String, color: Color?, modifier: Modifier, onClick: () -> Unit) {
    Card(modifier.clickable(onClick = onClick), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest),
         elevation = CardDefaults.cardElevation(1.dp)) {
        Column(Modifier.padding(12.dp)) {
            FitText(etiqueta, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
            FitText(valor, style = MaterialTheme.typography.titleLarge, color = color?.let { themed(it) } ?: MaterialTheme.colorScheme.onSurface, maxLines = 1)
        }
    }
}

@Composable
private fun DiaMini(d: DiaT, modifier: Modifier) {
    val fecha = runCatching { LocalDate.parse(d.fecha) }.getOrNull()
    val c = themed(colorTurno(d.color, d.tipo))
    val hoy = fecha == LocalDate.now()
    Column(modifier.clip(MaterialTheme.shapes.small).background(if (hoy) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerLow)
        .padding(vertical = 6.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        FitText(fecha?.let { DIAS[it.dayOfWeek.value - 1] }.orEmpty(), style = MaterialTheme.typography.labelSmall, maxLines = 1)
        FitText(fecha?.dayOfMonth?.toString().orEmpty(), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
        FitText(d.codigo.ifEmpty { "—" }, Modifier.padding(top = 2.dp), style = MaterialTheme.typography.titleSmall.copy(fontWeight = FontWeight.Bold),
            color = if (d.codigo.isEmpty()) MaterialTheme.colorScheme.outline else c, maxLines = 1, textAlign = TextAlign.Center)
    }
}

/** Fichar (entrada, pausa, reanudar, salida). Sin cobertura se guarda con su hora y se envía después. */
suspend fun fichar(g: Graph, accion: String): String? {
    val r = g.repo.accion("/fichaje", buildJsonObject { put("accion", accion); put("momento", g.repo.ahoraIso()) }, when (accion) {
        "entrada" -> "Fichar entrada"; "pausa" -> "Pausar fichaje"; "reanudar" -> "Reanudar jornada"; else -> "Fichar salida" })
    if (r == Hecho.Pendiente) { Sincronizar.enviarYa(g.ctx); return SE_ENVIARA }
    return when (accion) { "entrada" -> "Jornada iniciada"; "pausa" -> "Pausa iniciada: no cuenta como trabajo"; "reanudar" -> "Jornada reanudada"; else -> "Jornada finalizada" }
}
