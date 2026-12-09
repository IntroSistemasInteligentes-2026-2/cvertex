from typing import Protocol

from app.domain.contratos_lote import Registro


class GeneradorPreguntas(Protocol):
    def generar(self, solicitud: Registro, perfil: Registro, vacante: Registro) -> list[Registro]: ...


class EvaluadorRespuesta(Protocol):
    def evaluar(self, pregunta: Registro, respuesta: Registro, version_rubrica: str) -> Registro | None: ...
