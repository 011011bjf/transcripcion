"""Transcripción con faster-whisper (carga perezosa del modelo)."""

import logging
import threading
from collections.abc import Callable
from typing import Protocol

from app.config import Config
from app.errores import ErrorTranscripcion

logger = logging.getLogger(__name__)
Progreso = Callable[[float], None]


class Transcriptor(Protocol):
    def transcribir(self, ruta: str, idioma: str, on_progreso: Progreso) -> str: ...


class WhisperTranscriptor:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._modelo = None
        self._lock = threading.Lock()

    def _obtener_modelo(self):
        with self._lock:
            if self._modelo is None:
                from faster_whisper import WhisperModel

                self._modelo = WhisperModel(
                    self._config.modelo,
                    device="cpu",
                    compute_type=self._config.compute_type,
                    cpu_threads=self._config.cpu_threads,
                )
            return self._modelo

    def transcribir(self, ruta: str, idioma: str, on_progreso: Progreso) -> str:
        modelo = self._obtener_modelo()
        try:
            segmentos, info = modelo.transcribe(
                ruta,
                language=None if idioma == "auto" else idioma,
                vad_filter=True,
                beam_size=1,
            )
        except Exception as exc:  # PyAV lanza varios tipos al decodificar
            logger.exception("Fallo al decodificar %s", ruta)
            raise ErrorTranscripcion("No se pudo leer el audio: archivo dañado o formato no válido.") from exc
        if info.duration > self._config.max_duracion_s:
            raise ErrorTranscripcion(
                f"El audio dura más de {self._config.max_duracion_s // 60} minutos."
            )
        partes: list[str] = []
        for segmento in segmentos:
            partes.append(segmento.text.strip())
            if info.duration > 0:
                on_progreso(min(segmento.end / info.duration, 1.0))
        return " ".join(p for p in partes if p)
