package es.masoft.makeeping

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.ui.test.hasScrollToNodeAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.ComposeContentTestRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.navigation.compose.rememberNavController
import androidx.room.Room
import es.masoft.makeeping.core.Cuenta
import es.masoft.makeeping.core.Sesion
import es.masoft.makeeping.data.AppDatabase
import es.masoft.makeeping.ui.AppRoot
import es.masoft.makeeping.ui.Pestana
import es.masoft.makeeping.ui.Rutas

/** Una pantalla para capturas y auditoría: nombre, qué tocar antes (texto o descripción) y el contenido. */
class Caso(val nombre: String, val toques: List<String> = emptyList(), val descripcion: String? = null, val contenido: @Composable () -> Unit)

/** Monta la app con el servidor falso. */
fun montar(ctx: Context, api: FakeApi, vinculado: Boolean = true): Graph {
    val db = Room.inMemoryDatabaseBuilder(ctx, AppDatabase::class.java).allowMainThreadQueries().build()
    val sesion = Sesion(ctx, cifra = false)
    if (vinculado) sesion.guardar(Cuenta("https://pisos.prueba.es", "mk_ab12cd34_secreto", if (api.rol == "camarera") "Lucía Pérez" else "Antonio León",
        api.rol)) else sesion.olvidar()
    return Graph.forTests(Graph(ctx, db, sesion) { _, _ -> api })
}

/** TODAS las pantallas (la misma lista para capturas y para la auditoría de textos). */
fun casos(ctx: Context): List<Caso> {
    fun app(api: FakeApi = FakeApi(), vinculado: Boolean = true, pestana: Pestana? = null, abrir: String? = null): @Composable () -> Unit = {
        val g = remember(api) { montar(ctx, api, vinculado) }
        AppRoot(g, rememberNavController(), pestana, abrir)
    }
    return listOf(
        Caso("01_vincular", contenido = app(vinculado = false)),
        Caso("02_vincular_correo", listOf("Entrar con correo"), contenido = app(vinculado = false)),
        Caso("03_hoy", contenido = app(pestana = Pestana.HOY)),
        Caso("04_hoja", contenido = app(pestana = Pestana.HOJA)),
        Caso("05_hoja_hecha", listOf("Hecha"), contenido = app(pestana = Pestana.HOJA)),
        Caso("06_hoja_mas", descripcion = "Más opciones", contenido = app(pestana = Pestana.HOJA)),
        Caso("07_hoja_mas_tiempo", descripcion = "Más opciones", toques = listOf("Necesita más tiempo"), contenido = app(pestana = Pestana.HOJA)),
        Caso("08_incidencias", contenido = app(pestana = Pestana.INCIDENCIAS)),
        Caso("09_incidencias_mantenimiento", contenido = app(FakeApi(rol = "mantenimiento"), pestana = Pestana.INCIDENCIAS)),
        Caso("10_incidencia_resolver", listOf("Resuelta"), contenido = app(FakeApi(rol = "mantenimiento"), pestana = Pestana.INCIDENCIAS)),
        Caso("11_nueva_incidencia", contenido = app(abrir = Rutas.nuevaIncidencia("h104"))),
        Caso("12_nueva_incidencia_zona", listOf("Habitación", "Zona común (sin habitación)"), contenido = app(abrir = Rutas.nuevaIncidencia())),
        Caso("13_nueva_incidencia_para", listOf("Para"), contenido = app(abrir = Rutas.nuevaIncidencia("h104"))),
        Caso("14_cuadrante", contenido = app(pestana = Pestana.CUADRANTE)),
        Caso("15_pedir_ausencia", listOf("Pedir"), contenido = app(pestana = Pestana.CUADRANTE)),
        Caso("16_pedir_permiso", listOf("Pedir", "Qué", "Permiso"), contenido = app(pestana = Pestana.CUADRANTE)),
        Caso("17_ajustes", contenido = app(pestana = Pestana.AJUSTES)),
        Caso("18_ajustes_cuenta", listOf("Mi cuenta"), contenido = app(pestana = Pestana.AJUSTES)),
        Caso("19_ajustes_pendientes", listOf("Pendiente de enviar"), contenido = app(pestana = Pestana.AJUSTES)),
        Caso("20_ajustes_tema", listOf("Apariencia"), contenido = app(pestana = Pestana.AJUSTES)),
        Caso("21_desvincular", listOf("Desvincular este móvil"), contenido = app(pestana = Pestana.AJUSTES)),
        Caso("22_mantenimiento_hoy", contenido = app(FakeApi(rol = "mantenimiento"), pestana = Pestana.HOY)),
        Caso("23_vacio_hoja", contenido = app(FakeApi(vacio = true), pestana = Pestana.HOJA)),
        Caso("24_vacio_incidencias", contenido = app(FakeApi(vacio = true), pestana = Pestana.INCIDENCIAS)),
        Caso("25_sin_red", contenido = app(FakeApi(sinRed = true), pestana = Pestana.HOJA)),
        Caso("26_hoy_pregunta_fichar", contenido = app(FakeApi(jornada = "fuera", fichadoHoy = false), pestana = Pestana.HOY)),
        Caso("27_hoy_sin_fichar", contenido = app(FakeApi(jornada = "fuera"), pestana = Pestana.HOY)),
        Caso("28_hoy_fichaje_en_pausa", contenido = app(FakeApi(jornada = "en_pausa"), pestana = Pestana.HOY)),
        Caso("29_hoy_finalizar_jornada", listOf("Finalizar"), contenido = app(pestana = Pestana.HOY)),
    )
}

@Composable
private fun <T> remember(key: Any, calc: () -> T): T = androidx.compose.runtime.remember(key, calc)

/** Toca lo que pide el caso (por texto, en orden; si está más abajo, se desplaza antes). */
fun ComposeContentTestRule.tocar(c: Caso) {
    c.descripcion?.let { onAllNodesWithContentDescription(it)[0].performClick(); asentar() }
    c.toques.forEach { t ->
        // La pantalla carga en otro hilo: con el equipo cargado 5 × 120 ms no bastaban (fallaba a ratos «Finalizar»)
        runCatching { waitUntil(5_000) { onAllNodesWithText(t, useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty() } }
        if (onAllNodesWithText(t).fetchSemanticsNodes().isEmpty())
            runCatching { onAllNodes(hasScrollToNodeAction())[0].performScrollToNode(hasText(t)); asentar() }
        // El texto de un botón flotante solo aparece en el árbol sin fusionar
        val sinFusionar = onAllNodesWithText(t).fetchSemanticsNodes().isEmpty()
        onAllNodesWithText(t, useUnmergedTree = sinFusionar).let { n -> n[n.fetchSemanticsNodes().size - 1] }.also { runCatching { it.performScrollTo() }; asentar() }.performClick()
        asentar()
    }
}

/** Espera a que terminen las cargas (otro hilo). */
fun ComposeContentTestRule.asentar() {
    repeat(5) { waitForIdle(); Thread.sleep(120); org.robolectric.shadows.ShadowLooper.idleMainLooper() }
    waitForIdle()
}
