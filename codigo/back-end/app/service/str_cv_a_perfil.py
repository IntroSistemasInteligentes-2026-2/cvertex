"""Convierte texto de un CV en el DTO de perfil de CVertex."""

import re
import sys
from functools import lru_cache
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.configuration.settings import settings
from app.domain.perfil_dto import PerfilDTO
from app.exceptions.errors import ModeloNoDisponible, PDFDemasiadoGrande, PDFInvalido, ProcesamientoCVInvalido
from app.utils.text import limpiar_texto

_model_lock = Lock()


ENCABEZADOS = {
    "cargo_objetivo": ("target position", "cargo objetivo", "puesto objetivo"),
    "habilidades": ("skills", "technical skills", "habilidades", "competencias"),
    "educacion_texto": ("education", "educación", "formación académica"),
    "experiencia_texto": (
        "work experience", "professional experience", "experience",
        "experiencia laboral", "experiencia profesional", "experiencia"
    ),
    "ubicaciones_preferidas": ("preferred locations", "ubicaciones preferidas"),
    "modalidades_preferidas": ("preferred work modes", "modalidades preferidas"),
    "otras": (
        "objective", "objetivo", "summary", "resumen", "certifications",
        "certificaciones", "languages", "idiomas", "projects", "proyectos",
        "references", "referencias"
    ),
}

ALIAS_SECCION = {
    alias.casefold(): campo
    for campo, aliases in ENCABEZADOS.items() for alias in aliases
}

NOMBRES_SECCION = "|".join(
    re.escape(alias) for alias in sorted(ALIAS_SECCION, key=len, reverse=True)
)

PATRON_SECCION = re.compile(
    rf"(?im)(?:^[ \t]*(?P<linea>{NOMBRES_SECCION})[ \t]*(?:[:：][ \t]*|(?=\n|$))"
    rf"|(?<!\S)(?P<en_linea>{NOMBRES_SECCION})[ \t]*[:：][ \t]*)"
)

MESES = {
    alias: numero for numero, aliases in enumerate((
        "jan january ene enero", "feb february febrero", "mar march marzo",
        "apr april abr abril", "may mayo", "jun june junio",
        "jul july julio", "aug august ago agosto", "sep sept september septiembre",
        "oct october octubre", "nov november noviembre", "dec december dic diciembre",
    ), start=1) for alias in aliases.split()
}
NOMBRES_MES = "|".join(sorted(MESES, key=len, reverse=True))
FECHA = rf"(?:{NOMBRES_MES})\.?[ \t]+(?:19|20)\d{{2}}"
PATRON_PERIODO = re.compile(
    rf"(?<!\w)(?P<inicio>{FECHA})[ \t]*(?:to|hasta|a|[-–—])[ \t]*(?P<fin>{FECHA})(?!\d)",
    re.IGNORECASE,
)


def separar_secciones(texto):
    marcas = list(PATRON_SECCION.finditer(texto))
    secciones = {}
    for indice, marca in enumerate(marcas):
        etiqueta = marca.group("linea") or marca.group("en_linea")
        campo = ALIAS_SECCION[etiqueta.casefold()]
        fin = marcas[indice + 1].start() if indice + 1 < len(marcas) else len(texto)
        contenido = texto[marca.end():fin].strip()
        if contenido:
            secciones.setdefault(campo, []).append(contenido)
    return {campo: "\n".join(bloques) for campo, bloques in secciones.items()}


@lru_cache(maxsize=1)
def _cargar_extractor(ruta_modelo: Path, hilos: int):
    if not (ruta_modelo / "skills_extractor.py").is_file():
        raise ModeloNoDisponible(
            "La extracción de CV requiere configurar Jobicy. Consulta la guía del README.",
            codigo="jobicy_no_configurado",
        )

    sys.path.insert(0, str(ruta_modelo))
    try:
        from skills_extractor import SkillExtractor

        return SkillExtractor(model_dir=ruta_modelo, threads=hilos)
    except ImportError as error:
        if error.name in {"skills_extractor", "decoder", "text_utils"}:
            raise ModeloNoDisponible(
                "La instalación de Jobicy está incompleta. Consulta la guía del README.",
                codigo="jobicy_no_configurado",
            ) from error
        raise ModeloNoDisponible(
            "Faltan dependencias para iniciar la extracción de CV. Consulta la guía del README.",
            codigo="jobicy_dependencias_ausentes",
        ) from error
    except Exception as error:
        raise ModeloNoDisponible(
            "No se pudo iniciar la extracción de CV.",
            codigo="jobicy_carga_fallida",
        ) from error
    finally:
        sys.path.pop(0)


def _extraer_habilidades(texto: str) -> list[str]:
    # Evita cargar varias copias del modelo si llegan solicitudes a la vez.
    with _model_lock:
        extractor = _cargar_extractor(
            settings.resolve_path(settings.jobicy_model_dir), settings.jobicy_threads
        )
    try:
        resultado = extractor.extract(texto, mode=settings.jobicy_mode, input_format="text")
        return resultado["skills"]
    except ValueError as error:
        raise ProcesamientoCVInvalido("No se pudo procesar el texto extraído del CV.") from error
    except Exception as error:
        raise ModeloNoDisponible(
            "No se pudo completar la extracción de este CV.",
            codigo="jobicy_procesamiento_fallido",
        ) from error


def indice_mes(fecha):
    mes, anio = fecha.casefold().split()
    return int(anio) * 12 + MESES[mes.rstrip(".")] - 1


def calcular_meses_de_periodos(experiencia):
    """Cuenta meses transcurridos en rangos cerrados y evita duplicar solapamientos."""
    if not experiencia:
        return None

    meses = set()
    for periodo in PATRON_PERIODO.finditer(experiencia):
        inicio = indice_mes(periodo.group("inicio"))
        fin = indice_mes(periodo.group("fin"))
        if fin > inicio:
            meses.update(range(inicio, fin))
    return len(meses) if meses else None


def leer_lista(texto):
    if not texto:
        return []
    valores = [parte.strip(" \t•-") for parte in re.split(r"[,;\n]", texto)]
    return list(dict.fromkeys(valor for valor in valores if valor))


def str_cv_a_perfil(texto: str) -> PerfilDTO:
    """Aplica Jobicy en CPU y reconoce los demás campos por sus encabezados."""
    texto = limpiar_texto(texto)
    if not texto:
        raise PDFInvalido("El CV no contiene texto para procesar.")
    if len(texto) > settings.max_cv_chars:
        raise PDFDemasiadoGrande("El texto del CV supera el límite permitido.")

    secciones = separar_secciones(texto)
    experiencia = secciones.get("experiencia_texto")
    return PerfilDTO(
        perfil_id=f"perfil_{uuid4().hex}",
        habilidades=_extraer_habilidades(texto),
        educacion_texto=secciones.get("educacion_texto"),
        experiencia_texto=experiencia,
        experiencia_meses=calcular_meses_de_periodos(experiencia),
        cargo_objetivo=secciones.get("cargo_objetivo"),
        ubicaciones_preferidas=leer_lista(secciones.get("ubicaciones_preferidas")),
        modalidades_preferidas=leer_lista(secciones.get("modalidades_preferidas")),
    )
