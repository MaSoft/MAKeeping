package es.masoft.makeeping.ui.incidencias

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.outlined.Build
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import es.masoft.makeeping.Graph
import es.masoft.makeeping.data.Hecho
import es.masoft.makeeping.data.IncidenciaT
import es.masoft.makeeping.trabajos.Sincronizar
import es.masoft.makeeping.ui.Etiqueta
import es.masoft.makeeping.ui.Rutas
import es.masoft.makeeping.ui.SE_ENVIARA
import es.masoft.makeeping.ui.Tono
import es.masoft.makeeping.ui.Vacio
import es.masoft.makeeping.ui.accion
import es.masoft.makeeping.ui.colorEstado
import es.masoft.makeeping.ui.common.BarraMarca
import es.masoft.makeeping.ui.common.EstadoDeCarga
import es.masoft.makeeping.ui.common.FitText
import es.masoft.makeeping.ui.common.rememberCarga
import es.masoft.makeeping.ui.fecha
import es.masoft.makeeping.ui.hora
import es.masoft.makeeping.ui.local
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Las incidencias de mi departamento (mantenimiento, valet, lencería…) y las que he abierto yo. */
@Composable
fun IncidenciasTab(g: Graph, nav: NavHostController) {
    val scope = rememberCoroutineScope()
    val aviso = remember { SnackbarHostState() }
    val c = rememberCarga("incidencias") { g.repo.incidencias() }
    var resolver by remember { mutableStateOf<IncidenciaT?>(null) }

    fun estado(i: IncidenciaT, nuevo: String, nota: String = "") = scope.accion(aviso) {
        val r = g.repo.accion("/incidencias/${i.id}/estado", buildJsonObject { put("estado", nuevo); put("nota", nota) },
            "Incidencia ${i.numero}: ${if (nuevo == "resuelta") "resuelta" else "me encargo"}")
        c.recargar()
        if (r == Hecho.Pendiente) { Sincronizar.enviarYa(g.ctx); SE_ENVIARA } else if (nuevo == "resuelta") "Incidencia ${i.numero} resuelta" else "Te encargas de la ${i.numero}"
    }

    Scaffold(topBar = { BarraMarca("Incidencias", onRecargar = { c.recargar() }) }, snackbarHost = { SnackbarHost(aviso) },
             floatingActionButton = { ExtendedFloatingActionButton(onClick = { nav.navigate(Rutas.nuevaIncidencia()) },
                 icon = { Icon(Icons.Default.Add, null) }, text = { Text("Nueva") }) }) { pad ->
        LazyColumn(Modifier.padding(pad).fillMaxSize(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item { EstadoDeCarga(c) }
            val lista = c.datos?.incidencias.orEmpty()
            if (c.datos != null && lista.isEmpty()) item { Vacio(Icons.Outlined.Build, "Nada pendiente. Si ves una avería, pulsa Nueva.") }
            items(lista, key = { it.id }) { i ->
                Card(Modifier.fillMaxWidth().padding(horizontal = 12.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest),
                     elevation = CardDefaults.cardElevation(1.dp)) {
                    Column(Modifier.padding(14.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            FitText("Nº ${i.numero} · ${i.donde}", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall, maxLines = 1)
                            Etiqueta(i.estado_texto, colorEstado(i.estado))
                        }
                        FlowRow(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Etiqueta(i.destino_texto, Tono.media)
                            if (i.urgente) Etiqueta("Urgente", Tono.urgente)
                            if (i.bloquea) Etiqueta("Fuera de orden", Tono.alta)
                            if (i.con_foto) Icon(Icons.Outlined.PhotoCamera, "Con foto", tint = MaterialTheme.colorScheme.outline)
                        }
                        Text(i.descripcion, Modifier.padding(top = 8.dp), style = MaterialTheme.typography.bodyMedium)
                        val d = local(i.creado)
                        FitText("${i.abrio} · ${fecha(d)} ${hora(d)}", Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
                        if (i.nota_resolucion.isNotBlank()) FitText("Resuelta: ${i.nota_resolucion}", Modifier.padding(top = 4.dp),
                            style = MaterialTheme.typography.bodySmall, color = Tono.ok)
                        if (i.puedo_atender && i.estado != "resuelta") Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            if (i.estado == "abierta") OutlinedButton(onClick = { estado(i, "en_curso") }, Modifier.weight(1f)) { FitText("Me encargo", maxLines = 1) }
                            Button(onClick = { resolver = i }, Modifier.weight(1f)) { FitText("Resuelta", maxLines = 1) }
                        }
                    }
                }
            }
            item { Spacer(Modifier.padding(36.dp)) }
        }
    }
    resolver?.let { i ->
        var nota by remember(i.id) { mutableStateOf("") }
        AlertDialog(onDismissRequest = { resolver = null }, title = { Text("Incidencia ${i.numero} resuelta") },
            text = { OutlinedTextField(nota, { nota = it.take(500) }, Modifier.fillMaxWidth(), label = { Text("Qué se ha hecho") }) },
            confirmButton = { Button(onClick = { resolver = null; estado(i, "resuelta", nota.trim()) }) { Text("Resuelta") } },
            dismissButton = { TextButton(onClick = { resolver = null }) { Text("Cancelar") } })
    }
}
