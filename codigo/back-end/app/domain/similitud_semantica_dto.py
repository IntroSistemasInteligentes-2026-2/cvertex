from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.domain.configuracion_semantica import Codificador, ConfiguracionSemantica


@runtime_checkable
class CodificadorConLongitudes(Codificador, Protocol):
    def longitudes_tokens(self, textos: Sequence[str]) -> list[int]: ...


@dataclass(frozen=True)
class SimilitudPar:
    configuracion: ConfiguracionSemantica
    puntaje: float
    tokens_perfil: int
    tokens_oferta: int
