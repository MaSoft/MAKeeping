package es.masoft.makeeping.ui.hoja

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.outlined.Build
import androidx.compose.material.icons.outlined.CleaningServices
import androidx.compose.material.icons.outlined.DoNotDisturbOn
import androidx.compose.material.icons.outlined.HourglassTop
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.NightsStay
import androidx.compose.material.icons.outlined.TimerOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import es.masoft.makeeping.Graph
import es.masoft.makeeping.data.Hecho
import es.masoft.makeeping.data.ServicioT
import es.masoft.makeeping.trabajos.Sincronizar
import es.masoft.makeeping.ui.Etiqueta
import es.masoft.makeeping.ui.Rutas
import es.masoft.makeeping.ui.SE_ENVIARA
import es.masoft.makeeping.ui.Tono
import es.masoft.makeeping.ui.Vacio
import es.masoft.makeeping.ui.accion
import es.masoft.makeeping.ui.colorEstado
import es.masoft.makeeping.ui.colorTipo
import es.masoft.makeeping.ui.common.BarraMarca
import es.masoft.makeeping.ui.common.EstadoDeCarga
import es.masoft.makeeping.ui.common.FitText
import es.masoft.makeeping.ui.common.FormSheet
import es.masoft.makeeping.ui.common.NavLine
import es.masoft.makeeping.ui.common.Segmented
import es.masoft.makeeping.ui.common.rememberCarga
import es.masoft.makeeping.ui.theme.themed
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Mi hoja de hoy, como en la web: la camarera elige el orden; las urgentes y las que hay que repasar salen arriba.
 * Sin cobertura, cada acción se guarda con su hora y se envía después (las habitaciones se ven igual).
 */
@Composable
fun HojaTab(g: Graph, nav: NavHostController) {
    val scope = rememberCoroutineScope()
    val aviso = remember { SnackbarHostState() }
    val hoja = rememberCarga("hoja") { g.repo.hoja() }
    var mas by remember { mutableStateOf<ServicioT?>(null) }
    var terminar by remember { mutableStateOf<ServicioT?>(null) }
    var extra by remember { mutableStateOf<ServicioT?>(null) }

    fun hacer(s: ServicioT, cuerpo: JsonObject, descripcion: String, ok: String) = scope.accion(aviso) {
        val r = g.repo.accion("/servicios/${s.id}", cuerpo, descripcion)
        hoja.recargar()
        if (r == Hecho.Pendiente) { Sincronizar.enviarYa(g.ctx); SE_ENVIARA } else ok
    }

    val lista = hoja.datos?.servicios.orEmpty()
    val hechas = lista.count { it.terminado }
    Scaffold(topBar = { BarraMarca("Mi hoja", if (lista.isEmpty()) null else "$hechas de ${lista.size} hechas", onRecargar = { hoja.recargar() }) },
             snackbarHost = { SnackbarHost(aviso) }) { pad ->
        LazyColumn(Modifier.padding(pad).fillMaxSize(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item { EstadoDeCarga(hoja) }
            if (hoja.datos != null && lista.isEmpty()) item { Vacio(Icons.Outlined.CleaningServices, "Todavía no tienes habitaciones asignadas hoy") }
            items(lista, key = { it.id }) { s ->
                Tarea(s,
                    onEmpezar = { hacer(s, buildJsonObject { put("accion", "empezar"); put("momento", g.repo.ahoraIso()) }, "Empezar la ${s.habitacion}", "Empezada la ${s.habitacion}") },
                    onHecha = { terminar = s },
                    onMas = { mas = s })
            }
            item { Spacer(Modifier.padding(8.dp)) }
        }
    }

    terminar?.let { s ->
        var nota by remember(s.id) { mutableStateOf("") }
        AlertDialog(onDismissRequest = { terminar = null }, title = { Text("Habitación ${s.habitacion} hecha") },
            text = { OutlinedTextField(nota, { nota = it.take(500) }, Modifier.fillMaxWidth(), label = { Text("Nota para la gobernanta (opcional)") }) },
            confirmButton = { Button(onClick = {
                terminar = null
                hacer(s, buildJsonObject { put("accion", "terminar"); put("observaciones", nota.trim()); put("momento", g.repo.ahoraIso()) },
                    "Hecha la ${s.habitacion}", "Hecha la ${s.habitacion}")
            }) { Text("Hecha") } },
            dismissButton = { TextButton(onClick = { terminar = null }) { Text("Cancelar") } })
    }

    mas?.let { s ->
        ModalBottomSheet(onDismissRequest = { mas = null }, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
            Column(Modifier.navigationBarsPadding().padding(bottom = 12.dp)) {
                FitText("Habitación ${s.habitacion} · ${s.tipo_texto}", Modifier.padding(horizontal = 20.dp, vertical = 8.dp), style = MaterialTheme.typography.titleMedium)
                if (s.es_cliente && !s.terminado) {
                    NavLine("No molestar (para más tarde)", Icons.Outlined.DoNotDisturbOn) {
                        mas = null; hacer(s, buildJsonObject { put("accion", "no_molestar") }, "No molestar en la ${s.habitacion}", "${s.habitacion}: queda para más tarde") }
                    NavLine("Rechaza el servicio", Icons.Outlined.TimerOff) {
                        mas = null; hacer(s, buildJsonObject { put("accion", "rechaza") }, "Rechaza el servicio la ${s.habitacion}", "${s.habitacion}: rechaza el servicio") }
                    NavLine("No ha dormido", Icons.Outlined.NightsStay) {
                        mas = null; hacer(s, buildJsonObject { put("accion", "durmio_fuera") }, "No ha dormido en la ${s.habitacion}", "Avisada recepción") }
                }
                if (!s.terminado) NavLine("Necesita más tiempo", Icons.Outlined.HourglassTop) { mas = null; extra = s }
                NavLine("Avería o falta en la habitación", Icons.Outlined.Build) { mas = null; nav.navigate(Rutas.nuevaIncidencia(s.habitacion_id)) }
            }
        }
    }

    extra?.let { s ->
        val opciones = listOf(10, 20, 30, 45, 60)
        var minutos by remember(s.id) { mutableIntStateOf(1) }
        var motivo by remember(s.id) { mutableStateOf(s.motivo_extra) }
        FormSheet("Más tiempo para la ${s.habitacion}", "Enviar", motivo.isNotBlank(), onDismiss = { extra = null }, onConfirm = {
            extra = null
            hacer(s, buildJsonObject { put("accion", "extra"); put("minutos", opciones[minutos]); put("motivo", motivo.trim()) },
                "Más tiempo para la ${s.habitacion}", "Avisada la gobernanta")
        }) {
            Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Segmented(opciones.map { "+$it" }, minutos) { minutos = it }
                OutlinedTextField(motivo, { motivo = it.take(200) }, Modifier.fillMaxWidth(), label = { Text("Qué pasa (muy sucia, niños…)") })
                FitText("La gobernanta lo verá y se tendrá en cuenta en tu carga del día.", Modifier.padding(bottom = 8.dp), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun Tarea(s: ServicioT, onEmpezar: () -> Unit, onHecha: () -> Unit, onMas: () -> Unit) {
    val borde = when {
        s.estado == "repasar" || s.prioridad == 2 -> Tono.urgente
        s.estado == "en_curso" -> Tono.alta
        s.terminado -> Tono.ok
        else -> MaterialTheme.colorScheme.outlineVariant
    }
    Card(Modifier.fillMaxWidth().padding(horizontal = 12.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest),
         elevation = CardDefaults.cardElevation(1.dp), border = androidx.compose.foundation.BorderStroke(if (borde == MaterialTheme.colorScheme.outlineVariant) 1.dp else 2.dp, themed(borde))) {
        Column(Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                FitText(s.habitacion, Modifier.width(72.dp), style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold), maxLines = 1)
                Column(Modifier.weight(1f)) {
                    // Las etiquetas saltan de línea si no caben (letra grande, «Salida con entrada» + «Urgente»)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Etiqueta(s.tipo_texto, colorTipo(s.tipo))
                        if (s.vip) Etiqueta("VIP", Tono.alta)
                        if (s.prioridad > 0) Etiqueta(s.prioridad_texto, if (s.prioridad == 2) Tono.urgente else Tono.alta)
                    }
                    FitText(s.estado_texto + if (s.hora_llegada.isNotBlank()) " · llega ${s.hora_llegada}" else "", Modifier.padding(top = 4.dp),
                        style = MaterialTheme.typography.bodySmall, color = themed(colorEstado(s.estado)), maxLines = 1)
                }
                IconButton(onClick = onMas) { Icon(Icons.Default.MoreVert, "Más opciones") }
            }
            if (s.notas.isNotBlank()) Aviso(Icons.Outlined.Info, s.notas, Tono.media)
            if (s.espera_salida) Aviso(Icons.Outlined.HourglassTop, "El cliente aún no ha salido: recepción te avisará", Tono.aviso)
            if (s.minutos_extra > 0) FitText("Pediste +${s.minutos_extra} min: ${s.motivo_extra}", Modifier.padding(top = 6.dp),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (!s.terminado) Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (s.estado != "en_curso") OutlinedButton(onClick = onEmpezar, Modifier.weight(1f), enabled = !s.espera_salida) {
                    Icon(Icons.Default.PlayArrow, null); Spacer(Modifier.width(4.dp)); FitText("Empezar", maxLines = 1) }
                Button(onClick = onHecha, Modifier.weight(1f), enabled = !s.espera_salida, colors = ButtonDefaults.buttonColors(containerColor = Tono.ok)) {
                    Icon(Icons.Default.Check, null); Spacer(Modifier.width(4.dp)); FitText("Hecha", maxLines = 1) }
            }
        }
    }
}

@Composable
private fun Aviso(icono: androidx.compose.ui.graphics.vector.ImageVector, texto: String, color: androidx.compose.ui.graphics.Color) {
    Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icono, null, tint = themed(color))
        Spacer(Modifier.width(8.dp))
        FitText(texto, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = themed(color))
    }
}
