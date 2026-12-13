import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from shazamio import Shazam

STREAM_URL = os.getenv("STREAM_URL", "").strip()
HARBOR_SERVER = os.getenv("HARBOR_SERVER", "").strip()
HARBOR_PORT = int(os.getenv("HARBOR_PORT", "8115"))
HARBOR_MOUNT = os.getenv("HARBOR_MOUNT", "/radio.mp3")
DJ_USERNAME = os.getenv("HARBOR_USERNAME", "").strip()
DJ_PASSWORD = os.environ.get("HARBOR_PASSWORD", "")
FFMPEG_EXE = os.getenv("FFMPEG_EXE", "/usr/bin/ffmpeg")
PUBLIC_DIR = Path(os.getenv("PUBLIC_DIR", "/publish"))
WORK_DIR = Path(os.getenv("WORK_DIR", "/work"))

AZURACAST_API_BASE = os.getenv("AZURACAST_API_BASE", "").rstrip("/")
AZURACAST_STATION_ID = os.getenv("AZURACAST_STATION_ID", "").strip()
AZURACAST_API_URL = (
    f"{AZURACAST_API_BASE}/station/{AZURACAST_STATION_ID}/nowplaying/update"
    if AZURACAST_API_BASE and AZURACAST_STATION_ID else ""
)
AZURACAST_FILES_URL = (
    f"{AZURACAST_API_BASE}/station/{AZURACAST_STATION_ID}/files"
    if AZURACAST_API_BASE and AZURACAST_STATION_ID else ""
)
AZURACAST_ART_URL = (
    f"{AZURACAST_API_BASE}/station/{AZURACAST_STATION_ID}/art"
    if AZURACAST_API_BASE and AZURACAST_STATION_ID else ""
)
AZURACAST_API_KEY = os.getenv("AZURACAST_API_KEY", "").strip()
AZURACAST_CARRIER_PATH = "shazam-art-carrier.mp3"
AZURACAST_MEDIA_ID = None

AUDIO_FILE = WORK_DIR / "muestra_shazam.wav"
AUDIO_SECONDS = 12
INTERVAL_SECONDS = 20
CONFIRMATIONS_REQUIRED = 1
CONNECTION_RETRY_SECONDS = 5
SHAZAM_TIMEOUT_SECONDS = 120
MAX_COVER_BYTES = 8 * 1024 * 1024
COVER_TIMEOUT_SECONDS = 15
USER_AGENT = "RadioSur-Shazam-Server/2.4.4"


def load_credentials():
    if not DJ_USERNAME or not DJ_PASSWORD:
        raise RuntimeError(
            "Faltan HARBOR_USERNAME o HARBOR_PASSWORD en el archivo .env"
        )
    raw_auth = f"{DJ_USERNAME}:{DJ_PASSWORD}".encode("utf-8")
    return "Basic " + base64.b64encode(raw_auth).decode("ascii")


def capture_audio():
    ffmpeg = shutil.which(FFMPEG_EXE) if "/" not in FFMPEG_EXE else FFMPEG_EXE
    if not ffmpeg or not Path(ffmpeg).is_file():
        raise RuntimeError(f"No se encontró FFmpeg en {FFMPEG_EXE}")

    WORK_DIR.mkdir(parents=True, exist_ok=True)

    request = urllib.request.Request(
        STREAM_URL,
        headers={"User-Agent": USER_AGENT},
    )

    started = time.monotonic()
    audio_data = bytearray()

    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            if response.status != 200:
                raise RuntimeError(f"Icecast respondió HTTP {response.status}")

            content_type = response.headers.get_content_type().lower()
            if content_type != "audio/mpeg":
                raise RuntimeError(
                    f"Tipo de audio inesperado desde Icecast: {content_type}"
                )

            while time.monotonic() - started < AUDIO_SECONDS:
                try:
                    chunk = response.read1(8192)
                except TimeoutError:
                    if time.monotonic() - started >= AUDIO_SECONDS:
                        break
                    raise

                if not chunk:
                    break

                audio_data.extend(chunk)

    except Exception as error:
        raise RuntimeError(
            f"No se pudo capturar el audio local de estación 2: {error}"
        ) from error

    elapsed = time.monotonic() - started
    received = len(audio_data)

    if received < 30000:
        raise RuntimeError(
            f"Muestra MP3 insuficiente: {received} bytes en {elapsed:.1f}s"
        )

    print(
        f"Audio estación 2 recibido: {received} bytes en {elapsed:.1f}s",
        flush=True,
    )

    AUDIO_FILE.unlink(missing_ok=True)

    command = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "mp3", "-i", "pipe:0",
        "-t", str(AUDIO_SECONDS),
        "-vn", "-ac", "1", "-ar", "44100",
        "-c:a", "pcm_s16le", "-f", "wav", str(AUDIO_FILE),
    ]

    try:
        result = subprocess.run(
            command,
            input=bytes(audio_data),
            capture_output=True,
            timeout=AUDIO_SECONDS + 25,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            f"FFmpeg excedió {AUDIO_SECONDS + 25} segundos"
        ) from error

    if result.returncode:
        detail = (
            result.stderr or result.stdout or b"Sin detalle"
        ).decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"FFmpeg falló: {detail[-1500:]}")

    if not AUDIO_FILE.is_file():
        raise RuntimeError("FFmpeg no generó el WAV")

    size = AUDIO_FILE.stat().st_size
    with AUDIO_FILE.open("rb") as stream:
        header = stream.read(12)

    if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
        raise RuntimeError("La captura no es un WAV válido")

    if size < 100000:
        raise RuntimeError(f"Muestra WAV insuficiente: {size} bytes")

    return size

def update_metadata(song, auth_header):
    params = urllib.parse.urlencode({
        "mount": HARBOR_MOUNT,
        "mode": "updinfo",
        "song": song,
    })
    url = f"http://{HARBOR_SERVER}:{HARBOR_PORT}/admin/metadata?{params}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": auth_header,
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read().decode("utf-8", errors="replace")
        if response.status != 200:
            raise RuntimeError(f"Harbor respondió HTTP {response.status}")
        if "Updated metadatas" not in body:
            raise RuntimeError(f"Harbor no confirmó la actualización: {body}")
        return body.strip()


def azuracast_request(url, data=None, content_type=None, method=None):
    headers = {
        "X-API-Key": AZURACAST_API_KEY,
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(
        url, data=data, headers=headers, method=method
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"AzuraCast {method or 'GET'} {url} respondió HTTP "
            f"{exc.code}: {detail[:2000]}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"TIMEOUT/ERROR DE CONEXIÓN AzuraCast "
            f"{method or 'GET'} {url}: {exc.reason}"
        ) from exc

def find_carrier_media_id(data):
    found = []

    def walk(value):
        if isinstance(value, dict):
            path = str(value.get("path") or value.get("name") or value.get("title") or "")
            if path.rsplit("/", 1)[-1] == AZURACAST_CARRIER_PATH:
                media_id = value.get("id")
                if media_id is not None:
                    found.append(str(media_id))
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(data)
    return found[0] if found else None


def list_azuracast_files():
    status, body = azuracast_request(AZURACAST_FILES_URL)
    data = json.loads(body.decode("utf-8"))
    if status != 200:
        raise RuntimeError(f"Listado de medios AzuraCast HTTP {status}")
    return data


def create_carrier_mp3():
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    carrier_file = WORK_DIR / AZURACAST_CARRIER_PATH
    command = [
        FFMPEG_EXE, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", "2", "-q:a", "9", "-acodec", "libmp3lame",
        str(carrier_file),
    ]
    result = subprocess.run(command, capture_output=True, timeout=20, check=False)
    if result.returncode != 0 or not carrier_file.is_file():
        detail = (result.stderr or b"Sin detalle").decode("utf-8", errors="replace")
        raise RuntimeError(f"No se pudo crear MP3 auxiliar: {detail[-800:]}")
    return carrier_file


def ensure_azuracast_carrier():
    if not AZURACAST_API_KEY:
        raise RuntimeError("Falta AZURACAST_API_KEY")

    current = list_azuracast_files()
    media_id = find_carrier_media_id(current)
    if media_id:
        print(f"MEDIO AUXILIAR ENCONTRADO EN AZURACAST. ID: {media_id}", flush=True)
        return media_id

    carrier_file = create_carrier_mp3()
    boundary = f"----RadioSurShazam{uuid.uuid4().hex}"
    file_bytes = carrier_file.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{AZURACAST_CARRIER_PATH}"\r\n'
        "Content-Type: audio/mpeg\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("ascii")

    status, response_body = azuracast_request(
        AZURACAST_FILES_URL,
        data=body,
        content_type=f"multipart/form-data; boundary={boundary}",
        method="POST",
    )
    result = json.loads(response_body.decode("utf-8")) if response_body else {}
    if status < 200 or status >= 300 or result.get("success") is False:
        raise RuntimeError(f"No se pudo registrar el medio auxiliar: {result}")

    current = list_azuracast_files()
    media_id = find_carrier_media_id(current)
    if not media_id:
        raise RuntimeError(
            "AzuraCast recibió la carga, pero no se encontró el ID numérico del medio auxiliar en la biblioteca."
        )
    print(f"MEDIO AUXILIAR CREADO EN AZURACAST. ID: {media_id}", flush=True)
    return media_id

def get_current_streamer_id():
    status, body = azuracast_request(
        f"{AZURACAST_API_BASE}/nowplaying/{AZURACAST_STATION_ID}"
    )
    nowplaying = json.loads(body.decode("utf-8"))
    live = nowplaying.get("live") or {}

    if live.get("is_live") is not True:
        print("PORTADA OMITIDA: no hay transmisión en vivo.", flush=True)
        return None

    streamer_name = str(live.get("streamer_name") or "").strip()
    if not streamer_name:
        print("PORTADA OMITIDA: no se informó el streamer.", flush=True)
        return None

    status, body = azuracast_request(
        f"{AZURACAST_API_BASE}/station/{AZURACAST_STATION_ID}/streamers"
    )
    streamers = json.loads(body.decode("utf-8"))

    matches = [
        item for item in streamers
        if str(item.get("display_name") or "").strip().casefold()
        == streamer_name.casefold()
    ]

    if len(matches) != 1 or matches[0].get("id") is None:
        print(
            f"PORTADA OMITIDA: no se resolvió un ID único para "
            f"'{streamer_name}'. Coincidencias: {len(matches)}",
            flush=True,
        )
        return None

    streamer_id = matches[0]["id"]
    print(
        f"STREAMER EN VIVO: {streamer_name} (ID {streamer_id})",
        flush=True,
    )
    return streamer_id


def update_azuracast_cover(cover_data, extension):
    content_types = {
        ".jpg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    content_type = content_types.get(extension)
    if not content_type:
        raise RuntimeError(f"Formato de portada no soportado: {extension}")

    streamer_id = get_current_streamer_id()
    if streamer_id is None:
        return "PORTADA OMITIDA: no se identificó un streamer en vivo."

    boundary = f"----RadioSurShazam{uuid.uuid4().hex}"
    filename = f"shazam_current{extension}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + cover_data + f"\r\n--{boundary}--\r\n".encode("ascii")

    url = (
        f"{AZURACAST_API_BASE}/station/{AZURACAST_STATION_ID}/streamer/"
        f"{urllib.parse.quote(str(streamer_id), safe='')}/art"
    )
    status, response_body = azuracast_request(
        url,
        data=body,
        content_type=f"multipart/form-data; boundary={boundary}",
        method="POST",
    )
    text = response_body.decode("utf-8", errors="replace")
    result = json.loads(text) if text.startswith("{") else {}
    if status < 200 or status >= 300 or result.get("success") is False:
        raise RuntimeError(f"AzuraCast rechazó la portada HTTP {status}: {text}")
    return f"Streamer {streamer_id}: {text or f'HTTP {status}'}"


def update_azuracast_metadata(recognized):
    fields = {
        "artist": recognized["artist"],
        "title": recognized["title"],
    }

    payload = urllib.parse.urlencode(fields).encode("utf-8")
    request = urllib.request.Request(
        AZURACAST_API_URL,
        data=payload,
        headers={
            "X-API-Key": AZURACAST_API_KEY,
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=15) as response:
        body = response.read().decode("utf-8", errors="replace")
        result = json.loads(body)
        if response.status != 200 or result.get("success") is not True:
            raise RuntimeError(f"AzuraCast no confirmó la actualización: {body}")
        return body


def extract_cover_url(track):
    if isinstance(track, dict):
        images = track.get("images")
        candidates = []
        if isinstance(images, dict):
            candidates.extend([
                images.get("coverarthq"),
                images.get("coverart"),
                images.get("background"),
            ])
        share = track.get("share")
        if isinstance(share, dict):
            candidates.append(share.get("image"))
    else:
        candidates = [getattr(track, "photo_url", None)]

    for candidate in candidates:
        if isinstance(candidate, str):
            parsed = urllib.parse.urlparse(candidate.strip())
            if parsed.scheme == "https" and parsed.netloc:
                return candidate.strip()
    return None


def download_cover(cover_url):
    request = urllib.request.Request(
        cover_url, headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=COVER_TIMEOUT_SECONDS) as response:
        if response.status != 200:
            raise RuntimeError(f"Portada respondió HTTP {response.status}")
        content_type = response.headers.get_content_type().lower()
        if content_type not in ("image/jpeg", "image/png", "image/webp"):
            raise RuntimeError(f"Tipo de portada no permitido: {content_type}")
        data = response.read(MAX_COVER_BYTES + 1)

    if not data or len(data) > MAX_COVER_BYTES:
        raise RuntimeError("Portada vacía o superior a 8 MB")

    signatures = {
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": (
            len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
        ),
    }
    if not signatures.get(content_type, False):
        raise RuntimeError("El contenido no coincide con el formato declarado")

    extension = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }[content_type]
    return data, extension


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def publish_cover(cover_data, extension, recognized):
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    image_name = f"shazam_current{extension}"
    image_path = PUBLIC_DIR / image_name
    atomic_write(image_path, cover_data)

    metadata = {
        "artist": recognized["artist"],
        "title": recognized["title"],
        "song": recognized["song"],
        "key": recognized["key"],
        "cover": image_name,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }
    metadata_path = PUBLIC_DIR / "shazam_current.json"
    encoded = json.dumps(metadata, ensure_ascii=False, indent=2).encode("utf-8")
    atomic_write(metadata_path, encoded)
    return image_name


async def recognize_song(shazam):
    audio_size = await asyncio.to_thread(capture_audio)
    print(f"Muestra capturada: {audio_size} bytes", flush=True)
    print("========================================", flush=True)
    print("Consultando Shazam...", flush=True)

    try:
        result = await asyncio.wait_for(
            shazam.recognize(str(AUDIO_FILE)),
            timeout=SHAZAM_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        print(f"TIMEOUT SHAZAM: {SHAZAM_TIMEOUT_SECONDS}s", flush=True)
        return None

    if isinstance(result, dict):
        track = result.get("track")
        matches = result.get("matches", [])
        if not matches or not isinstance(track, dict):
            print(
                "RESPUESTA SHAZAM SIN COINCIDENCIAS: "
                + json.dumps(result, ensure_ascii=False, default=str)[:2500],
                flush=True,
            )
            return None
        title = track.get("title")
        artist = track.get("subtitle")
    else:
        track = getattr(result, "track", None)
        if track is None:
            print(
                f"RESPUESTA SHAZAM SIN TRACK: {str(result)[:1500]}",
                flush=True,
            )
            return None
        title = getattr(track, "title", None)
        artist = getattr(track, "subtitle", None)

    if not isinstance(title, str) or not isinstance(artist, str):
        print("RESPUESTA SHAZAM SIN TITULO/ARTISTA", flush=True)
        return None

    title, artist = title.strip(), artist.strip()
    if not title or not artist:
        return None

    return {
        "title": title,
        "artist": artist,
        "song": f"{artist} - {title}",
        "key": f"{artist.casefold()}|{title.casefold()}",
        "cover_url": extract_cover_url(track),
    }


async def main():
    global AZURACAST_MEDIA_ID
    print("================================================", flush=True)
    print(" RADIO SUR - SHAZAM SERVER 2.4.4", flush=True)
    print("================================================", flush=True)
    print(f"Stream: {STREAM_URL}", flush=True)
    print(f"Harbor: {HARBOR_SERVER}:{HARBOR_PORT}{HARBOR_MOUNT}", flush=True)
    print(f"Publicación: {PUBLIC_DIR}", flush=True)
    print(f"FFmpeg: {FFMPEG_EXE}", flush=True)

    required = {
        "STREAM_URL": STREAM_URL,
        "HARBOR_SERVER": HARBOR_SERVER,
        "HARBOR_USERNAME": DJ_USERNAME,
        "HARBOR_PASSWORD": DJ_PASSWORD,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError("Faltan variables obligatorias: " + ", ".join(missing))
    if AZURACAST_API_KEY and (not AZURACAST_API_BASE or not AZURACAST_STATION_ID):
        raise RuntimeError(
            "AZURACAST_API_KEY requiere AZURACAST_API_BASE y AZURACAST_STATION_ID"
        )

    auth_header = load_credentials()
    candidate_key = None
    candidate_count = 0
    last_published = None

    async with Shazam() as shazam:
        while True:
            try:
                recognized = await recognize_song(shazam)
                if recognized is None:
                    print("Shazam no identificó una canción.", flush=True)
                    candidate_key = None
                    candidate_count = 0
                else:
                    song = recognized["song"]
                    key = recognized["key"]
                    print(f"Identificada: {song}", flush=True)

                    if key == last_published:
                        print("Canción ya publicada. Sin cambios.", flush=True)
                        candidate_key = key
                        candidate_count = CONFIRMATIONS_REQUIRED
                    elif key == candidate_key:
                        candidate_count += 1
                        print(
                            f"Confirmación consecutiva: "
                            f"{candidate_count}/{CONFIRMATIONS_REQUIRED}",
                            flush=True,
                        )
                    else:
                        candidate_key = key
                        candidate_count = 1
                        print("Primera identificación.", flush=True)

                    if key != last_published and candidate_count >= CONFIRMATIONS_REQUIRED:
                        cover_data = None
                        extension = None
                        if recognized["cover_url"]:
                            try:
                                cover_data, extension = await asyncio.to_thread(
                                    download_cover, recognized["cover_url"]
                                )
                                image_name = await asyncio.to_thread(
                                    publish_cover, cover_data, extension, recognized
                                )
                                print(
                                    f"PORTADA Y JSON PUBLICADOS: {image_name}",
                                    flush=True,
                                )
                            except Exception as cover_error:
                                print(
                                    "ERROR DE PORTADA (no afecta metadatos): "
                                    f"{type(cover_error).__name__}: {cover_error}",
                                    flush=True,
                                )
                        else:
                            print("Shazam no devolvió portada reconocible.", flush=True)

                        print("Enviando metadatos a Harbor...", flush=True)
                        response = await asyncio.to_thread(
                            update_metadata, song, auth_header
                        )
                        print(f"METADATOS ACTUALIZADOS: {song}", flush=True)
                        print(f"Respuesta Harbor: {response}", flush=True)
                        azuracast_ok = not AZURACAST_API_KEY
                        if AZURACAST_API_KEY:
                            try:
                                if cover_data is not None:
                                    art_response = await asyncio.to_thread(
                                        update_azuracast_cover,
                                        cover_data,
                                        extension,
                                    )
                                    print(
                                        f"PORTADA ACTUALIZADA EN AZURACAST: {art_response}",
                                        flush=True,
                                    )

                                api_response = await asyncio.to_thread(
                                    update_azuracast_metadata,
                                    recognized,
                                )
                                print(f"AZURACAST ACTUALIZADO: {api_response}", flush=True)
                                azuracast_ok = True
                            except Exception as api_error:
                                print(
                                    "ERROR ACTUALIZANDO AZURACAST: "
                                    f"{type(api_error).__name__}: {api_error}",
                                    flush=True,
                                )
                        else:
                            print("AZURACAST OMITIDO: falta AZURACAST_API_KEY.", flush=True)

                        if azuracast_ok:
                            last_published = key
                        else:
                            print(
                                "REINTENTO PENDIENTE: AzuraCast no confirmó la actualización.",
                                flush=True,
                            )


            except Exception as error:
                print(
                    f"ERROR EN CICLO: {type(error).__name__}: {error}",
                    flush=True,
                )
                print(
                    f"Reintentando en {CONNECTION_RETRY_SECONDS} segundos.",
                    flush=True,
                )
                await asyncio.sleep(CONNECTION_RETRY_SECONDS)
                continue

            await asyncio.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Automatizador detenido.", flush=True)
    except Exception as error:
        print(f"ERROR FATAL: {type(error).__name__}: {error}", flush=True)
        raise

