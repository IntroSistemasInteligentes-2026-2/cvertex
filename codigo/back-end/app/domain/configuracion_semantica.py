from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class ConfiguracionSemantica:
    modelo: str = "intfloat/multilingual-e5-base"
    revision: str = "d13f1b27baf31030b7fd040960d60d909913633f"
    version_modelo: str = "multilingual_e5_base_v1"
    dispositivo: str = "cpu"
    precision: str = "float32"
    dimension: int = 768
    maximo_tokens: int = 512
    lote: int = 8
    hilos: int = 4
    prefijo_perfil: str = "query: "
    prefijo_vacante: str = "passage: "
    normalizacion: str = "l2"


CONFIGURACION_E5 = ConfiguracionSemantica()
Vectores = NDArray[np.float32]
CacheCatalogo = dict[tuple[ConfiguracionSemantica, str], Vectores]


class Codificador(Protocol):
    @property
    def configuracion(self) -> ConfiguracionSemantica: ...

    def codificar(self, textos: Sequence[str]) -> Vectores: ...


