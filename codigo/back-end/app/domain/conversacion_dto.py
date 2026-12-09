"""Contratos HTTP del chatbot; independientes del contrato 1.0.0 del asistente de vacantes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from app.domain.enums_recomendacion import MetodoRecomendacion
from app.domain.perfil_dto import PerfilDTO


class CrearConversacionDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perfil: PerfilDTO | None = None
    metodo_recomendacion: MetodoRecomendacion = MetodoRecomendacion.TFIDF
    vacante_id: str | None = None
    version_vacante: StrictInt | None = Field(default=None, ge=1)
    entrevista_id: str | None = Field(default=None, min_length=1, max_length=90)

    @model_validator(mode="after")
    def referencias(self):
        if self.perfil is None and self.entrevista_id is None:
            raise ValueError("Selecciona un perfil confirmado o una entrevista.")
        if (self.vacante_id is None) != (self.version_vacante is None):
            raise ValueError("La vacante requiere identificador y versión.")
        return self


class EnviarMensajeDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mensaje_id: str = Field(min_length=8, max_length=90, pattern=r"^[A-Za-z0-9_-]+$")
    texto: str = Field(strict=True, min_length=1, max_length=500)

    @model_validator(mode="after")
    def texto_no_vacio(self):
        self.texto = self.texto.strip()
        if not self.texto:
            raise ValueError("El mensaje está vacío.")
        return self


class EvidenciaConversacionDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidencia_id: str
    origen: Literal["perfil", "vacante", "recomendacion", "entrevista"]
    campo: str
    entidad_id: str
    version: str | int | None
    valor: str


class MensajeConversacionDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mensaje_id: str
    texto_usuario: str
    respuesta: str
    estado: Literal["respondida", "informacion_insuficiente"]
    evidencias: list[EvidenciaConversacionDTO]
    advertencias: list[str]
    modelo: str
    version_prompt: str
    intentos_inferencia: StrictInt = Field(ge=0, le=2)
    creado_en: str


class ConversacionVistaDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_esquema: Literal["1.0.0"] = "1.0.0"
    conversacion_id: str
    creado_en: str
    actualizado_en: str
    estado: Literal["lista", "procesando"]
    perfil_id: str
    version_perfil: StrictInt = Field(ge=1)
    vacante_id: str | None
    version_vacante: StrictInt | None
    entrevista_id: str | None
    metodo_recomendacion: str
    mensajes: list[MensajeConversacionDTO]
