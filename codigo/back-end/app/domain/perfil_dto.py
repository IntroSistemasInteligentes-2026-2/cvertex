from typing import Annotated

from pydantic import BaseModel, Field

VersionPerfil = Annotated[int, Field(strict=True, ge=1)]
MesesExperiencia = Annotated[int, Field(strict=True, ge=0)]


class PerfilDTO(BaseModel):
    """Borrador editable de captura manual, PDF o JSON preparado."""

    perfil_id: str | None = None
    version_perfil: VersionPerfil | None = None
    habilidades: list[str] = Field(default_factory=list)
    descripcion_profesional: str | None = Field(default=None, max_length=500)
    educacion_texto: str | None = None
    experiencia_texto: str | None = None
    experiencia_meses: MesesExperiencia | None = None
    cargo_objetivo: str | None = None
    categoria_perfil: str | None = None
    ubicaciones_preferidas: list[str] = Field(default_factory=list)
    modalidades_preferidas: list[str] = Field(default_factory=list)
    tipo_dato: str | None = None
    fuente_dataset: str | None = None
    fila_origen: int | None = None
