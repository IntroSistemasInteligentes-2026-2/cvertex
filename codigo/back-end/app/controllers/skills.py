from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from app.configuration.settings import settings
from app.domain.perfil_dto import PerfilDTO
from app.exceptions.errors import PDFDemasiadoGrande
from app.useCase.get_skills_from_cv import get_skills_from_cv

router = APIRouter(tags=["Habilidades"])


@router.post(
    "/skills",
    response_model=PerfilDTO,
    summary="Extraer el perfil profesional de un CV en PDF",
    responses={
        413: {"description": "El PDF o su texto supera el límite."},
        422: {
            "description": "Falta el archivo, el PDF es inválido o no se pudo procesar su texto.",
            "headers": {"X-CVertex-Error-Code": {"schema": {"type": "string"}}},
        },
        503: {
            "description": "Jobicy no está configurado o falló al iniciar o extraer habilidades.",
            "headers": {"X-CVertex-Error-Code": {"schema": {"type": "string"}}},
        },
    },
)
def extraer_perfil(file: Annotated[UploadFile, File(description="CV en PDF")]) -> PerfilDTO:
    # FastAPI ejecuta esta ruta síncrona en un hilo de trabajo.
    if file.size is not None and file.size > settings.max_pdf_bytes:
        raise PDFDemasiadoGrande("El PDF supera el tamaño permitido.")
    return get_skills_from_cv(file.file.read(settings.max_pdf_bytes + 1))
