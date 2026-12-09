from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, StrictBool, StrictInt, field_serializer

from app.domain.contratos_lote import VERSION_ESQUEMA

from app.domain.enums_recomendacion import (
    EstadoRequisito,
    MetodoRecomendacion,
    Modalidad,
    OrigenDocumento,
    TipoDato,
)

def _texto_no_vacio(valor: str) -> str:
    if not valor.strip():
        raise ValueError("Se esperaba texto no vacío.")
    return valor


Texto = Annotated[str, Field(strict=True), AfterValidator(_texto_no_vacio)]
Version = Annotated[StrictInt, Field(ge=1)]
Meses = Annotated[StrictInt, Field(ge=0)]
Puntaje = Annotated[float, Field(strict=True, ge=-1, le=1)]
Relevancia = Annotated[StrictInt, Field(ge=0, le=2)]
ValorRequisito = Texto | StrictInt | float | None


class LoteDTO[T](BaseModel):
    version_esquema: Literal["1.0.0"] = VERSION_ESQUEMA
    registros: list[T]


class PerfilRefDTO(BaseModel):
    perfil_id: Texto
    version_perfil: Version


class VacanteRefDTO(BaseModel):
    vacante_id: Texto
    version_vacante: Version


class DocumentoEntradaDTO(BaseModel):
    documento_id: Texto
    origen: OrigenDocumento
    archivo_uri: Texto | None
    texto_entrada: Texto | None
    tipo_dato: TipoDato


class PerfilRecomendadorDTO(PerfilRefDTO):
    documento_id: Texto
    texto_perfil: Texto
    habilidades: list[Texto]
    experiencia_meses: Meses | None
    ubicaciones_preferidas: list[Texto]
    modalidades_preferidas: list[Modalidad]
    tipo_dato: TipoDato


class VacanteDTO(VacanteRefDTO):
    cargo: Texto
    texto_vacante: Texto
    habilidades_requeridas: list[Texto]
    experiencia_minima_meses: Meses | None
    ubicacion: Texto | None
    modalidad: Modalidad
    fuente_url: Texto | None
    fecha_consulta: Texto
    tipo_dato: TipoDato


class SolicitudRecomendacionDTO(PerfilRefDTO):
    solicitud_id: Texto
    vacantes_candidatas: list[VacanteRefDTO]
    metodo: MetodoRecomendacion
    limite: Annotated[StrictInt, Field(ge=1, le=5)]
    aplicar_filtros_excluyentes: StrictBool


class ComprobacionRequisitoDTO(BaseModel):
    requisito: Texto
    estado: EstadoRequisito
    valor_perfil: ValorRequisito
    valor_requerido: ValorRequisito


class ResultadoRankingDTO(VacanteRefDTO):
    posicion: Version
    puntaje_similitud: Puntaje
    comprobaciones_requisitos: list[ComprobacionRequisitoDTO]


class RankingDTO(PerfilRefDTO):
    ejecucion_id: Texto
    solicitud_id: Texto
    metodo: MetodoRecomendacion
    version_modelo: Texto
    version_politica: Texto
    fecha_ejecucion: AwareDatetime
    vacantes_candidatas: list[VacanteRefDTO]
    resultados: list[ResultadoRankingDTO]

    @field_serializer("fecha_ejecucion", when_used="json")
    def _serializar_fecha(self, valor):
        return valor.isoformat()


class EtiquetaRelevanciaDTO(PerfilRefDTO, VacanteRefDTO):
    evaluador_id: Texto
    relevancia: Relevancia
    justificacion: Texto


class VacanteRecomendadaDTO(ResultadoRankingDTO):
    cargo: Texto
    ubicacion: Texto | None
    modalidad: Modalidad
    experiencia_minima_meses: Meses | None
    tipo_dato: TipoDato


class RecomendacionesDTO(RankingDTO):
    resultados: list[VacanteRecomendadaDTO]
