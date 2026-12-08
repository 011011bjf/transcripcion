from app.errores import ErrorTranscripcion
from fastapi.testclient import TestClient

from app.main import crear_app
from tests.conftest import TranscriptorFalso, esperar


def subir(cliente, nombre="a.mp3", datos=b"audio", idioma="auto"):
    return cliente.post(
        "/api/transcribir", files={"archivo": (nombre, datos)}, data={"idioma": idioma}
    )


def test_flujo_completo_y_descarga_txt(cliente, falso):
    r = subir(cliente, idioma="es")
    assert r.status_code == 202
    tid = r.json()["id"]
    datos = esperar(cliente, tid)
    assert datos["estado"] == "completado" and datos["texto"] == "hola mundo"
    assert falso.llamadas[0][1] == "es"
    txt = cliente.get(f"/api/trabajos/{tid}/texto.txt")
    assert txt.status_code == 200 and txt.text == "hola mundo"
    assert "attachment" in txt.headers["content-disposition"]


def test_borra_el_audio_temporal(cliente, config, falso):
    esperar(cliente, subir(cliente).json()["id"])
    import os
    assert os.listdir(config.dir_subidas) == []


def test_rechaza_extension_invalida(cliente):
    r = subir(cliente, nombre="a.txt")
    assert r.status_code == 400 and "formato" in r.json()["detalle"].lower()


def test_rechaza_archivo_demasiado_grande(cliente):
    r = subir(cliente, datos=b"x" * 2048)
    assert r.status_code == 413


def test_rechaza_idioma_invalido(cliente):
    assert subir(cliente, idioma="zz").status_code == 400


def test_rechaza_archivo_vacio(cliente):
    assert subir(cliente, datos=b"").status_code == 400


def test_error_de_transcripcion_se_reporta(config):
    falso = TranscriptorFalso(error=ErrorTranscripcion("audio dañado"))
    with TestClient(crear_app(config, falso)) as c:
        datos = esperar(c, subir(c).json()["id"])
    assert datos["estado"] == "error" and datos["error"] == "audio dañado"


def test_error_inesperado_no_filtra_detalles(config):
    falso = TranscriptorFalso(error=RuntimeError("secreto interno"))
    with TestClient(crear_app(config, falso)) as c:
        datos = esperar(c, subir(c).json()["id"])
    assert datos["estado"] == "error" and "secreto" not in datos["error"]


def test_trabajo_inexistente_o_id_invalido(cliente):
    assert cliente.get("/api/trabajos/" + "a" * 32).status_code == 404
    assert cliente.get("/api/trabajos/../etc").status_code in (404, 422)
    assert cliente.get("/api/trabajos/zzz").status_code == 404


def test_txt_de_trabajo_no_terminado_da_409(config):
    import threading
    bloqueo = threading.Event()

    class Lento(TranscriptorFalso):
        def transcribir(self, ruta, idioma, on_progreso):
            bloqueo.wait(3)
            return "x"

    with TestClient(crear_app(config, Lento())) as c:
        tid = subir(c).json()["id"]
        assert c.get(f"/api/trabajos/{tid}/texto.txt").status_code == 409
        bloqueo.set()
        esperar(c, tid)


def test_cola_llena_devuelve_429(config):
    import threading
    bloqueo = threading.Event()

    class Lento(TranscriptorFalso):
        def transcribir(self, ruta, idioma, on_progreso):
            bloqueo.wait(3)
            return "x"

    with TestClient(crear_app(config, Lento())) as c:
        codigos = [subir(c).status_code for _ in range(6)]
        bloqueo.set()
    assert 429 in codigos and codigos[0] == 202


def test_host_no_permitido(config, falso):
    from dataclasses import replace
    cfg = replace(config, hosts_permitidos=("192.168.127.130",))
    with TestClient(crear_app(cfg, falso), base_url="http://evil.example") as c:
        assert c.get("/").status_code == 400


def test_cabeceras_de_seguridad_e_index(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert cliente.get("/api/trabajos/" + "a" * 32).headers["cache-control"] == "no-store"


def test_loopback_siempre_permitido_para_healthcheck(config, falso):
    from dataclasses import replace
    cfg = replace(config, hosts_permitidos=("192.168.127.130",))
    with TestClient(crear_app(cfg, falso), base_url="http://127.0.0.1") as c:
        assert c.get("/").status_code == 200
