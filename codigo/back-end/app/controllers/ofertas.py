from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.domain.oferta_externa_dto import AnalisisOfertaDTO, SolicitudAnalisisOfertaDTO
from app.service.analisis_ofertas import analizar_oferta as ejecutar_analisis
from app.service.recomendacion.motor_semantico import MotorSemantico
from app.service.recomendacion.perfiles import AlmacenPerfiles
from app.service.recomendacion.servicio import obtener_almacen_perfiles, obtener_motor_semantico

router = APIRouter(prefix="/ofertas", tags=["Ofertas externas"])


@router.post(
    "/analizar",
    response_model=AnalisisOfertaDTO,
    summary="Comparar una oferta temporal con una versión exacta del perfil",
    responses={
        404: {"description": "El perfil o la versión no está disponible en este proceso."},
        422: {"description": "La oferta o la referencia del perfil no es válida."},
        503: {"description": "El modelo E5 no está disponible."},
    },
)
def analizar_oferta(
    solicitud: SolicitudAnalisisOfertaDTO,
    response: Response,
    almacen: Annotated[AlmacenPerfiles, Depends(obtener_almacen_perfiles)],
    motor: Annotated[MotorSemantico, Depends(obtener_motor_semantico)],
) -> AnalisisOfertaDTO:
    resultado = ejecutar_analisis(solicitud, almacen, motor)
    response.headers["Cache-Control"] = "no-store"
    return resultado
