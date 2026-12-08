import sys
import types

import pytest

from app.config import Config
from app.errores import ErrorTranscripcion
from app.transcriber import WhisperTranscriptor


class Seg:
    def __init__(self, text, end):
        self.text, self.end = text, end


def instalar_falso(monkeypatch, duracion=10.0, falla=False):
    class Modelo:
        def __init__(self, *a, **k):
            Modelo.args = (a, k)

        def transcribe(self, ruta, **k):
            Modelo.kwargs = k
            if falla:
                raise RuntimeError("bad")
            return iter([Seg(" hola ", 5), Seg("", 7), Seg("mundo", 10)]), types.SimpleNamespace(duration=duracion)

    mod = types.ModuleType("faster_whisper")
    mod.WhisperModel = Modelo
    monkeypatch.setitem(sys.modules, "faster_whisper", mod)
    return Modelo


def test_transcribe_une_segmentos_y_reporta_progreso(monkeypatch):
    Modelo = instalar_falso(monkeypatch)
    prog = []
    texto = WhisperTranscriptor(Config()).transcribir("x.mp3", "auto", prog.append)
    assert texto == "hola mundo" and prog == [0.5, 0.7, 1.0]
    assert Modelo.kwargs["language"] is None
    assert Modelo.args[1]["compute_type"] == "int8"


def test_idioma_fijo(monkeypatch):
    Modelo = instalar_falso(monkeypatch)
    WhisperTranscriptor(Config()).transcribir("x.mp3", "es", lambda p: None)
    assert Modelo.kwargs["language"] == "es"


def test_audio_demasiado_largo(monkeypatch):
    instalar_falso(monkeypatch, duracion=99999)
    with pytest.raises(ErrorTranscripcion, match="minutos"):
        WhisperTranscriptor(Config()).transcribir("x.mp3", "auto", lambda p: None)


def test_audio_ilegible(monkeypatch):
    instalar_falso(monkeypatch, falla=True)
    with pytest.raises(ErrorTranscripcion, match="No se pudo leer"):
        WhisperTranscriptor(Config()).transcribir("x.mp3", "auto", lambda p: None)
