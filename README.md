# RadioSur Shazam

**RadioSur Shazam** identifica canciones de una señal de radio y puede publicar sus metadatos y portadas en Icecast/Harbor y AzuraCast.

- Versión de la aplicación de origen: **2.4.4**.
- Python 3.11.
- ShazamIO 0.9.0.
- FFmpeg instalado dentro de la imagen Docker.
- Docker Compose para una instalación reproducible.

> Este repositorio es una adaptación para instalaciones independientes. No incluye credenciales, respaldos, muestras de audio ni configuración privada de la instalación original.

## Funciones

- Captura una muestra de audio del stream configurado.
- Convierte la muestra a WAV mediante FFmpeg.
- Consulta Shazam para identificar canción e intérprete.
- Descarga y publica la portada y un JSON de estado en el directorio `publish/`.
- Actualiza metadatos en Icecast/Harbor.
- Opcionalmente actualiza metadatos y portada del streamer en AzuraCast mediante su API.

## Requisitos

- Linux, Windows con Docker Desktop o macOS con Docker Desktop.
- Docker Engine y Docker Compose v2 (`docker compose`).
- Acceso de red desde el contenedor al stream de radio, al servidor Icecast/Harbor y, opcionalmente, a la API de AzuraCast.
- Credenciales de origen/administración de Icecast/Harbor con permiso para actualizar metadatos.
- Una API key de AzuraCast si se desea activar la integración opcional.

No necesitas instalar Python ni FFmpeg en el host: ambos se ejecutan dentro del contenedor.

## Instalación rápida

1. Clona el repositorio y entra al directorio:

   ```bash
   git clone https://github.com/tu-organizacion/radiosur-shazam.git
   cd radiosur-shazam
   ```

2. Crea tu archivo privado de configuración:

   ```bash
   cp .env.example .env
   chmod 600 .env
   ```

3. Edita `.env` y configura, como mínimo:

   | Variable | Descripción |
   |---|---|
   | `STREAM_URL` | URL del stream de audio que analizará Shazam. |
   | `HARBOR_SERVER` | Host o IP del servidor Icecast/Harbor, accesible desde el contenedor. |
   | `HARBOR_PORT` | Puerto HTTP de administración de Icecast/Harbor. |
   | `HARBOR_MOUNT` | Mount point que recibirá los metadatos. |
   | `HARBOR_USERNAME` | Usuario autorizado para actualizar metadatos. |
   | `HARBOR_PASSWORD` | Contraseña correspondiente. |

4. Para activar la integración con AzuraCast, configura también:

   | Variable | Descripción |
   |---|---|
   | `AZURACAST_API_BASE` | URL base de la API, normalmente terminada en `/api`. |
   | `AZURACAST_STATION_ID` | ID numérico de la estación en AzuraCast. |
   | `AZURACAST_API_KEY` | API key con permisos suficientes para actualizar metadatos y portadas. |

   Si las tres variables de AzuraCast se dejan vacías, la integración se omite y se conserva la actualización de metadatos en Harbor.

5. Construye e inicia el servicio:

   ```bash
   mkdir -p work publish
   # El contenedor se ejecuta como UID 10001; ajusta permisos en Linux:
   sudo chown -R 10001:10001 work publish
   docker compose up -d --build
   ```

6. Consulta los registros:

   ```bash
   docker compose logs -f
   ```

## Archivos publicados

La aplicación escribe sus archivos en `./publish`, montado como `/publish` dentro del contenedor. El directorio contiene la portada identificada y `shazam_current.json`.

Si necesitas que AzuraCast sirva esos archivos públicamente, monta o sincroniza `./publish` con el directorio público de archivos de tu instalación. La ruta exacta depende de cómo instalaste AzuraCast; no se presupone ninguna ruta de host.

## Operación

```bash
# Estado
docker compose ps

# Logs
docker compose logs -f --tail=100

# Reiniciar
docker compose restart

# Detener
docker compose down

# Actualizar después de cambiar código o dependencias
docker compose up -d --build
```

## Red y conectividad

Compose usa la red bridge predeterminada. Por ello, las URLs de `.env` deben ser alcanzables desde dentro del contenedor. Si AzuraCast, Icecast o Harbor están en otra red Docker, configura una red externa en `docker-compose.yml` y conecta el servicio a esa red. No copies IP internas de otra instalación: utiliza nombres DNS de servicios, nombres de host o direcciones propias de tu entorno.

Comprueba que el puerto de administración de Icecast/Harbor no esté expuesto públicamente sin protección. Restringe su acceso mediante firewall o red privada.

## Seguridad

- Nunca subas `.env`, contraseñas, API keys, tokens, respaldos ni volcados de contenedores.
- `.env` está excluido por `.gitignore`; revisa siempre `git status` antes de hacer `git push`.
- Usa una API key dedicada y con los permisos mínimos necesarios.
- No publiques el endpoint administrativo de Icecast/Harbor en Internet sin controles de acceso.
- Si una credencial se compartió por error, revócala y genera una nueva; eliminarla del repositorio no invalida una credencial expuesta.

## Solución de problemas

- **No se puede capturar el stream:** verifica `STREAM_URL`, que el contenedor tenga acceso de red y que la URL entregue audio MP3.
- **No se actualizan metadatos en Harbor:** verifica host, puerto, mount point, usuario, contraseña y permisos del servidor Icecast/Harbor.
- **No se actualiza AzuraCast:** comprueba `AZURACAST_API_BASE`, `AZURACAST_STATION_ID`, la API key y sus permisos. Revisa los logs del contenedor.
- **No se publica la portada:** comprueba que `./publish` sea escribible por el usuario del contenedor y que el montaje público de tu servidor apunte a ese directorio.

## Desarrollo

Para modificar el código, edita `radiosur_shazam.py` y reconstruye el contenedor:

```bash
docker compose up -d --build
```

Las dependencias de Python están fijadas en `requirements.txt`. Si cambias versiones, prueba la identificación y las integraciones antes de publicar una nueva etiqueta.

## Licencia

Este proyecto se distribuye bajo la licencia [MIT](LICENSE). Consulta el archivo de licencia para conocer los términos completos.

---

# English

RadioSur Shazam listens to a configured radio stream, identifies tracks with Shazam, and can publish metadata and cover art to Icecast/Harbor and optionally AzuraCast.

See the Spanish sections above for setup details. The required configuration is `STREAM_URL`, `HARBOR_SERVER`, `HARBOR_PORT`, `HARBOR_MOUNT`, `HARBOR_USERNAME`, and `HARBOR_PASSWORD`. AzuraCast integration is optional and uses `AZURACAST_API_BASE`, `AZURACAST_STATION_ID`, and `AZURACAST_API_KEY`.

Run with Docker Compose:

```bash
cp .env.example .env
# Edit .env with your own endpoints and credentials
docker compose up -d --build
docker compose logs -f
```

Never commit `.env` or publish credentials, API keys, private infrastructure details, backups, or container inspection dumps. The project is released under the MIT License; see [LICENSE](LICENSE).
