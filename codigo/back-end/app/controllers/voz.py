"""Entrada HTTP de audio para entrevistas ya existentes."""

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.controllers.entrevistas import obtener_servicio_entrevistas
from app.domain.voz_dto import ConfirmacionVistaDTO, ConfirmarTranscripcionDTO, TranscripcionVistaDTO
from app.exceptions.entrevista import EntrevistaModeloNoDisponible
from app.service.entrevistas.servicio import ServicioEntrevistas
from app.service.voz.servicio import ServicioVoz, configuracion_web
from app.exceptions.transcripcion import ErrorVoz
from app.service.voz.transcripcion import Transcriptor

router = APIRouter(prefix="/entrevistas", tags=["Entrevistas por voz"])


@lru_cache(maxsize=1)
def _transcriptor() -> Transcriptor:
    try:
        return Transcriptor(configuracion_web())
    except ErrorVoz as exc:
        raise EntrevistaModeloNoDisponible("La configuración de Whisper no es válida.") from exc


def obtener_servicio_voz(entrevistas: Annotated[ServicioEntrevistas, Depends(obtener_servicio_entrevistas)]) -> ServicioVoz:
    return ServicioVoz(entrevistas, _transcriptor())


@router.post("/{entrevista_id}/preguntas/{pregunta_id}/transcripciones",
             response_model=TranscripcionVistaDTO, status_code=status.HTTP_201_CREATED)
def transcribir(entrevista_id: str, pregunta_id: str, archivo: Annotated[UploadFile, File()],
               servicio: Annotated[ServicioVoz, Depends(obtener_servicio_voz)]) -> TranscripcionVistaDTO:
    try:
        return TranscripcionVistaDTO(**servicio.transcribir(entrevista_id, pregunta_id, archivo))
    finally:
        archivo.file.close()


@router.get("/{entrevista_id}/transcripciones/{transcripcion_id}", response_model=TranscripcionVistaDTO)
def consultar(entrevista_id: str, transcripcion_id: str,
             servicio: Annotated[ServicioVoz, Depends(obtener_servicio_voz)]) -> TranscripcionVistaDTO:
    return TranscripcionVistaDTO(**servicio.consultar(entrevista_id, transcripcion_id))


@router.post("/{entrevista_id}/transcripciones/{transcripcion_id}/confirmar", response_model=ConfirmacionVistaDTO)
def confirmar(entrevista_id: str, transcripcion_id: str, datos: ConfirmarTranscripcionDTO,
             servicio: Annotated[ServicioVoz, Depends(obtener_servicio_voz)]) -> ConfirmacionVistaDTO:
    return ConfirmacionVistaDTO(**servicio.confirmar(entrevista_id, transcripcion_id, datos.texto_final))
