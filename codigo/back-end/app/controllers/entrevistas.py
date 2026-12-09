"""API textual de entrevistas."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.domain.entrevista_dto import CrearEntrevistaDTO, EntrevistaVistaDTO, RegistrarRespuestasDTO
from app.service.entrevistas.servicio import ServicioEntrevistas, repositorio_predeterminado
from app.service.recomendacion.servicio import ServicioRecomendacion, obtener_servicio_recomendacion

router = APIRouter(prefix="/entrevistas", tags=["Entrevistas textuales"])


@lru_cache(maxsize=1)
def _repositorio():
    return repositorio_predeterminado()


def obtener_servicio_entrevistas(recomendaciones: Annotated[ServicioRecomendacion, Depends(obtener_servicio_recomendacion)]) -> ServicioEntrevistas:
    return ServicioEntrevistas(recomendaciones, _repositorio())


@router.post("", response_model=EntrevistaVistaDTO, status_code=status.HTTP_201_CREATED)
def crear(datos: CrearEntrevistaDTO, servicio: Annotated[ServicioEntrevistas, Depends(obtener_servicio_entrevistas)]) -> EntrevistaVistaDTO:
    return servicio.crear(datos)


@router.get("/{entrevista_id}", response_model=EntrevistaVistaDTO)
def consultar(entrevista_id: str, servicio: Annotated[ServicioEntrevistas, Depends(obtener_servicio_entrevistas)]) -> EntrevistaVistaDTO:
    return servicio.consultar(entrevista_id)


@router.delete("/{entrevista_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar(entrevista_id: str, servicio: Annotated[ServicioEntrevistas, Depends(obtener_servicio_entrevistas)]) -> None:
    servicio.eliminar(entrevista_id)


@router.post("/{entrevista_id}/respuestas", response_model=EntrevistaVistaDTO)
def registrar(entrevista_id: str, datos: RegistrarRespuestasDTO,
             servicio: Annotated[ServicioEntrevistas, Depends(obtener_servicio_entrevistas)]) -> EntrevistaVistaDTO:
    return servicio.registrar(entrevista_id, datos)


@router.post("/{entrevista_id}/evaluar", response_model=EntrevistaVistaDTO)
def evaluar(entrevista_id: str, servicio: Annotated[ServicioEntrevistas, Depends(obtener_servicio_entrevistas)],
            reintentar_pendientes: bool = False) -> EntrevistaVistaDTO:
    return servicio.evaluar(entrevista_id, reintentar_pendientes=reintentar_pendientes)
