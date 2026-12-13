# RadioSur Shazam
```
English version after Spanish one
```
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

# RadioSur Shazam

**RadioSur Shazam** identifies songs from a radio stream and can publish track metadata and cover artwork to Icecast/Harbor and AzuraCast.

- Original application version: **2.4.4**
- Python 3.11
- ShazamIO 0.9.0
- FFmpeg included in the Docker image
- Docker Compose for reproducible deployment

> This repository is an adaptation for independent installations. It does not include credentials, backups, audio samples, or private configuration from the original deployment.

## Features

- Captures audio samples from a configured radio stream.
- Converts audio samples to WAV using FFmpeg.
- Uses Shazam to identify songs and artists.
- Downloads and publishes cover artwork and a JSON status file to the `publish/` directory.
- Updates metadata on Icecast/Harbor.
- Optionally updates AzuraCast station metadata and cover artwork through its API.

## Requirements

- Linux, Windows with Docker Desktop, or macOS with Docker Desktop.
- Docker Engine and Docker Compose v2 (`docker compose`).
- Network access from the container to the radio stream, Icecast/Harbor server, and optionally the AzuraCast API.
- Icecast/Harbor source or administrative credentials with permission to update metadata.
- An AzuraCast API key if you want to enable the optional integration.

You do not need to install Python or FFmpeg on the host machine. Both run inside the Docker container.

## Quick Installation

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/radiosur-shazam.git
cd radiosur-shazam
```

Replace `YOUR_USERNAME` with your GitHub username or organization.

### 2. Create your private configuration file

```bash
cp .env.example .env
chmod 600 .env
```

### 3. Configure the required environment variables

Edit `.env` and configure at least the following variables:

| Variable | Description |
|---|---|
| `STREAM_URL` | URL of the radio audio stream to be analyzed. |
| `HARBOR_SERVER` | Hostname or IP address of the Icecast/Harbor server, reachable from the container. |
| `HARBOR_PORT` | Icecast/Harbor HTTP administration port. |
| `HARBOR_MOUNT` | Mount point that will receive the metadata updates. |
| `HARBOR_USERNAME` | User authorized to update metadata. |
| `HARBOR_PASSWORD` | Corresponding password. |

### 4. Optional: Enable AzuraCast integration

To enable AzuraCast integration, configure these additional variables:

| Variable | Description |
|---|---|
| `AZURACAST_API_BASE` | API base URL, usually ending in `/api`. |
| `AZURACAST_STATION_ID` | Numeric ID of the station in AzuraCast. |
| `AZURACAST_API_KEY` | API key with sufficient permissions to update metadata and cover artwork. |

If all three AzuraCast variables are left empty, the integration is skipped and Harbor metadata updates remain enabled.

### 5. Build and start the service

```bash
mkdir -p work publish

# The container runs as UID 10001.
# Adjust directory ownership on Linux:
sudo chown -R 10001:10001 work publish

docker compose up -d --build
```

### 6. Check the logs

```bash
docker compose logs -f
```

## Published Files

The application writes its output files to `./publish`, mounted as `/publish` inside the container.

This directory contains the identified cover artwork and `shazam_current.json`.

If you want AzuraCast to serve these files publicly, mount or synchronize `./publish` with the public file directory of your installation.

The exact host path depends on your AzuraCast deployment. This project does not assume a specific installation path.

## Service Management

```bash
# Check service status
docker compose ps

# Follow logs
docker compose logs -f --tail=100

# Restart the service
docker compose restart

# Stop the service
docker compose down

# Rebuild after code or dependency changes
docker compose up -d --build
```

## Networking and Connectivity

Docker Compose uses the default bridge network. Therefore, the URLs configured in `.env` must be reachable from inside the container.

If AzuraCast, Icecast, or Harbor runs on another Docker network, configure an external network in `docker-compose.yml` and connect the service to that network.

Do not copy internal IP addresses from another installation. Use your own service DNS names, hostnames, or network addresses.

Make sure the Icecast/Harbor administration port is not publicly exposed without protection. Restrict access using a firewall or private network.

## Security

- Never commit `.env`, passwords, API keys, tokens, backups, or container inspection dumps.
- `.env` is excluded through `.gitignore`. Always review `git status` before running `git push`.
- Use a dedicated API key with the minimum permissions required.
- Do not expose the Icecast/Harbor administrative endpoint to the Internet without proper access controls.
- If a credential is accidentally exposed, revoke it and generate a new one. Removing it from the repository does not invalidate an exposed credential.

## Troubleshooting

**The radio stream cannot be captured**

- Check `STREAM_URL`.
- Verify that the container has network access.
- Make sure the URL provides an MP3 audio stream.

**Harbor metadata is not being updated**

- Check the server hostname, port, mount point, username, password, and Icecast/Harbor permissions.

**AzuraCast metadata is not being updated**

- Check `AZURACAST_API_BASE`, `AZURACAST_STATION_ID`, the API key, and its permissions.
- Review the container logs for additional information.

**Cover artwork is not being published**

- Make sure `./publish` is writable by the container user.
- Verify that your server's public file mount points to the correct directory.

## Development

To modify the application, edit `radiosur_shazam.py` and rebuild the container:

```bash
docker compose up -d --build
```

Python dependencies are pinned in `requirements.txt`.

If you change dependency versions, test song recognition and all integrations before publishing a new release.

## License

This project is distributed under the [MIT License](LICENSE).

See the LICENSE file for the complete license terms.

---

**Built for radio enthusiasts and developers who want to experiment, customize, and improve their own radio metadata automation.**
[LICENSE](LICENSE).
