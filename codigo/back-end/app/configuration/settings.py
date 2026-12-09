from pathlib import Path
from sys import prefix
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CVertex API"
    database_url: str | None = None
    notebook_inference_url: str | None = None
    jobicy_model_dir: Path = PROJECT_ROOT / "job-skills-extractor"
    jobicy_mode: Literal["balanced", "precision"] = "balanced"
    jobicy_threads: int = Field(default=4, ge=1)
    max_pdf_bytes: int = Field(default=10 * 1024 * 1024, ge=1)
    max_pdf_pages: int = Field(default=25, ge=1)
    max_cv_chars: int = Field(default=100_000, ge=1, le=100_000)
    cvertex_retencion_horas: float = Field(default=24, gt=0, le=720)
    catalogo_vacantes: Path = Path("datos/sinteticos/recomendadores/vacantes.json")
    log_dir: Path = PROJECT_ROOT / "app" / "logs"
    cache_modelos_e5: Path = Field(default=Path(prefix) / "hf" / "hub", validation_alias="CVERTEX_CACHE_MODELOS")
    cvertex_asistente_validacion_estricta: int = Field(default=0, ge=0, le=1)

    def resolve_path(self, path: Path) -> Path:
        return (PROJECT_ROOT / path).resolve()


settings = Settings()
