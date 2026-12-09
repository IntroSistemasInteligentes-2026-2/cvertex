"""DTO HTTP para la confirmación explícita; registros STT usan contrato cvertex 1.0.0."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.entrevista_dto import EntrevistaVistaDTO


class ConfirmarTranscripcionDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_esquema: Literal["1.0.0"] = "1.0.0"
    texto_final: str = Field(strict=True, min_length=1, max_length=10000)

    @field_validator("texto_final")
    @classmethod
    def no_vacio(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("La confirmación debe contener texto.")
        return valor.strip()


class TranscripcionVistaDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_esquema: Literal["1.0.0"] = "1.0.0"
    pregunta_id: str
    transcripcion: dict


class ConfirmacionVistaDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_esquema: Literal["1.0.0"] = "1.0.0"
    transcripcion: TranscripcionVistaDTO
    entrevista: EntrevistaVistaDTO
