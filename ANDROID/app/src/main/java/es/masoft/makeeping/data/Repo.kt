package es.masoft.makeeping.data

import es.masoft.makeeping.core.Cuenta
import es.masoft.makeeping.core.Sesion
import es.masoft.makeeping.net.Api
import es.masoft.makeeping.net.ApiError
import es.masoft.makeeping.net.JSON
import es.masoft.makeeping.net.Parte
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.io.File
import java.time.Instant
import java.util.UUID

/** Resultado de leer: los datos y si son de la caché porque no hay conexión. */
data class Leido<T>(val datos: T, val deCache: Boolean, val ts: Long)

/** Resultado de una acción: hecha en el servidor o guardada para enviar al volver la cobertura. */
sealed interface Hecho {
    data object Enviado : Hecho
    data object Pendiente : Hecho
}

@Serializable
private data class ParteGuardada(val nombre: String, val valor: String? = null, val archivo: String? = null, val nombreArchivo: String? = null, val tipo: String = "application/octet-stream")

/**
 * Todo lo que habla con el servidor. Las lecturas guardan su última respuesta (se ven sin cobertura); las acciones se
 * envían al momento y, si no hay conexión, quedan en cola con su clave de idempotencia y la hora real en que se hicieron.
 */
class Repo(
    private val db: AppDatabase,
    private val sesion: Sesion,
    private val archivos: File,
    /** Cómo se crea el cliente (las pruebas lo sustituyen por uno falso). */
    private val apiDe: (servidor: String, token: String?) -> Api = { s, t -> Api(s, t) },
) {
    private val dao = db.dao()
    private val envio = Mutex()

    private fun api(): Api = (sesion.cuenta.value ?: throw ApiError(401, "Este móvil no está vinculado")).let { apiDe(it.servidor, it.token) }

    private suspend fun <T> leer(clave: String, ruta: String, ser: KSerializer<T>): Leido<T> = withContext(Dispatchers.IO) {
        try {
            val json = api().get(ruta).toString()
            dao.guardar(CacheEntity(clave, json, System.currentTimeMillis()))
            Leido(JSON.decodeFromString(ser, json), false, System.currentTimeMillis())
        } catch (e: ApiError) {
            if (e.desvinculado) sesion.olvidar()
            val c = dao.cache(clave)
            if (e.sinConexion && c != null) Leido(JSON.decodeFromString(ser, c.json), true, c.ts) else throw e
        }
    }

    suspend fun yo() = leer("yo", "/yo", Yo.serializer())
    suspend fun hoja() = leer("hoja", "/hoja", Hoja.serializer())
    suspend fun incidencias() = leer("incidencias", "/incidencias", ListaIncidencias.serializer())
    suspend fun habitaciones() = leer("habitaciones", "/habitaciones", ListaHabitaciones.serializer())
    suspend fun cuadrante(mes: String) = leer("cuadrante_$mes", "/cuadrante?mes=$mes", Cuadrante.serializer())
    suspend fun avisos() = leer("avisos", "/avisos", ListaAvisos.serializer())

    fun ahoraIso(): String = Instant.now().toString()

    /** Acción JSON (estado, mensaje, cronómetro…). */
    suspend fun accion(ruta: String, cuerpo: JsonObject, descripcion: String): Hecho = withContext(Dispatchers.IO) {
        val op = OpEntity(clave = UUID.randomUUID().toString(), tipo = "json", ruta = ruta, cuerpo = cuerpo.toString(),
                          descripcion = descripcion, creado = System.currentTimeMillis())
        enviarOGuardar(op)
    }

    /** Incidencia con foto (como el parte de MASupport): la foto se copia dentro de la app hasta que se envía. */
    suspend fun incidencia(campos: Map<String, String>, foto: ByteArray?, descripcion: String): Hecho = withContext(Dispatchers.IO) {
        val clave = UUID.randomUUID().toString()
        val partes = campos.map { (k, v) -> ParteGuardada(k, valor = v) }.toMutableList()
        if (foto != null) {
            val dir = File(archivos, "pendientes/$clave").apply { mkdirs() }
            val f = File(dir, "foto.jpg").apply { writeBytes(foto) }
            partes += ParteGuardada("foto", archivo = f.absolutePath, nombreArchivo = "foto.jpg", tipo = "image/jpeg")
        }
        val op = OpEntity(clave = clave, tipo = "multipart", ruta = "/incidencias", partes = JSON.encodeToString(ListSerializer(ParteGuardada.serializer()), partes),
                          descripcion = descripcion, creado = System.currentTimeMillis())
        enviarOGuardar(op)
    }

    private suspend fun enviarOGuardar(op: OpEntity): Hecho {
        // Si ya hay cosas en cola, esta va detrás (el orden importa: «empezar» antes que «hecha»).
        if (dao.operaciones().isNotEmpty()) {
            dao.encolar(op)
            enviarPendientes()
            return if (dao.operaciones().any { it.clave == op.clave }) Hecho.Pendiente else Hecho.Enviado
        }
        return try {
            ejecutar(op)
            Hecho.Enviado
        } catch (e: ApiError) {
            if (e.sinConexion || e.codigo == -2) { dao.encolar(op); Hecho.Pendiente } else { borrarArchivos(op); throw e }
        }
    }

    private fun ejecutar(op: OpEntity) {
        val a = api()
        if (op.tipo == "multipart") {
            val partes = JSON.decodeFromString(ListSerializer(ParteGuardada.serializer()), op.partes).map { p ->
                if (p.archivo != null) Parte(p.nombre, archivo = File(p.archivo).readBytes(), nombreArchivo = p.nombreArchivo, tipo = p.tipo) else Parte(p.nombre, valor = p.valor)
            }
            a.multipart(op.ruta, partes, op.clave)
        } else {
            a.post(op.ruta, JSON.parseToJsonElement(op.cuerpo) as JsonObject, op.clave)
        }
        borrarArchivos(op)
    }

    private fun borrarArchivos(op: OpEntity) {
        if (op.tipo == "multipart") File(archivos, "pendientes/${op.clave}").deleteRecursively()
    }

    /** Envía la cola en orden. Para al primer «sin conexión». Devuelve cuántas quedan. */
    suspend fun enviarPendientes(): Int = withContext(Dispatchers.IO) {
        envio.withLock {
            for (op in dao.operaciones()) {
                try {
                    ejecutar(op)
                    dao.quitar(op.id)
                } catch (e: ApiError) {
                    if (e.sinConexion || e.codigo == -2) break
                    if (e.desvinculado) { sesion.olvidar(); break }
                    // Rechazada por el servidor (ya no se puede hacer): queda visible con su motivo para descartarla.
                    dao.fallo(op.id, e.message ?: "Error")
                }
            }
            dao.operaciones().count { it.error.isEmpty() }
        }
    }

    suspend fun descartar(op: OpEntity) = withContext(Dispatchers.IO) { borrarArchivos(op); dao.quitar(op.id) }

    fun pendientes() = dao.operacionesFlow()

    // ---- Vinculación ----------------------------------------------------------------------------------------------

    suspend fun vincularQr(qr: QrVinculo, dispositivo: String): Cuenta = withContext(Dispatchers.IO) {
        if (qr.makeeping != 1 || qr.codigo.isBlank()) throw ApiError(-1, "Este código QR no es de MAKeeping")
        val servidor = servidorValido(qr.url)
        val r = JSON.decodeFromJsonElement(RespuestaToken.serializer(),
            apiDe(servidor, null).post("/vincular", buildJsonObject { put("codigo", qr.codigo); put("dispositivo", dispositivo) }))
        Cuenta(servidor, r.token, r.usuario.nombre, r.usuario.rol).also { sesion.guardar(it) }
    }

    /** «pisos.hotel.es» → «https://pisos.hotel.es». Solo HTTPS (http solo en la de pruebas y la de demostración). */
    fun servidorValido(texto: String): String {
        var s = texto.trim().trimEnd('/')
        if (!s.contains("://")) s = "https://$s"
        val permitido = s.startsWith("https://") || (es.masoft.makeeping.BuildConfig.PERMITE_HTTP && s.startsWith("http://"))
        if (!permitido || s.substringAfter("://").isBlank() || s.substringAfter("://").contains(' ')) throw ApiError(-1, "La dirección del servidor debe empezar por https://")
        return s
    }

    suspend fun entrar(servidor: String, email: String, clave: String, codigo: String?, dispositivo: String): Cuenta = withContext(Dispatchers.IO) {
        val cuerpo = buildJsonObject {
            put("email", email); put("clave", clave); put("dispositivo", dispositivo)
            if (!codigo.isNullOrBlank()) put("codigo", codigo)
        }
        val s = servidorValido(servidor)
        val r = JSON.decodeFromJsonElement(RespuestaToken.serializer(), apiDe(s, null).post("/sesion", cuerpo))
        Cuenta(s, r.token, r.usuario.nombre, r.usuario.rol).also { sesion.guardar(it) }
    }

    suspend fun desvincular() = withContext(Dispatchers.IO) {
        runCatching { api().delete("/sesion") }
        dao.vaciarCache()
        for (op in dao.operaciones()) borrarArchivos(op)
        dao.vaciarOperaciones()
        sesion.olvidar()
    }
}
