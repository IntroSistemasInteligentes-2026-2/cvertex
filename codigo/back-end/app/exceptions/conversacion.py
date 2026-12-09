"""Errores controlados de conversaciones."""

from app.exceptions.errors import CVError


class ConversacionInvalida(CVError):
    status_code = 422


class ConversacionNoEncontrada(CVError):
    status_code = 404


class ConversacionExpirada(CVError):
    status_code = 410


class ConversacionEnConflicto(CVError):
    status_code = 409


class ConversacionAlmacenamientoFallido(CVError):
    status_code = 500
