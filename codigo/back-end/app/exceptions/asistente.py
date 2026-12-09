"""Errores HTTP controlados del asistente."""

from app.exceptions.errors import CVError


class ConsultaAsistenteInvalida(CVError):
    status_code = 422


class VacanteAsistenteNoEncontrada(CVError):
    status_code = 404


class ModeloAsistenteNoDisponible(CVError):
    status_code = 503


class InferenciaAsistenteInvalida(CVError):
    status_code = 502


class TiempoAsistenteAgotado(CVError):
    status_code = 504
