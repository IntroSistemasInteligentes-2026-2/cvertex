from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.configuration.stt import ConfiguracionSTT
from app.domain.contratos_lote import Registro


@dataclass(frozen=True)
class ResultadoMotor:
    segmentos: list[Registro]
    duracion_audio_segundos: float | None = None
    idioma_detectado: str | None = None


class MotorSTT(Protocol):
    def transcribir(self, audio: Path, configuracion: ConfiguracionSTT) -> ResultadoMotor: ...
