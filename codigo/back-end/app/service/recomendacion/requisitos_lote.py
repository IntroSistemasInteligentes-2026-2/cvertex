"""Comprobaciones profesionales reutilizables para los recomendadores."""

from unicodedata import normalize

from app.domain.contratos_lote import Registro

VERSION_POLITICA = "requisitos_v1"


def _clave_habilidad(habilidad: str) -> str:
    return normalize("NFC", " ".join(habilidad.lower().split()))


def comprobar_requisitos(perfil: Registro, vacante: Registro) -> list[Registro]:
    """Compara habilidades declaradas y experiencia en registros ya validados."""
    declaradas = {_clave_habilidad(habilidad) for habilidad in perfil["habilidades"]}
    requeridas = dict.fromkeys(_clave_habilidad(habilidad) for habilidad in vacante["habilidades_requeridas"])
    comprobaciones = [
        {
            "requisito": "habilidad",
            "estado": "cumple" if habilidad in declaradas else "sin_evidencia",
            "valor_perfil": habilidad if habilidad in declaradas else None,
            "valor_requerido": habilidad,
        }
        for habilidad in requeridas
    ]

    minimo = vacante["experiencia_minima_meses"]
    if minimo is None:
        return comprobaciones

    experiencia = perfil["experiencia_meses"]
    if minimo == 0 or (experiencia is not None and experiencia >= minimo):
        estado = "cumple"
    elif experiencia is None:
        estado = "sin_evidencia"
    else:
        estado = "no_cumple"

    comprobaciones.append({
        "requisito": "experiencia_minima_meses",
        "estado": estado,
        "valor_perfil": experiencia,
        "valor_requerido": minimo,
    })
    return comprobaciones
