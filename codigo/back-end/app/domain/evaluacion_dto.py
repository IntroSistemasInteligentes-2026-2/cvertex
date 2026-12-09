from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.domain.enums_recomendacion import MetodoRecomendacion, MovimientoRanking
from app.domain.recomendacion_dto import (
    ComprobacionRequisitoDTO,
    PerfilRefDTO,
    Puntaje,
    Relevancia,
    VacanteRefDTO,
    Version,
)

Proporcion = Annotated[float, Field(ge=0, le=1)]


class MetricaPerfilDTO(PerfilRefDTO):
    metodo: MetodoRecomendacion
    precision_at_5: Proporcion
    ndcg_at_5: Proporcion
    sin_ganancia_ideal: bool


class ResumenMetricasDTO(BaseModel):
    metodo: MetodoRecomendacion
    k: Literal[5]
    precision_at_5: Proporcion
    ndcg_at_5: Proporcion
    numero_perfiles_evaluados: int
    numero_pares_etiquetados: int
    politica_ganancia: Literal["lineal_0_1_2"] = "lineal_0_1_2"
    politica_sin_relevantes: Literal["ndcg_cero"] = "ndcg_cero"
    conjunto_evaluacion_id: str


class CambioRankingDTO(PerfilRefDTO, VacanteRefDTO):
    posicion_embeddings: Version | None
    posicion_con_requisitos: Version | None
    movimiento: MovimientoRanking
    delta_posicion: int | None
    puntaje_similitud: Puntaje
    incumplimientos: list[ComprobacionRequisitoDTO]
    sin_evidencia: list[ComprobacionRequisitoDTO]
    relevancia_consenso: Relevancia | None
