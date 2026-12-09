"""Política local de retención; los registros heredados sin caducidad se conservan."""

import os
import time
from collections.abc import Callable

from app.configuration.settings import settings


class RetencionTemporal:
    def __init__(self, horas: float | None = None, reloj: Callable[[], float] = time.time):
        if horas is None:
            horas = float(os.getenv("CVERTEX_RETENCION_HORAS", settings.cvertex_retencion_horas))
        if not 0 < horas <= 720:
            raise ValueError("CVERTEX_RETENCION_HORAS debe estar entre 0 y 720.")
        self.segundos = horas * 3600
        self.reloj = reloj

    def ahora(self) -> float:
        return self.reloj()


def preparar_columnas(conexion, tabla: str) -> None:
    existentes = {fila[1] for fila in conexion.execute(f"PRAGMA table_info({tabla})")}
    for nombre, tipo in (("expira_en", "REAL"), ("protegido_hasta", "REAL"),
                         ("protecciones", "INTEGER NOT NULL DEFAULT 0")):
        if nombre not in existentes:
            conexion.execute(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}")
    conexion.execute(f"CREATE INDEX IF NOT EXISTS idx_{tabla}_expira_en ON {tabla}(expira_en)")


def vigente(expira_en: float | None, protegido_hasta: float | None, ahora: float) -> bool:
    return expira_en is None or expira_en > ahora or (protegido_hasta is not None and protegido_hasta > ahora)
