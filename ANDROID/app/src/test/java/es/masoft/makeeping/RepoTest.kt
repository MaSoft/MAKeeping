package es.masoft.makeeping

import android.app.Application
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.test.core.app.ApplicationProvider
import es.masoft.makeeping.core.Fotos
import es.masoft.makeeping.data.Hecho
import es.masoft.makeeping.data.QrVinculo
import es.masoft.makeeping.net.ApiError
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream

/** Sin cobertura: lo hecho se guarda en orden y se envía una sola vez al volver la red; caché para ver sin red. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], application = Application::class)
class RepoTest {
    private val ctx: Context = ApplicationProvider.getApplicationContext()

    @Test fun sinCoberturaSeGuardaYSeEnviaUnaVez() = runBlocking {
        val api = FakeApi()
        val g = montar(ctx, api)
        api.sinRed = true
        assertEquals(Hecho.Pendiente, g.repo.accion("/servicios/s3", buildJsonObject { put("accion", "empezar"); put("momento", g.repo.ahoraIso()) }, "empezar"))
        assertEquals(Hecho.Pendiente, g.repo.incidencia(mapOf("habitacion" to "h104", "destino" to "mantenimiento", "descripcion" to "Grifo"), byteArrayOf(1, 2, 3), "incidencia"))
        assertEquals(2, g.db.dao().operaciones().size)
        assertEquals(2, g.repo.enviarPendientes())      // sigue sin red: no se pierde nada
        api.sinRed = false
        assertEquals(0, g.repo.enviarPendientes())
        assertEquals(listOf("/servicios/s3", "/incidencias"), api.enviados.map { it.first })   // en orden
        assertEquals(0, g.repo.enviarPendientes())
        assertEquals(2, api.enviados.size)              // no se repite
        assertTrue("la foto de la incidencia se borra tras enviarla", java.io.File(ctx.filesDir, "pendientes").listFiles().orEmpty().isEmpty())
    }

    @Test fun conCoberturaSeEnviaAlMomento() = runBlocking {
        val api = FakeApi()
        val g = montar(ctx, api)
        assertEquals(Hecho.Enviado, g.repo.accion("/servicios/s1", buildJsonObject { put("accion", "terminar") }, "hecha"))
        assertTrue(g.db.dao().operaciones().isEmpty())
        assertNotNull(api.enviados.single().second)     // con clave de idempotencia
    }

    @Test fun sinRedSeVeLaCache() = runBlocking {
        val api = FakeApi()
        val g = montar(ctx, api)
        val primero = g.repo.hoja()
        assertTrue(!primero.deCache && primero.datos.servicios.isNotEmpty())
        api.sinRed = true
        val luego = g.repo.hoja()
        assertTrue(luego.deCache)
        assertEquals(primero.datos.servicios.size, luego.datos.servicios.size)
    }

    @Test fun direccionDelServidorSoloHttps() {
        val g = montar(ctx, FakeApi())
        assertEquals("https://pisos.hotel.es", g.repo.servidorValido("pisos.hotel.es/"))
        // La versión de pruebas permite http (servidor del PC); la de verdad no (BuildConfig.DEBUG = false)
        runCatching { g.repo.servidorValido("ftp://x") }.exceptionOrNull().let { assertTrue(it is ApiError) }
    }

    @Test fun qrDeOtraAppSeRechaza() = runBlocking {
        val g = montar(ctx, FakeApi(), vinculado = false)
        val e = runCatching { g.repo.vincularQr(QrVinculo(makeeping = 0, url = "https://x.es", codigo = "abc"), "Móvil") }.exceptionOrNull()
        assertTrue(e is ApiError)
        val c = g.repo.vincularQr(QrVinculo(1, "https://pisos.prueba.es", "codigo"), "Móvil")
        assertEquals("Lucía Pérez", c.nombre)
        assertNotNull(g.sesion.cuenta.value)
    }

    @Test fun fotoReducidaAJpeg() {
        val grande = Bitmap.createBitmap(3200, 2400, Bitmap.Config.ARGB_8888)
        val png = ByteArrayOutputStream().use { grande.compress(Bitmap.CompressFormat.PNG, 100, it); it.toByteArray() }
        val jpg = Fotos.preparar(png)!!
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(jpg, 0, jpg.size, o)
        assertTrue(maxOf(o.outWidth, o.outHeight) <= 1600)
        assertEquals(0xFF.toByte(), jpg[0]); assertEquals(0xD8.toByte(), jpg[1])   // JPEG
    }
}
