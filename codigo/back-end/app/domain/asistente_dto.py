"""Contrato 1.0.0 de consultas y explicaciones del asistente de vacantes."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt

from app.domain.enums_recomendacion import MetodoRecomendacion
from app.domain.perfil_dto import PerfilDTO
from app.domain.recomendacion_dto import Texto


def _pregunta_no_vacia(valor: str) -> str:
    if not valor.strip():
        raise ValueError("La pregunta está vacía.")
    return valor.strip()


class ConsultaAsistenteDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_esquema: Literal["1.0.0"] = "1.0.0"
    perfil: PerfilDTO
    vacante_id: Texto
    version_vacante: StrictInt = Field(ge=1)
    metodo_recomendacion: MetodoRecomendacion = MetodoRecomendacion.TFIDF
    pregunta: Annotated[str, Field(strict=True, min_length=1, max_length=500), AfterValidator(_pregunta_no_vacia)]


class EvidenciaAsistenteDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidencia_id: Texto
    origen: Literal["perfil", "vacante", "recomendacion"]
    campo: Texto
    entidad_id: Texto
    version: str | int | None
    valor: Texto


class ExplicacionAsistenteDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_esquema: Literal["1.0.0"] = "1.0.0"
    estado: Literal["respondida", "informacion_insuficiente"]
    respuesta: Texto
    evidencias: list[EvidenciaAsistenteDTO]
    advertencias: list[str]
    perfil_id: Texto
    version_perfil: StrictInt = Field(ge=1)
    vacante_id: Texto
    version_vacante: StrictInt = Field(ge=1)
    ejecucion_id: Texto
    metodo_recomendacion: Texto
    modelo: Texto
    version_modelo: str | None
    version_prompt: Texto
    intentos_inferencia: StrictInt = Field(ge=1, le=2)
    tiempo_inferencia_segundos: float = Field(ge=0)
