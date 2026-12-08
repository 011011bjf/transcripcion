import time

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.errores import ErrorTranscripcion
from app.main import crear_app


class TranscriptorFalso:
    def __init__(self, texto="hola mundo", error=None):
        self.texto, self.error, self.llamadas = texto, error, []

    def transcribir(self, ruta, idioma, on_progreso):
        self.llamadas.append((ruta, idioma))
        on_progreso(0.5)
        if self.error:
            raise self.error
        return self.texto


@pytest.fixture
def config(tmp_path):
    return Config(dir_subidas=str(tmp_path / "subidas"), max_bytes=1024, max_cola=2)


@pytest.fixture
def falso():
    return TranscriptorFalso()


@pytest.fixture
def cliente(config, falso):
    with TestClient(crear_app(config, falso), base_url="http://testserver") as c:
        yield c


def esperar(cliente, trabajo_id, estados=("completado", "error"), tope=5.0):
    fin = time.time() + tope
    while time.time() < fin:
        datos = cliente.get(f"/api/trabajos/{trabajo_id}").json()
        if datos["estado"] in estados:
            return datos
        time.sleep(0.02)
    raise AssertionError("tiempo agotado")


__all__ = ["ErrorTranscripcion", "esperar"]
