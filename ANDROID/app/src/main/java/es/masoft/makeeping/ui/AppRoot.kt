package es.masoft.makeeping.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Build
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.CleaningServices
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Today
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.navigation.NamedNavArgument
import androidx.navigation.NavBackStackEntry
import androidx.navigation.NavGraphBuilder
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import es.masoft.makeeping.Graph
import es.masoft.makeeping.ui.ajustes.AjustesTab
import es.masoft.makeeping.ui.common.CompactBottomBar
import es.masoft.makeeping.ui.common.TabDef
import es.masoft.makeeping.ui.cuadrante.CuadranteTab
import es.masoft.makeeping.ui.hoja.HojaTab
import es.masoft.makeeping.ui.hoy.HoyTab
import es.masoft.makeeping.ui.incidencias.IncidenciasTab
import es.masoft.makeeping.ui.incidencias.NuevaIncidenciaScreen
import es.masoft.makeeping.ui.vincular.VincularScreen

object Rutas {
    const val MAIN = "main"
    const val NUEVA_INCIDENCIA = "incidencia/nueva?h={h}"
    fun nuevaIncidencia(habitacionId: String = "") = "incidencia/nueva?h=$habitacionId"
}

/** Pestañas según el puesto: quien hace habitaciones ve su hoja; el resto (mantenimiento, valet…), sus incidencias. */
enum class Pestana(val def: TabDef) {
    HOY(TabDef("Hoy", Icons.Outlined.Today)),
    HOJA(TabDef("Mi hoja", Icons.Outlined.CleaningServices)),
    INCIDENCIAS(TabDef("Incidencias", Icons.Outlined.Build)),
    CUADRANTE(TabDef("Cuadrante", Icons.Outlined.CalendarMonth)),
    AJUSTES(TabDef("Ajustes", Icons.Outlined.Settings)),
}

fun pestanasDe(rol: String): List<Pestana> =
    if (rol in listOf("camarera", "gobernanta", "subgobernanta", "direccion")) Pestana.entries else Pestana.entries - Pestana.HOJA

@Composable
fun AppRoot(g: Graph, nav: NavHostController = rememberNavController(), pestana: Pestana? = null, abrir: String? = null) {
    val cuenta by g.sesion.cuenta.collectAsState()
    if (cuenta == null) {
        VincularScreen(g)
        return
    }
    LaunchedEffect(abrir) { abrir?.let { nav.navigate(it) } }
    NavHost(nav, startDestination = Rutas.MAIN) {
        pantalla(Rutas.MAIN) { Pestanas(g, nav, cuenta!!.rol, pestana) }
        pantalla(Rutas.NUEVA_INCIDENCIA, listOf(navArgument("h") { type = NavType.StringType; defaultValue = "" })) { e ->
            NuevaIncidenciaScreen(g, nav, e.arguments?.getString("h").orEmpty()) }
    }
}

@Composable
fun Pestanas(g: Graph, nav: NavHostController, rol: String, inicial: Pestana? = null) {
    val lista = pestanasDe(rol)
    var sel by rememberSaveable { mutableIntStateOf(lista.indexOf(inicial).coerceAtLeast(0)) }
    Scaffold(contentWindowInsets = WindowInsets(0), bottomBar = { CompactBottomBar(lista.map { it.def }, sel) { sel = it } }) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            when (lista.getOrElse(sel) { lista.first() }) {
                Pestana.HOY -> HoyTab(g, nav) { p -> sel = lista.indexOf(p).coerceAtLeast(0) }
                Pestana.HOJA -> HojaTab(g, nav)
                Pestana.INCIDENCIAS -> IncidenciasTab(g, nav)
                Pestana.CUADRANTE -> CuadranteTab(g)
                Pestana.AJUSTES -> AjustesTab(g)
            }
        }
    }
}

/** Pantalla encima de las pestañas, respetando la barra de navegación del móvil (lección de MAnimo 1.4.1). */
private fun NavGraphBuilder.pantalla(ruta: String, args: List<NamedNavArgument> = emptyList(), content: @Composable (NavBackStackEntry) -> Unit) =
    composable(ruta, args) { e ->
        Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).then(if (ruta == Rutas.MAIN) Modifier else Modifier.navigationBarsPadding())) { content(e) }
    }
