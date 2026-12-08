# Transcripción de audio a texto

Aplicación web sencilla para transcribir audio a texto **sin enviar nada a internet**: eliges un archivo,
se transcribe en tu propia máquina con [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (modelo Whisper)
y puedes copiar el texto o descargarlo como `.txt`.

- Detección automática del idioma, o elección manual (español, inglés, francés, alemán…).
- Barra de progreso mientras transcribe.
- Funciona solo con CPU (no necesita tarjeta gráfica).
- Se ejecuta en un contenedor (Podman o Docker). Interfaz web en `http://localhost:8010`.

Formatos admitidos: `mp3`, `wav`, `m4a`, `ogg`, `flac`, `webm`, `opus`, `mp4`.

## Requisitos

| Recurso | Mínimo recomendado (modelo `small`) |
|---|---|
| Contenedores | [Podman](https://podman.io/) o [Docker](https://www.docker.com/) |
| RAM libre | ~2 GB |
| Disco | ~2 GB (imagen + modelo, que se descarga la primera vez) |
| CPU | 2 núcleos con soporte AVX2 (cualquier procesador de los últimos ~10 años) |
| Internet | Solo para construir la imagen y para la primera descarga del modelo |

## Instalación y ejecución rápida

Usa `podman` o `docker` indistintamente (los comandos son los mismos).

```bash
# 1. Descargar el proyecto
git clone https://github.com/011011bjf/transcripcion.git
cd transcripcion

# 2. Construir la imagen
podman build --format docker -t transcripcion .      # con Docker: docker build -t transcripcion .

# 3. Ejecutar el contenedor
podman run -d --name transcripcion \
  -p 8010:8000 \
  -v transcripcion-modelos:/modelos \
  --tmpfs /tmp/subidas:rw,size=256m,mode=1777 \
  --memory 2g \
  transcripcion
```

Abre **http://localhost:8010**, elige un audio y pulsa *Transcribir*.

> La **primera** transcripción tarda más porque descarga el modelo (~460 MB). Se guarda en el volumen
> `transcripcion-modelos`, así que no se vuelve a descargar al reiniciar el contenedor.

### Comandos útiles

```bash
podman logs -f transcripcion        # ver registros
podman ps                           # estado (debe decir "healthy")
podman stop transcripcion           # detener
podman start transcripcion          # volver a iniciar
podman rm -f transcripcion          # borrar el contenedor (el modelo se conserva en el volumen)
podman volume rm transcripcion-modelos   # borrar también el modelo descargado
```

### Acceder desde otro equipo (por ejemplo, desde una máquina virtual)

Por defecto la app acepta cualquier nombre de host. Si la ejecutas en un servidor o VM y la abres
desde otro equipo, usa `http://IP-DEL-SERVIDOR:8010` y, para mayor seguridad, limita el acceso:

```bash
podman run -d --name transcripcion -p 8010:8000 ... \
  -e HOSTS_PERMITIDOS=192.168.1.50 \
  transcripcion
```

La aplicación **no tiene autenticación**: no la expongas a internet sin ponerle delante un proxy con contraseña
(Caddy, nginx, Traefik…) y HTTPS.

## Configuración

Se cambia con variables de entorno (`-e NOMBRE=valor`):

| Variable | Por defecto | Descripción |
|---|---|---|
| `WHISPER_MODEL` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3`. Más grande = más preciso, más lento y más RAM |
| `WHISPER_COMPUTE_TYPE` | `int8` | Precisión de cálculo en CPU. `int8` es la más ligera |
| `WHISPER_CPU_THREADS` | `2` | Hilos de CPU. Ponlo igual al número de núcleos que quieras usar |
| `WHISPER_IDIOMA` | `auto` | Idioma preseleccionado (`es`, `en`…) |
| `MAX_MB` | `100` | Tamaño máximo del archivo subido |
| `MAX_DURACION_MIN` | `60` | Duración máxima del audio |
| `HOSTS_PERMITIDOS` | `*` | Hosts que pueden usar la web, separados por comas. `localhost` siempre se permite |

### Elegir el modelo

| Modelo | Descarga | RAM aprox. | Velocidad en 2 CPU* |
|---|---|---|---|
| `base` | ~145 MB | ~0,6 GB | rápido |
| `small` (por defecto) | ~460 MB | ~1–1,5 GB | cerca de tiempo real |
| `medium` | ~1,5 GB | ~2,5–3 GB | varias veces más lento que el audio |

\*Referencia medida con un CPU Intel de 12.ª generación: un audio de 8 s tardó unos 6 s con `small`.
Tu velocidad real depende del procesador. Para usar `medium`, sube el límite `--memory` a `4g`.

Ejemplo con otro modelo y 4 hilos:

```bash
podman run -d --name transcripcion -p 8010:8000 \
  -v transcripcion-modelos:/modelos --tmpfs /tmp/subidas:rw,size=256m,mode=1777 \
  -e WHISPER_MODEL=base -e WHISPER_CPU_THREADS=4 --memory 2g transcripcion
```

## Arrancar con el sistema (Podman + systemd, opcional)

Copia [`deploy/transcripcion.container`](deploy/transcripcion.container) a `~/.config/containers/systemd/`,
ajusta `HOSTS_PERMITIDOS` y ejecuta:

```bash
systemctl --user daemon-reload
systemctl --user start transcripcion
sudo loginctl enable-linger $USER     # para que arranque sin iniciar sesión
```

## Actualizar

```bash
git pull
podman build --format docker -t transcripcion .
podman rm -f transcripcion
# y vuelve a ejecutar el comando "podman run" de arriba
```

## Desarrollo y pruebas

Requiere [uv](https://docs.astral.sh/uv/) y Python 3.12:

```bash
TRANSCRIPCION_SIN_APP=1 uv run pytest --cov=app        # PowerShell: $env:TRANSCRIPCION_SIN_APP="1"; uv run pytest --cov=app
```

Los tests usan un transcriptor falso, así que no descargan el modelo.

## Cómo funciona

`POST /api/transcribir` guarda el audio en un directorio temporal y devuelve un identificador. Un único hilo
procesa una cola de hasta 5 audios (para no agotar la RAM). La página consulta
`GET /api/trabajos/{id}` cada 2 s para mostrar el progreso, y el texto final se descarga en
`GET /api/trabajos/{id}/texto.txt`. Los audios se borran al terminar y los resultados caducan a la hora.

## Solución de problemas

| Síntoma | Solución |
|---|---|
| `Mal estado de salud` justo tras arrancar | Espera ~20 s: es el periodo de arranque |
| Error 400 al abrir la web | La IP o nombre que usas no está en `HOSTS_PERMITIDOS` |
| El contenedor se reinicia o muere | Falta RAM: usa un modelo más pequeño o sube `--memory` |
| «No se pudo leer el audio» | Archivo dañado o formato no admitido; prueba a convertirlo a `mp3` o `wav` |
| «Hay demasiados audios en cola» | Espera a que terminen los anteriores (máximo 5 en cola) |

## Notas técnicas

- `av` (PyAV) está fijado a `>=15,<17`: las versiones 17+ rompen faster-whisper 1.2.x y la 14 no tiene binarios para Linux.
- La imagen se ejecuta como usuario sin privilegios y no necesita `ffmpeg` (PyAV incluye los códecs).
