"""API HTTP (FastAPI). Ejecutar: uvicorn app.main:app --host 0.0.0.0"""

import contextlib
import logging
import os
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import config as cfg
from app.trabajos import ID_VALIDO, Procesador, Registro, Trabajo
from app.transcriber import Transcriptor, WhisperTranscriptor

logger = logging.getLogger(__name__)
STATIC = Path(__file__).resolve().parent.parent / "static"
CHUNK = 1024 * 1024
CABECERAS_SEGURIDAD = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
}


def _hosts_con_loopback(hosts: tuple[str, ...]) -> list[str]:
    """Añade localhost/127.0.0.1 para que el healthcheck del contenedor funcione."""
    if "*" in hosts:
        return ["*"]
    return [*hosts, "localhost", "127.0.0.1"]


def _vista(t: Trabajo) -> dict:
    return {
        "id": t.id, "nombre": t.nombre, "estado": t.estado,
        "progreso": round(t.progreso, 3), "texto": t.texto, "error": t.error,
    }


def _error(codigo: int, detalle: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalle)


async def _guardar(archivo: UploadFile, destino: str, maximo: int) -> None:
    total = 0
    try:
        with open(destino, "wb") as f:
            while bloque := await archivo.read(CHUNK):
                total += len(bloque)
                if total > maximo:
                    raise _error(413, f"El archivo supera el límite de {maximo // (1024 * 1024)} MB.")
                f.write(bloque)
        if total == 0:
            raise _error(400, "El archivo está vacío.")
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(destino)
        raise


def crear_app(config: cfg.Config | None = None, transcriptor: Transcriptor | None = None) -> FastAPI:
    config = config or cfg.cargar()
    registro = Registro(ttl_s=config.ttl_resultado_s)
    procesador = Procesador(registro, transcriptor or WhisperTranscriptor(config), config.max_cola)

    @contextlib.asynccontextmanager
    async def ciclo(_: FastAPI) -> AsyncIterator[None]:
        os.makedirs(config.dir_subidas, exist_ok=True)
        procesador.iniciar()
        yield
        procesador.detener()

    app = FastAPI(lifespan=ciclo, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_hosts_con_loopback(config.hosts_permitidos))

    @app.middleware("http")
    async def cabeceras(request: Request, call_next):
        respuesta = await call_next(request)
        for k, v in CABECERAS_SEGURIDAD.items():
            respuesta.headers[k] = v
        if request.url.path.startswith("/api/"):
            respuesta.headers["Cache-Control"] = "no-store"
        return respuesta

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException):
        return JSONResponse({"detalle": exc.detail}, status_code=exc.status_code)

    @app.post("/api/transcribir", status_code=202)
    async def transcribir(archivo: UploadFile = File(...), idioma: str = Form(config.idioma_defecto)):
        extension = Path(archivo.filename or "").suffix.lower()
        if extension not in cfg.EXTENSIONES_PERMITIDAS:
            raise _error(400, "Formato no admitido. Usa: " + ", ".join(sorted(cfg.EXTENSIONES_PERMITIDAS)))
        if idioma not in cfg.IDIOMAS_PERMITIDOS:
            raise _error(400, "Idioma no soportado.")
        trabajo = registro.crear(Path(archivo.filename).name[:120])
        ruta = os.path.join(config.dir_subidas, trabajo.id + extension)
        try:
            await _guardar(archivo, ruta, config.max_bytes)
        except BaseException:
            registro.eliminar(trabajo.id)
            raise
        if not procesador.encolar(trabajo.id, ruta, idioma):
            os.remove(ruta)
            registro.eliminar(trabajo.id)
            raise _error(429, "Hay demasiados audios en cola. Inténtalo en unos minutos.")
        return {"id": trabajo.id}

    def _buscar(trabajo_id: str) -> Trabajo:
        trabajo = registro.obtener(trabajo_id) if ID_VALIDO.match(trabajo_id) else None
        if trabajo is None:
            raise _error(404, "Trabajo no encontrado o caducado.")
        return trabajo

    @app.get("/api/trabajos/{trabajo_id}")
    async def estado(trabajo_id: str):
        return _vista(_buscar(trabajo_id))

    @app.get("/api/trabajos/{trabajo_id}/texto.txt")
    async def descargar(trabajo_id: str):
        trabajo = _buscar(trabajo_id)
        if trabajo.estado != "completado":
            raise _error(409, "La transcripción aún no ha terminado.")
        nombre = Path(trabajo.nombre).stem or "transcripcion"
        seguro = "".join(c if c.isalnum() or c in "-_" else "_" for c in nombre)
        return PlainTextResponse(
            trabajo.texto,
            headers={"Content-Disposition": f'attachment; filename="{seguro}.txt"'},
        )

    @app.get("/", include_in_schema=False)
    async def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def _app_por_defecto() -> FastAPI:
    return crear_app()


app = _app_por_defecto() if os.environ.get("TRANSCRIPCION_SIN_APP") != "1" else None
