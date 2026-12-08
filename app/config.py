"""Configuración leída de variables de entorno (inmutable)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

EXTENSIONES_PERMITIDAS = frozenset(
    {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".webm", ".opus", ".mp4"}
)
IDIOMAS_PERMITIDOS = frozenset(
    {"auto", "es", "en", "fr", "de", "it", "pt", "ca", "nl", "ja", "zh", "ru"}
)


@dataclass(frozen=True)
class Config:
    modelo: str = "small"
    compute_type: str = "int8"
    cpu_threads: int = 2
    idioma_defecto: str = "auto"
    max_bytes: int = 100 * 1024 * 1024
    max_duracion_s: int = 3600
    dir_subidas: str = "/tmp/subidas"
    hosts_permitidos: tuple[str, ...] = ("*",)
    ttl_resultado_s: float = 3600.0
    max_cola: int = 5


def _entero(env: Mapping[str, str], nombre: str, defecto: int) -> int:
    try:
        valor = int(env.get(nombre, defecto))
    except ValueError as exc:
        raise ValueError(f"{nombre} debe ser un entero") from exc
    if valor <= 0:
        raise ValueError(f"{nombre} debe ser mayor que 0")
    return valor


def cargar(entorno: Mapping[str, str] | None = None) -> Config:
    """Construye la configuración; `entorno` permite inyectar valores en tests."""
    env = os.environ if entorno is None else entorno
    hosts = tuple(h.strip() for h in env.get("HOSTS_PERMITIDOS", "*").split(",") if h.strip())
    idioma = env.get("WHISPER_IDIOMA", "auto")
    if idioma not in IDIOMAS_PERMITIDOS:
        raise ValueError(f"WHISPER_IDIOMA no soportado: {idioma}")
    return Config(
        modelo=env.get("WHISPER_MODEL", "small"),
        compute_type=env.get("WHISPER_COMPUTE_TYPE", "int8"),
        cpu_threads=_entero(env, "WHISPER_CPU_THREADS", 2),
        idioma_defecto=idioma,
        max_bytes=_entero(env, "MAX_MB", 100) * 1024 * 1024,
        max_duracion_s=_entero(env, "MAX_DURACION_MIN", 60) * 60,
        dir_subidas=env.get("DIR_SUBIDAS", "/tmp/subidas"),
        hosts_permitidos=hosts or ("*",),
    )
