import pytest

from app.config import cargar


def test_valores_por_defecto():
    c = cargar({})
    assert (c.modelo, c.idioma_defecto, c.max_bytes) == ("small", "auto", 100 * 1024 * 1024)


def test_lee_variables_de_entorno():
    c = cargar({"WHISPER_MODEL": "base", "MAX_MB": "5", "HOSTS_PERMITIDOS": "a, b"})
    assert c.modelo == "base" and c.max_bytes == 5 * 1024 * 1024
    assert c.hosts_permitidos == ("a", "b")


@pytest.mark.parametrize(
    "env", [{"MAX_MB": "x"}, {"MAX_MB": "0"}, {"WHISPER_IDIOMA": "klingon"}]
)
def test_rechaza_valores_invalidos(env):
    with pytest.raises(ValueError):
        cargar(env)
