"""Contratos HTTP del análisis temporal, separados del esquema de catálogo."""

from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator, AnyUrl, AwareDatetime, BaseModel, ConfigDict, Field,
    UrlConstraints, model_validator,
)

from app.service.recomendacion.tfidf_lote import normalizar_texto_recomendacion

from .recomendacion_dto import ComprobacionRequisitoDTO, Meses, PerfilRefDTO, Puntaje, Texto


def _texto_normalizado(valor: str) -> str:
    texto = normalizar_texto_recomendacion(valor)
    if not texto:
        raise ValueError("Se esperaba texto no vacío.")
    return texto


def _descripcion_normalizada(valor: str) -> str:
    texto = normalizar_texto_recomendacion(valor)
    if len(texto) < 40:
        raise ValueError("La descripción debe tener al menos 40 caracteres tras normalizar los espacios.")
    return texto


Nombre = Annotated[str, Field(strict=True, max_length=160), AfterValidator(_texto_normalizado)]
Descripcion = Annotated[str, Field(strict=True, max_length=20_000), AfterValidator(_descripcion_normalizada)]
Habilidad = Annotated[Texto, Field(max_length=100)]
URLDeclarada = Annotated[AnyUrl, UrlConstraints(
    allowed_schemes=["http", "https"], max_length=2048, host_required=True,
)]


class PerfilAnalisisRefDTO(PerfilRefDTO):
    model_config = ConfigDict(extra="forbid")

    perfil_id: Annotated[Texto, Field(max_length=128)]


class FuenteDeclaradaDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: Nombre | None = None
    url: URLDeclarada | None = None

    @model_validator(mode="after")
    def comprobar_fuente(self) -> Self:
        if self.nombre is None and self.url is None:
            raise ValueError("Indica un nombre o una URL en la fuente declarada.")
        return self


class OfertaAnalizadaDTO(BaseModel):
    cargo: Texto
    descripcion: Texto
    habilidades_requeridas: list[Texto]
    experiencia_minima_meses: Meses | None
    fuente: FuenteDeclaradaDTO | None


class OfertaExternaDTO(OfertaAnalizadaDTO):
    model_config = ConfigDict(extra="forbid")

    cargo: Nombre
    descripcion: Descripcion
    habilidades_requeridas: Annotated[list[Habilidad], Field(max_length=40)]
    experiencia_minima_meses: Meses | None = None
    fuente: FuenteDeclaradaDTO | None = None


class SolicitudAnalisisOfertaDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perfil: PerfilAnalisisRefDTO
    oferta: OfertaExternaDTO


class AdvertenciaDatosDTO(BaseModel):
    codigo: Literal["habilidades_no_indicadas", "experiencia_minima_no_indicada", "fuente_no_verificada"]
    campo: Literal["oferta.habilidades_requeridas", "oferta.experiencia_minima_meses", "oferta.fuente"]


class AdvertenciaTruncamientoDTO(BaseModel):
    codigo: Literal["texto_truncado"] = "texto_truncado"
    campo: Literal["perfil", "oferta"]
    tokens_originales: int
    limite_tokens: int


AdvertenciaAnalisis = Annotated[AdvertenciaDatosDTO | AdvertenciaTruncamientoDTO, Field(discriminator="codigo")]


class AnalisisOfertaDTO(BaseModel):
    perfil: PerfilRefDTO
    oferta_temporal_id: Texto
    oferta_analizada: OfertaAnalizadaDTO
    metodo: Literal["embeddings"] = "embeddings"
    modelo: Texto
    version_modelo: Texto
    version_politica: Texto
    tipo_similitud: Literal["coseno_semantico"] = "coseno_semantico"
    puntaje_similitud: Puntaje
    comprobaciones_requisitos: list[ComprobacionRequisitoDTO]
    advertencias: list[AdvertenciaAnalisis]
    fecha_ejecucion: AwareDatetime
