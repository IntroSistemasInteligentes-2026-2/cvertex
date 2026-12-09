"""Entrada HTTP estricta y vista pública del contrato de entrevistas 1.0.0."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from app.domain.enums_recomendacion import MetodoRecomendacion
from app.domain.perfil_dto import PerfilDTO
from app.domain.recomendacion_dto import Texto


class CrearEntrevistaDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_esquema: Literal["1.0.0"] = "1.0.0"
    perfil: PerfilDTO
    vacante_id: Texto
    version_vacante: StrictInt = Field(ge=1)
    metodo_recomendacion: MetodoRecomendacion = MetodoRecomendacion.TFIDF
    cantidad_preguntas: StrictInt = Field(default=3, ge=3, le=5)
    motor: Literal["llm", "reglas"] = "llm"
    modalidad_respuesta: Literal["texto", "voz"] = "texto"


class RespuestaTextoDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pregunta_id: Texto
    texto_respuesta: str = Field(strict=True, min_length=1, max_length=10000)

    @field_validator("texto_respuesta")
    @classmethod
    def texto_no_vacio(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("La respuesta no puede estar vacía.")
        return valor.strip()


class RegistrarRespuestasDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_esquema: Literal["1.0.0"] = "1.0.0"
    respuestas: list[RespuestaTextoDTO] = Field(min_length=1, max_length=5)


class EntrevistaVistaDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_esquema: Literal["1.0.0"] = "1.0.0"
    motor: Literal["llm", "reglas"]
    metodo_generacion: Literal["qwen3", "reglas", "respaldo_reglas"] | None = None
    vacante_cargo: str
    entrevista: dict
    respuestas: list[dict]
    evaluaciones: list[dict]
    resumen: dict | None
    modalidad_respuesta: Literal["texto", "voz"] = "texto"
    transcripciones: list[dict] = Field(default_factory=list)
