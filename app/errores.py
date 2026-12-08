"""Errores de dominio con mensaje apto para mostrar al usuario."""


class ErrorTranscripcion(Exception):
    """Fallo esperado durante la transcripción (audio inválido, demasiado largo...)."""
