"""Errores HTTP controlados para entrevistas textuales."""

from app.exceptions.errors import CVError


class EntrevistaInvalida(CVError):
    status_code = 422


class EntrevistaNoEncontrada(CVError):
    status_code = 404


class EntrevistaExpirada(CVError):
    status_code = 410


class EntrevistaEnConflicto(CVError):
    status_code = 409


class EntrevistaInferenciaInvalida(CVError):
    status_code = 502


class EntrevistaModeloNoDisponible(CVError):
    status_code = 503


class EntrevistaTiempoAgotado(CVError):
    status_code = 504


class EntrevistaAlmacenamientoFallido(CVError):
    status_code = 503
