"""Consulta HTTP del asistente de vacantes."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.domain.asistente_dto import ConsultaAsistenteDTO, ExplicacionAsistenteDTO
from app.service.asistente.llm import crear_proveedor_asistente
from app.service.asistente.servicio import ServicioAsistente
from app.service.recomendacion.servicio import ServicioRecomendacion, obtener_servicio_recomendacion

router = APIRouter(prefix="/asistente", tags=["Asistente"])


def obtener_servicio_asistente(
    recomendaciones: Annotated[ServicioRecomendacion, Depends(obtener_servicio_recomendacion)],
) -> ServicioAsistente:
    return ServicioAsistente(recomendaciones, crear_proveedor_asistente())


@router.post(
    "/consultar",
    response_model=ExplicacionAsistenteDTO,
    summary="Explicar una vacante del top 5 con evidencias verificadas",
    responses={
        404: {"description": "Vacante inexistente."},
        422: {"description": "Consulta inválida o vacante ajena al top 5 del perfil."},
        502: {"description": "Salida inválida del LLM."},
        503: {"description": "El proveedor LLM o el modelo no están disponibles."},
        504: {"description": "El proveedor LLM agotó el tiempo de espera."},
    },
)
def consultar(
    consulta: ConsultaAsistenteDTO,
    servicio: Annotated[ServicioAsistente, Depends(obtener_servicio_asistente)],
) -> ExplicacionAsistenteDTO:
    return servicio.consultar(consulta)
