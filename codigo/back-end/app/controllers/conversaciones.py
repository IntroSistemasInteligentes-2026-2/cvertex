"""Rutas de conversaciones persistidas del orientador profesional."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.domain.conversacion_dto import ConversacionVistaDTO, CrearConversacionDTO, EnviarMensajeDTO
from app.service.asistente.conversaciones import ServicioConversaciones, repositorio_conversaciones_predeterminado
from app.service.asistente.llm import crear_proveedor_asistente
from app.service.entrevistas.servicio import repositorio_predeterminado
from app.service.recomendacion.servicio import ServicioRecomendacion, obtener_servicio_recomendacion

router = APIRouter(prefix="/asistente/conversaciones", tags=["Chatbot de orientación"])


@lru_cache(maxsize=1)
def _repositorios():
    return repositorio_conversaciones_predeterminado(), repositorio_predeterminado()


def obtener_servicio_conversaciones(
    recomendaciones: Annotated[ServicioRecomendacion, Depends(obtener_servicio_recomendacion)],
) -> ServicioConversaciones:
    conversaciones, entrevistas = _repositorios()
    return ServicioConversaciones(recomendaciones, entrevistas, conversaciones, crear_proveedor_asistente())


@router.post("", response_model=ConversacionVistaDTO, status_code=status.HTTP_201_CREATED)
def crear(datos: CrearConversacionDTO,
          servicio: Annotated[ServicioConversaciones, Depends(obtener_servicio_conversaciones)]) -> ConversacionVistaDTO:
    return servicio.crear(datos)


@router.get("/{conversacion_id}", response_model=ConversacionVistaDTO)
def consultar(conversacion_id: str,
              servicio: Annotated[ServicioConversaciones, Depends(obtener_servicio_conversaciones)]) -> ConversacionVistaDTO:
    return servicio.consultar(conversacion_id)


@router.delete("/{conversacion_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar(conversacion_id: str,
             servicio: Annotated[ServicioConversaciones, Depends(obtener_servicio_conversaciones)]) -> None:
    servicio.eliminar(conversacion_id)


@router.post("/{conversacion_id}/mensajes", response_model=ConversacionVistaDTO)
def enviar(conversacion_id: str, datos: EnviarMensajeDTO,
           servicio: Annotated[ServicioConversaciones, Depends(obtener_servicio_conversaciones)]) -> ConversacionVistaDTO:
    return servicio.enviar(conversacion_id, datos)
