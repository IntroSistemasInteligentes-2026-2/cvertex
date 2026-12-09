from app.domain.perfil_dto import PerfilDTO
from app.service.pdf_to_text import pdf_to_text
from app.service.str_cv_a_perfil import str_cv_a_perfil


def get_skills_from_cv(pdf: bytes) -> PerfilDTO:
    texto = pdf_to_text(pdf)
    return str_cv_a_perfil(texto)
