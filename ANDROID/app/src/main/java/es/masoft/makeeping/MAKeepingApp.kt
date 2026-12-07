package es.masoft.makeeping

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import es.masoft.makeeping.trabajos.Sincronizar

class MAKeepingApp : Application() {
    override fun onCreate() {
        super.onCreate()
        getSystemService(NotificationManager::class.java)?.createNotificationChannel(
            NotificationChannel(Sincronizar.CANAL, "Avisos de MAKeeping", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Habitaciones asignadas, urgentes, averías y cambios del cuadrante"
            })
        Sincronizar.programar(this)
    }
}
