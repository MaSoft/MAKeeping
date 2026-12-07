# MAKeeping

**Software libre y gratuito desarrollado por [Masoft.es](https://masoft.es)** · Licencia [MIT](LICENSE) · Versión 0.3.0

Gestión del **departamento de pisos (housekeeping)** para hoteles con plantilla propia y para empresas externas de
limpieza: habitaciones, reparto del día, revisión, recepción, incidencias, cuadrante de turnos con optimizador de
descansos, ausencias y vacaciones, control horario y app Android para el personal.

Vídeo, capturas, presentación y manuales: **https://masoft.es/makeeping.html**

## Qué hace

- **Habitaciones**: el estado de todo el hotel planta por planta (ocupada, vacía sucia, en limpieza, limpia sin
  revisar, lista o bloqueada), con el tipo de servicio y quién la lleva.
- **Reparto del día** en segundos: se escriben las salidas y llegadas o se importa el listado de recepción (Excel o
  CSV). Bloques seguidos por planta o sección, **tope diario** por persona y minutos solo como referencia, nunca como
  cronómetro.
- **Hoja de la camarera** en el móvil: elige su orden, «necesita más tiempo», no molestar, rechaza el servicio y
  notas de recepción.
- **Revisión** con lista de comprobación y devolución con motivo; al darla por buena, recepción sabe que está lista.
- **Recepción** dentro de MAKeeping: salidas, llegadas con hora y prioridad y vacías listas para vender.
- **Incidencias** con foto sin ubicación; «fuera de orden» bloquea la habitación. Objetos olvidados.
- **Cuadrante mensual** con un optimizador que busca el máximo descanso posible respetando descansos, horas entre
  jornadas y cobertura mínima; publicar avisa a cada persona. **Ausencias y vacaciones** con aviso de cobertura.
- **Salud laboral**: informe trimestral de carga de trabajo; las mediciones de tiempo, solo agregadas.
- **Control horario** (art. 34.9 del Estatuto de los Trabajadores) con registro encadenado y exportación a Excel.
- **App Android** que se vincula con un código QR y funciona sin cobertura.

## Seguridad

- Multiempresa con aislamiento en el código y en **PostgreSQL con Row Level Security**; la aplicación se conecta con
  un usuario sin privilegio para saltárselo.
- Doble factor, bloqueo tras intentos fallidos, permisos por puesto, protección CSRF, política de contenidos estricta
  (sin scripts ni estilos en línea) y registro de actividad.
- Sin localización del móvil y fotos sin metadatos.

## Estructura

| Carpeta | Contenido |
|---|---|
| `servidor/` | Aplicación FastAPI (Python 3.12) con plantillas Jinja2 y htmx, migraciones Alembic, scripts de demostración y pruebas |
| `ANDROID/` | App Android del personal (Kotlin y Jetpack Compose) |
| `paquete/` | Instalador para cualquier Linux (`makeeping.sh`) e instalación en Windows con WSL2 |
| `herramientas/` | Generadores de los manuales, la ficha técnica y la presentación |

Manuales en la raíz: `manual_MAKeeping.html` (completo) y los de cada perfil (dirección, gobernanta, recepción,
personal y superadministrador). Ficha técnica: `ficha_MAKeeping.html`. Presentación: `presentacion_MAKeeping.html`
(también en PDF).

## Puesta en marcha

Necesita un equipo Linux x86_64 (físico, virtual o VPS) con 4 GB de memoria y 20 GB libres. Docker, PostgreSQL,
Redis y Caddy van incluidos en el paquete.

```bash
docker build -t makeeping-app:0.3.0 servidor
bash paquete/construir_paquete.sh      # monta makeeping-<versión>.tar.gz
tar xzf makeeping-<versión>.tar.gz
cd makeeping-<versión>
sudo ./makeeping.sh instalar           # pregunta dominio, certificados y superadministrador
```

En Windows: `paquete/INSTALAR_EN_WINDOWS.bat` (WSL2). La guía completa está en
`paquete/GUIA_INSTALACION_MAKeeping.html`.

Desarrollo y pruebas (necesitan PostgreSQL real; `PRUEBAS.bat` lo crea en Docker):

```bash
cd servidor
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
pytest
```

## Licencia

MIT: se puede usar, copiar, modificar y distribuir libremente, también con fines comerciales, conservando el aviso
de copyright. Se ofrece **tal cual, sin garantías ni soporte**; su uso es responsabilidad de quien lo utiliza. Lea
el aviso legal de https://masoft.es/legal.html.
