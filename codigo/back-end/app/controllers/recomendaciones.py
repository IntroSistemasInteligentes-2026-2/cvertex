from typing import Annotated

from fastapi import APIRouter, Depends

from app.domain.enums_recomendacion import MetodoRecomendacion
from app.domain.perfil_dto import PerfilDTO
from app.domain.recomendacion_dto import RecomendacionesDTO
from app.service.recomendacion.servicio import (
    ServicioRecomendacion,
    obtener_servicio_recomendacion,
)

router = APIRouter(tags=["Recomendaciones"])


@router.post(
    "/recomendaciones",
    response_model=RecomendacionesDTO,
    summary="Recomendar hasta cinco vacantes para el perfil revisado",
    responses={
        404: {"description": "El perfil editado ya no existe en este proceso."},
        409: {"description": "La edición usa una versión que no corresponde al perfil actual."},
        422: {"description": "El perfil no tiene datos suficientes o contiene valores inválidos."},
        503: {"description": "El catálogo de vacantes o el modelo solicitado no está disponible."},
    },
)
def recomendaciones(
    perfil: PerfilDTO,
    servicio: Annotated[ServicioRecomendacion, Depends(obtener_servicio_recomendacion)],
    metodo: MetodoRecomendacion = MetodoRecomendacion.TFIDF,
) -> RecomendacionesDTO:
    return servicio.confirmar_y_recomendar(perfil, metodo=metodo)
