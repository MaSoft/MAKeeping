package es.masoft.makeeping

import android.app.Application
import android.content.Context
import android.graphics.Bitmap
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import es.masoft.makeeping.core.Sesion
import es.masoft.makeeping.data.AppDatabase
import es.masoft.makeeping.data.Hecho
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream

/**
 * Contra el servidor REAL de desarrollo con la demostración (MAKEEPING_SERVIDOR=http://localhost:8077 y
 * MAKEEPING_CLAVE=contraseña de la demo). Sin esas variables no se ejecuta.
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], application = Application::class)
class InteropTest {
    private val ctx: Context = ApplicationProvider.getApplicationContext()
    private val servidor = System.getenv("MAKEEPING_SERVIDOR")
    private val clave = System.getenv("MAKEEPING_CLAVE")

    @Test fun recorridoReal() = runBlocking {
        assumeTrue("Sin servidor de desarrollo", servidor != null && clave != null)
        val db = Room.inMemoryDatabaseBuilder(ctx, AppDatabase::class.java).allowMainThreadQueries().build()
        val g = Graph.forTests(Graph(ctx, db, Sesion(ctx, cifra = false)))
        val c = g.repo.entrar(servidor!!, "lucia@demo.makeeping.es", clave!!, null, "Prueba Robolectric")
        assertEquals("camarera", c.rol)
        val yo = g.repo.yo().datos
        assertEquals("Lucía Pérez", yo.nombre)
        assertTrue(yo.hace_habitaciones && yo.semana.size == 7)
        // Mi hoja: una habitación pendiente que se pueda hacer (sin esperar salida).
        val s = g.repo.hoja().datos.servicios.first { !it.terminado && !it.espera_salida }
        assertEquals(Hecho.Enviado, g.repo.accion("/servicios/${s.id}", buildJsonObject { put("accion", "terminar"); put("observaciones", "Desde la prueba de la APK") }, "hecha"))
        assertTrue(g.repo.hoja().datos.servicios.first { it.id == s.id }.terminado)
        // Incidencia con foto, como la haría la camarera.
        val hab = g.repo.habitaciones().datos.habitaciones.first()
        val foto = ByteArrayOutputStream().use { Bitmap.createBitmap(40, 30, Bitmap.Config.ARGB_8888).compress(Bitmap.CompressFormat.JPEG, 80, it); it.toByteArray() }
        assertEquals(Hecho.Enviado, g.repo.incidencia(mapOf("habitacion" to hab.id, "destino" to "mantenimiento", "descripcion" to "Prueba de la APK: grifo"), foto, "incidencia"))
        assertTrue(g.repo.incidencias().datos.incidencias.any { it.descripcion == "Prueba de la APK: grifo" && it.con_foto })
        // Cuadrante y una petición de ausencia.
        val cuad = g.repo.cuadrante(java.time.YearMonth.now().toString()).datos
        assertTrue(cuad.dias.isNotEmpty())
        val dia = java.time.LocalDate.now().plusDays(40).toString()
        assertEquals(Hecho.Enviado, g.repo.accion("/ausencias", buildJsonObject { put("tipo", "librar"); put("desde", dia); put("hasta", dia) }, "ausencia"))
        g.repo.desvincular()
    }
}
