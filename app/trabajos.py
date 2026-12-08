"""Registro de trabajos (estado inmutable) y cola con un único trabajador."""

import logging
import os
import queue
import re
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from app.errores import ErrorTranscripcion
from app.transcriber import Transcriptor

logger = logging.getLogger(__name__)

ID_VALIDO = re.compile(r"^[0-9a-f]{32}$")
Estado = Literal["en_cola", "procesando", "completado", "error"]
MENSAJE_ERROR_GENERICO = "Error interno al transcribir el audio."


@dataclass(frozen=True)
class Trabajo:
    id: str
    nombre: str
    creado: float
    estado: Estado = "en_cola"
    progreso: float = 0.0
    texto: str = ""
    error: str = ""


class Registro:
    def __init__(self, ttl_s: float = 3600.0, reloj: Callable[[], float] = time.monotonic) -> None:
        self._ttl, self._reloj = ttl_s, reloj
        self._trabajos: dict[str, Trabajo] = {}
        self._lock = threading.Lock()

    def crear(self, nombre: str) -> Trabajo:
        trabajo = Trabajo(id=uuid.uuid4().hex, nombre=nombre, creado=self._reloj())
        with self._lock:
            self._trabajos[trabajo.id] = trabajo
        return trabajo

    def obtener(self, trabajo_id: str) -> Trabajo | None:
        with self._lock:
            return self._trabajos.get(trabajo_id)

    def actualizar(self, trabajo_id: str, **cambios) -> Trabajo | None:
        if "progreso" in cambios:
            cambios["progreso"] = max(0.0, min(float(cambios["progreso"]), 1.0))
        with self._lock:
            actual = self._trabajos.get(trabajo_id)
            if actual is None:
                return None
            nuevo = replace(actual, **cambios)
            self._trabajos[trabajo_id] = nuevo
            return nuevo

    def eliminar(self, trabajo_id: str) -> None:
        with self._lock:
            self._trabajos.pop(trabajo_id, None)

    def limpiar(self) -> None:
        limite = self._reloj() - self._ttl
        with self._lock:
            caducados = [
                i for i, t in self._trabajos.items()
                if t.creado < limite and t.estado in ("completado", "error")
            ]
            for i in caducados:
                del self._trabajos[i]


class Procesador:
    """Cola acotada; un solo hilo transcribe (la RAM de la VM no admite más)."""

    def __init__(self, registro: Registro, transcriptor: Transcriptor, max_cola: int) -> None:
        self._registro, self._transcriptor = registro, transcriptor
        self._cola: queue.Queue[tuple[str, str, str] | None] = queue.Queue(maxsize=max_cola)
        self._hilo = threading.Thread(target=self._bucle, daemon=True, name="transcriptor")

    def iniciar(self) -> None:
        self._hilo.start()

    def detener(self) -> None:
        try:
            self._cola.put_nowait(None)
        except queue.Full:
            pass

    def encolar(self, trabajo_id: str, ruta: str, idioma: str) -> bool:
        try:
            self._cola.put_nowait((trabajo_id, ruta, idioma))
            return True
        except queue.Full:
            return False

    def _bucle(self) -> None:
        while (item := self._cola.get()) is not None:
            self._procesar(*item)
            self._registro.limpiar()

    def _procesar(self, trabajo_id: str, ruta: str, idioma: str) -> None:
        self._registro.actualizar(trabajo_id, estado="procesando")
        try:
            texto = self._transcriptor.transcribir(
                ruta, idioma, lambda p: self._registro.actualizar(trabajo_id, progreso=p)
            )
            self._registro.actualizar(trabajo_id, estado="completado", progreso=1.0, texto=texto)
        except ErrorTranscripcion as exc:
            self._registro.actualizar(trabajo_id, estado="error", error=str(exc))
        except Exception:
            logger.exception("Fallo inesperado en el trabajo %s", trabajo_id)
            self._registro.actualizar(trabajo_id, estado="error", error=MENSAJE_ERROR_GENERICO)
        finally:
            try:
                os.remove(ruta)
            except OSError:
                logger.warning("No se pudo borrar %s", ruta)
