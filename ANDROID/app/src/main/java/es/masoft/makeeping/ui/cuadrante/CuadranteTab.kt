package es.masoft.makeeping.ui.cuadrante

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import es.masoft.makeeping.Graph
import es.masoft.makeeping.data.DiaT
import es.masoft.makeeping.data.Hecho
import es.masoft.makeeping.trabajos.Sincronizar
import es.masoft.makeeping.ui.Etiqueta
import es.masoft.makeeping.ui.SE_ENVIARA
import es.masoft.makeeping.ui.accion
import es.masoft.makeeping.ui.colorEstado
import es.masoft.makeeping.ui.colorTurno
import es.masoft.makeeping.ui.common.BarraMarca
import es.masoft.makeeping.ui.common.DetailSheet
import es.masoft.makeeping.ui.common.EstadoDeCarga
import es.masoft.makeeping.ui.common.FitText
import es.masoft.makeeping.ui.common.FormSheet
import es.masoft.makeeping.ui.common.FormRow
import es.masoft.makeeping.ui.common.GroupHeader
import es.masoft.makeeping.ui.common.PeriodSwitcher
import es.masoft.makeeping.ui.common.PickedText
import es.masoft.makeeping.ui.common.RowDivider
import es.masoft.makeeping.ui.common.rememberCarga
import es.masoft.makeeping.ui.theme.themed
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.time.Instant
import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

private val DIAS = listOf("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
private val MESES = listOf("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
private val DMY = DateTimeFormatter.ofPattern("dd/MM/yyyy")

/** Mi cuadrante del mes (solo lo publicado por gobernanza y mis ausencias) y mis solicitudes. */
@Composable
fun CuadranteTab(g: Graph) {
    val scope = rememberCoroutineScope()
    val aviso = remember { SnackbarHostState() }
    var mes by rememberSaveable { mutableStateOf(YearMonth.now().toString()) }
    val c = rememberCarga("cuadrante_$mes") { g.repo.cuadrante(mes) }
    var pedir by remember { mutableStateOf(false) }
    val ym = YearMonth.parse(mes)
    Scaffold(topBar = { BarraMarca("Mi cuadrante", onRecargar = { c.recargar() }) }, snackbarHost = { SnackbarHost(aviso) },
             floatingActionButton = { ExtendedFloatingActionButton(onClick = { pedir = true }, icon = { Icon(Icons.Default.Add, null) }, text = { Text("Pedir") }) }) { pad ->
        LazyColumn(Modifier.padding(pad).fillMaxSize()) {
            item {
                PeriodSwitcher("${MESES[ym.monthValue - 1].replaceFirstChar { it.uppercase() }} ${ym.year}", null,
                    onPrev = { mes = ym.minusMonths(1).toString() }, onNext = { mes = ym.plusMonths(1).toString() })
            }
            item { EstadoDeCarga(c) }
            c.datos?.let { d ->
                item {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Cifra("Días de trabajo", d.resumen.trabajados.toString(), Modifier.weight(1f))
                        Cifra("Horas", if (d.resumen.horas % 1.0 == 0.0) d.resumen.horas.toInt().toString() else "%.1f".format(d.resumen.horas), Modifier.weight(1f))
                        Cifra("Libres", d.resumen.libres.toString(), Modifier.weight(1f))
                    }
                }
                items(d.dias, key = { it.fecha }) { dia -> FilaDia(dia); RowDivider(start = 64.dp) }
                if (d.solicitudes.isNotEmpty()) {
                    item { GroupHeader("Mis solicitudes", count = d.solicitudes.size.toString()) }
                    items(d.solicitudes, key = { "s_${it.id}" }) { s ->
                        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                FitText(s.tipo_texto + if (s.motivo.isNotBlank()) " · ${s.motivo}" else "", style = MaterialTheme.typography.bodyLarge)
                                FitText(fechaTexto(s.desde) + if (s.hasta != s.desde) " al ${fechaTexto(s.hasta)}" else "", style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
                                if (s.respuesta.isNotBlank()) FitText(s.respuesta, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                            Etiqueta(s.estado_texto, colorEstado(s.estado))
                        }
                        RowDivider()
                    }
                }
            }
            item { Spacer(Modifier.padding(36.dp)) }
        }
    }
    if (pedir) c.datos?.let { d ->
        PedirAusencia(d.tipos.map { it.clave to it.texto }, d.motivos, onCancelar = { pedir = false }) { tipo, desde, hasta, motivo, comentario ->
            pedir = false
            scope.accion(aviso) {
                val r = g.repo.accion("/ausencias", buildJsonObject {
                    put("tipo", tipo); put("desde", desde.toString()); put("hasta", hasta.toString()); put("motivo", motivo); put("comentario", comentario)
                }, "Solicitud de ${d.tipos.firstOrNull { it.clave == tipo }?.texto?.lowercase() ?: tipo}")
                c.recargar()
                if (r == Hecho.Pendiente) { Sincronizar.enviarYa(g.ctx); SE_ENVIARA } else "Solicitud enviada: te avisaremos cuando la resuelvan"
            }
        }
    }
}

private fun fechaTexto(iso: String) = runCatching { LocalDate.parse(iso).format(DMY) }.getOrDefault(iso)

@Composable
private fun FilaDia(d: DiaT) {
    val fecha = runCatching { LocalDate.parse(d.fecha) }.getOrNull() ?: return
    val hoy = fecha == LocalDate.now()
    val color = themed(colorTurno(d.color, d.tipo))
    Row(Modifier.fillMaxWidth().background(if (hoy) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.5f) else MaterialTheme.colorScheme.background)
        .padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.width(44.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            FitText(fecha.dayOfMonth.toString(), style = MaterialTheme.typography.titleMedium, maxLines = 1)
            FitText(DIAS[fecha.dayOfWeek.value - 1].take(3), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
        }
        Spacer(Modifier.width(8.dp))
        Box(Modifier.size(width = 40.dp, height = 28.dp).clip(MaterialTheme.shapes.small).background(if (d.codigo.isEmpty()) MaterialTheme.colorScheme.surfaceContainerHigh else color.copy(alpha = 0.16f)),
            contentAlignment = Alignment.Center) {
            FitText(d.codigo.ifEmpty { "—" }, style = MaterialTheme.typography.labelLarge.copy(fontWeight = FontWeight.Bold),
                color = if (d.codigo.isEmpty()) MaterialTheme.colorScheme.outline else color, maxLines = 1, textAlign = TextAlign.Center)
        }
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            FitText(d.texto, style = MaterialTheme.typography.bodyLarge, maxLines = 1)
            val extra = listOfNotNull(d.horas.ifBlank { null }, d.festivo).joinToString(" · ")
            if (extra.isNotEmpty()) FitText(extra, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
        }
    }
}

@Composable
private fun Cifra(etiqueta: String, valor: String, modifier: Modifier) {
    Card(modifier, colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest), elevation = CardDefaults.cardElevation(1.dp)) {
        Column(Modifier.padding(12.dp)) {
            FitText(etiqueta, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            FitText(valor, style = MaterialTheme.typography.titleLarge, maxLines = 1)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PedirAusencia(tipos: List<Pair<String, String>>, motivos: List<String>, onCancelar: () -> Unit,
                          onEnviar: (String, LocalDate, LocalDate, String, String) -> Unit) {
    var tipo by remember { mutableStateOf(tipos.firstOrNull()?.first ?: "vacaciones") }
    var desde by remember { mutableStateOf<LocalDate?>(null) }
    var hasta by remember { mutableStateOf<LocalDate?>(null) }
    var motivo by remember { mutableStateOf("") }
    var comentario by remember { mutableStateOf("") }
    var eligeTipo by remember { mutableStateOf(false) }
    var eligeMotivo by remember { mutableStateOf(false) }
    var fechaDe by remember { mutableStateOf<String?>(null) }
    val listo = desde != null && (tipo != "permiso" || motivo.isNotBlank())
    FormSheet("Nueva solicitud", "Enviar", listo, onDismiss = onCancelar, onConfirm = { onEnviar(tipo, desde!!, hasta ?: desde!!, motivo, comentario.trim()) }) {
        FormRow("Qué", onClick = { eligeTipo = true }) { PickedText(tipos.firstOrNull { it.first == tipo }?.second.orEmpty(), "") }
        FormRow("Desde", onClick = { fechaDe = "desde" }) { PickedText(desde?.format(DMY).orEmpty(), "Elegir") }
        FormRow("Hasta", onClick = { fechaDe = "hasta" }) { PickedText(hasta?.format(DMY).orEmpty(), "Un solo día") }
        if (tipo == "permiso") FormRow("Motivo", onClick = { eligeMotivo = true }) { PickedText(motivo, "Elegir") }
        OutlinedTextField(comentario, { comentario = it.take(500) }, Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), label = { Text("Comentario") })
        if (tipo == "librar") FitText("Es un deseo: se intentará al hacer el cuadrante.", Modifier.padding(horizontal = 16.dp).padding(bottom = 8.dp),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    if (eligeTipo) DetailSheet("Qué pides", tipos, { it.second }, { null }, tipos.firstOrNull { it.first == tipo },
        onPick = { tipo = it.first; eligeTipo = false }, onDismiss = { eligeTipo = false })
    if (eligeMotivo) DetailSheet("Motivo", motivos, { it }, { null }, motivo.ifBlank { null }, onPick = { motivo = it; eligeMotivo = false },
        onDismiss = { eligeMotivo = false })
    fechaDe?.let { cual ->
        val estado = rememberDatePickerState()
        DatePickerDialog(onDismissRequest = { fechaDe = null }, confirmButton = { TextButton(onClick = {
            estado.selectedDateMillis?.let { ms ->
                val d = Instant.ofEpochMilli(ms).atZone(ZoneOffset.UTC).toLocalDate()
                if (cual == "desde") { desde = d; if (hasta != null && hasta!! < d) hasta = null } else hasta = d
            }
            fechaDe = null
        }) { Text("Aceptar") } }, dismissButton = { TextButton(onClick = { fechaDe = null }) { Text("Cancelar") } }) { DatePicker(estado) }
    }
}
