from collections import Counter
from dataclasses import dataclass
from typing import Literal

TipoEntrada = Literal["perfiles", "vacantes"]
Severidad = Literal["error", "advertencia", "revision"]


@dataclass(frozen=True)
class Incidencia:
    campo: str
    codigo: str
    severidad: Severidad
    descripcion: str
    conjunto: str
    indice: int | None = None
    identificador: str | None = None
    version: int | None = None


@dataclass(frozen=True)
class Diagnostico:
    conjunto: str
    tipo: TipoEntrada
    formato: str
    cantidad_registros: int
    incidencias: tuple[Incidencia, ...]
    estados_experiencia: dict[str, int]

    @property
    def contrato_conforme(self) -> bool:
        """Indica conformidad estructural y referencial comprobada."""
        return all(i.severidad != "error" for i in self.incidencias)

    def resumen(self) -> dict[str, dict[str, int]]:
        """Cuenta incidencias por severidad y código, sin incluir registros."""
        return {
            "por_severidad": dict(Counter(i.severidad for i in self.incidencias)),
            "por_codigo": dict(Counter(i.codigo for i in self.incidencias)),
            "experiencia": dict(self.estados_experiencia),
        }


