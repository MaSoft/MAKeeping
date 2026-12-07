package es.masoft.makeeping.ui.incidencias

import android.graphics.BitmapFactory
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.navigation.NavHostController
import es.masoft.makeeping.Graph
import es.masoft.makeeping.core.Fotos
import es.masoft.makeeping.data.Hecho
import es.masoft.makeeping.trabajos.Sincronizar
import es.masoft.makeeping.ui.SE_ENVIARA
import es.masoft.makeeping.ui.Tono
import es.masoft.makeeping.ui.accion
import es.masoft.makeeping.ui.common.AddRow
import es.masoft.makeeping.ui.common.BarraMarca
import es.masoft.makeeping.ui.common.DetailSheet
import es.masoft.makeeping.ui.common.FitText
import es.masoft.makeeping.ui.common.FormRow
import es.masoft.makeeping.ui.common.FormSwitch
import es.masoft.makeeping.ui.common.GroupHeader
import es.masoft.makeeping.ui.common.PickedText
import es.masoft.makeeping.ui.common.SaveBar
import es.masoft.makeeping.ui.common.rememberCarga
import java.io.File

private val DESTINOS = listOf("mantenimiento" to "Mantenimiento", "valet" to "Valet de pisos", "lenceria" to "Lencería", "pisos" to "Pisos",
                              "recepcion" to "Recepción")

/**
 * Avisar de una avería, una falta o un encargo (cuna, toallas…). Con foto opcional, que se envía sin la ubicación del
 * móvil. Sin cobertura se guarda con la foto y se envía después.
 */
@Composable
fun NuevaIncidenciaScreen(g: Graph, nav: NavHostController, habitacionInicial: String) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val aviso = remember { SnackbarHostState() }
    val habs = rememberCarga("habitaciones") { g.repo.habitaciones() }
    val lista = rememberCarga("incidencias") { g.repo.incidencias() }
    var habitacion by remember { mutableStateOf(habitacionInicial) }
    var lugar by remember { mutableStateOf("") }
    var destino by remember { mutableStateOf("mantenimiento") }
    var descripcion by remember { mutableStateOf("") }
    var urgente by remember { mutableStateOf(false) }
    var bloquea by remember { mutableStateOf(false) }
    var foto by remember { mutableStateOf<ByteArray?>(null) }
    var eligeHab by remember { mutableStateOf(false) }
    var eligeDestino by remember { mutableStateOf(false) }
    var enviando by remember { mutableStateOf(false) }

    val fotoUri = remember { mutableStateOf<Uri?>(null) }
    val camara = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        val u = fotoUri.value
        if (ok && u != null) Fotos.preparar(ctx, u)?.let { foto = it }
        u?.let { runCatching { ctx.contentResolver.delete(it, null, null) } }
    }
    val galeria = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { u -> u?.let { Fotos.preparar(ctx, it)?.let { b -> foto = b } } }

    val numero = habs.datos?.habitaciones?.firstOrNull { it.id == habitacion }?.numero
    val listo = descripcion.trim().length >= 3 && (habitacion.isNotBlank() || lugar.isNotBlank()) && !enviando
    Scaffold(
        topBar = { BarraMarca("Nueva incidencia", habs.datos?.hotel,
            navegacion = { IconButton(onClick = { nav.popBackStack() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Volver") } }) },
        snackbarHost = { SnackbarHost(aviso) },
        bottomBar = {
            SaveBar("Enviar", enabled = listo) {
                enviando = true
                val campos = buildMap {
                    if (habitacion.isNotBlank()) put("habitacion", habitacion) else put("lugar", lugar.trim())
                    put("destino", destino); put("descripcion", descripcion.trim())
                    if (urgente) put("urgente", "1"); if (bloquea && habitacion.isNotBlank()) put("bloquea", "1")
                }
                scope.accion(aviso) {
                    try {
                        val r = g.repo.incidencia(campos, foto, "Incidencia: ${numero?.let { "habitación $it" } ?: lugar.trim()}")
                        if (r == Hecho.Pendiente) Sincronizar.enviarYa(g.ctx)
                        nav.popBackStack()
                        if (r == Hecho.Pendiente) SE_ENVIARA else null
                    } finally { enviando = false }
                }
            }
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().imePadding().verticalScroll(rememberScrollState())) {
            GroupHeader("Dónde")
            FormRow("Habitación", onClick = { eligeHab = true }) { PickedText(numero ?: "", "Zona común") }
            if (habitacion.isBlank()) OutlinedTextField(lugar, { lugar = it.take(120) }, Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                label = { Text("Lugar (pasillo, office…)") }, singleLine = true)
            FormRow("Para", onClick = { eligeDestino = true }) { PickedText(DESTINOS.first { it.first == destino }.second, "") }
            GroupHeader("Qué pasa")
            OutlinedTextField(descripcion, { descripcion = it.take(1000) }, Modifier.fillMaxWidth().height(120.dp).padding(horizontal = 16.dp, vertical = 8.dp),
                label = { Text("Grifo que gotea, falta un albornoz, cuna para…") })
            FormSwitch("Urgente", urgente, { urgente = it })
            if (habitacion.isNotBlank() && lista.datos?.puedo_bloquear == true)
                FormSwitch("Fuera de orden", bloquea, { bloquea = it }, "No se ocupa hasta arreglarla")
            GroupHeader("Foto", count = if (foto != null) "1" else null)
            foto?.let { f ->
                val bmp = remember(f) { BitmapFactory.decodeByteArray(f, 0, f.size)?.asImageBitmap() }
                Box(Modifier.padding(12.dp)) {
                    if (bmp != null) Image(bmp, "Foto", Modifier.size(140.dp).clip(MaterialTheme.shapes.small), contentScale = ContentScale.Crop)
                    IconButton(onClick = { foto = null }, Modifier.align(Alignment.TopEnd).padding(2.dp).size(28.dp).background(MaterialTheme.colorScheme.surface, CircleShape)) {
                        Icon(Icons.Default.Close, "Quitar foto", Modifier.size(18.dp), tint = Tono.peligro)
                    }
                }
            }
            if (foto == null) Column(Modifier.padding(horizontal = 16.dp)) {
                AddRow("Hacer una foto") {
                    val dir = File(ctx.cacheDir, "fotos").apply { mkdirs() }
                    val f = File.createTempFile("incidencia_", ".jpg", dir)
                    val u = FileProvider.getUriForFile(ctx, ctx.packageName + ".archivos", f)
                    fotoUri.value = u
                    camara.launch(u)
                }
                AddRow("Elegir de la galería") { galeria.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
            }
            FitText("La foto se envía sin la ubicación del móvil.", Modifier.padding(16.dp), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }

    if (eligeDestino) DetailSheet("Para", DESTINOS, { it.second }, { null }, DESTINOS.first { it.first == destino },
        onPick = { destino = it.first; eligeDestino = false }, onDismiss = { eligeDestino = false })

    if (eligeHab) {
        var buscar by remember { mutableStateOf("") }
        ModalBottomSheet(onDismissRequest = { eligeHab = false }, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
            Column(Modifier.navigationBarsPadding()) {
                OutlinedTextField(buscar, { buscar = it.trim() }, Modifier.fillMaxWidth().padding(horizontal = 16.dp), label = { Text("Buscar habitación") }, singleLine = true)
                LazyColumn(Modifier.padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(0.dp)) {
                    item { Text("Zona común (sin habitación)", Modifier.fillMaxWidth().clickable { habitacion = ""; bloquea = false; eligeHab = false }.padding(horizontal = 20.dp, vertical = 12.dp)) }
                    items(habs.datos?.habitaciones.orEmpty().filter { buscar.isBlank() || it.numero.contains(buscar, ignoreCase = true) }, key = { it.id }) { h ->
                        Text("Habitación ${h.numero}", Modifier.fillMaxWidth().clickable { habitacion = h.id; eligeHab = false }.padding(horizontal = 20.dp, vertical = 12.dp),
                            style = MaterialTheme.typography.bodyLarge)
                    }
                }
            }
        }
    }
    LaunchedEffect(habitacion) { if (habitacion.isBlank()) bloquea = false }
}
