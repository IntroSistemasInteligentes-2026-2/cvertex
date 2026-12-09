"""Integridad entre archivos de CVertex y carga de entradas del recomendador."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_lote import (
    Registro,
    leer_json,
    validar_perfiles,
    validar_solicitudes,
    validar_vacantes,
)

ClaveVersionada = tuple[str, int]


def _perfil(registro: Registro) -> ClaveVersionada:
    return registro["perfil_id"], registro["version_perfil"]


def _vacante(registro: Registro) -> ClaveVersionada:
    return registro["vacante_id"], registro["version_vacante"]


def _candidatas(registro: Registro) -> set[ClaveVersionada]:
    return {_vacante(candidata) for candidata in registro["vacantes_candidatas"]}


def _exigir_referencia(
    clave: ClaveVersionada,
    existentes: set[ClaveVersionada],
    ruta: str,
) -> None:
    if clave not in existentes:
        identificador, version = clave
        raise ErrorValidacion(
            "referencia_inexistente", ruta, f"No existe {identificador} en la versión {version}."
        )


def validar_referencias_solicitudes(
    perfiles: list[Registro],
    vacantes: list[Registro],
    solicitudes: list[Registro],
) -> None:
    """Comprueba los pares de ID y versión en lotes con estructura validada."""
    perfiles_existentes = {_perfil(perfil) for perfil in perfiles}
    vacantes_existentes = {_vacante(vacante) for vacante in vacantes}
    for indice, solicitud in enumerate(solicitudes):
        ruta = f"solicitudes_recomendacion.json $.registros[{indice}]"
        _exigir_referencia(_perfil(solicitud), perfiles_existentes, f"{ruta}.perfil_id")
        for posicion, candidata in enumerate(solicitud["vacantes_candidatas"]):
            _exigir_referencia(
                _vacante(candidata), vacantes_existentes, f"{ruta}.vacantes_candidatas[{posicion}]"
            )


def validar_origen_perfiles(perfiles: list[Registro], documentos: list[Registro]) -> None:
    """Comprueba la procedencia en un paquete que incluye documentos de entrada."""
    identificadores = {documento["documento_id"] for documento in documentos}
    for indice, perfil in enumerate(perfiles):
        documento_id = perfil["documento_id"]
        if documento_id not in identificadores:
            raise ErrorValidacion(
                "referencia_inexistente",
                f"perfiles.json $.registros[{indice}].documento_id",
                f"No existe el documento {documento_id}.",
            )


def validar_referencias_rankings(rankings: list[Registro], solicitudes: list[Registro]) -> None:
    """Comprueba que las ejecuciones correspondan a sus solicitudes validadas."""
    solicitudes_por_id = {solicitud["solicitud_id"]: solicitud for solicitud in solicitudes}
    for indice, ranking in enumerate(rankings):
        ruta = f"rankings $.registros[{indice}]"
        solicitud_id = ranking["solicitud_id"]
        solicitud = solicitudes_por_id.get(solicitud_id)
        if solicitud is None:
            raise ErrorValidacion(
                "referencia_inexistente", f"{ruta}.solicitud_id", f"No existe la solicitud {solicitud_id}."
            )

        if _perfil(ranking) != _perfil(solicitud):
            raise ErrorValidacion(
                "solicitud_incompatible", f"{ruta}.perfil_id", "El perfil y su versión deben coincidir con la solicitud."
            )
        if ranking["metodo"] != solicitud["metodo"]:
            raise ErrorValidacion(
                "solicitud_incompatible", f"{ruta}.metodo", "El método debe coincidir con la solicitud."
            )

        candidatas = _candidatas(solicitud)
        if _candidatas(ranking) != candidatas:
            raise ErrorValidacion(
                "solicitud_incompatible",
                f"{ruta}.vacantes_candidatas",
                "Las vacantes y sus versiones deben coincidir con los candidatos de la solicitud.",
            )
        resultados = ranking["resultados"]
        if len(resultados) > solicitud["limite"]:
            raise ErrorValidacion("fuera_de_rango", f"{ruta}.resultados", "Se excede el límite de la solicitud.")
        for posicion, resultado in enumerate(resultados):
            _exigir_referencia(_vacante(resultado), candidatas, f"{ruta}.resultados[{posicion}]")


def validar_referencias_etiquetas(
    perfiles: list[Registro],
    vacantes: list[Registro],
    etiquetas: list[Registro],
) -> None:
    """Comprueba las entidades y versiones de cada par etiquetado."""
    perfiles_existentes = {_perfil(perfil) for perfil in perfiles}
    vacantes_existentes = {_vacante(vacante) for vacante in vacantes}
    for indice, etiqueta in enumerate(etiquetas):
        ruta = f"etiquetas $.registros[{indice}]"
        _exigir_referencia(_perfil(etiqueta), perfiles_existentes, f"{ruta}.perfil_id")
        _exigir_referencia(_vacante(etiqueta), vacantes_existentes, f"{ruta}.vacante_id")


def validar_cobertura_evaluacion(
    solicitudes: list[Registro],
    etiquetas_consenso: list[Registro],
) -> None:
    """Comprueba el conjunto elegido para la comparación a cinco resultados."""
    pares_etiquetados = {(_perfil(etiqueta), _vacante(etiqueta)) for etiqueta in etiquetas_consenso}
    candidatas_por_perfil: dict[ClaveVersionada, set[ClaveVersionada]] = {}
    if not solicitudes:
        raise ErrorValidacion("solicitudes_insuficientes", "evaluacion", "Se necesita al menos una solicitud.")
    for indice, solicitud in enumerate(solicitudes):
        ruta = f"evaluacion.solicitudes[{indice}].vacantes_candidatas"
        candidatas = _candidatas(solicitud)
        if len(candidatas) < 5:
            raise ErrorValidacion("candidatas_insuficientes", ruta, "Se necesitan al menos cinco candidatos.")
        perfil = _perfil(solicitud)
        base = candidatas_por_perfil.setdefault(perfil, candidatas)
        if candidatas != base:
            raise ErrorValidacion("candidatas_distintas", ruta, "El perfil debe compartir candidatos entre métodos.")
        faltantes = sorted(candidata for candidata in candidatas if (perfil, candidata) not in pares_etiquetados)
        if faltantes:
            raise ErrorValidacion(
                "etiquetas_incompletas", ruta, f"Faltan {len(faltantes)} etiquetas de consenso, incluida {faltantes[0]}."
            )


def _leer_validado(archivo: Path, validar: Callable[[Any], list[Registro]]) -> list[Registro]:
    contenido = leer_json(archivo)
    try:
        return validar(contenido)
    except ErrorValidacion as error:
        raise ErrorValidacion(error.codigo, f"{archivo} {error.ruta}", error.detalle) from error


def cargar_entradas_recomendacion(
    directorio: str | Path,
) -> tuple[list[Registro], list[Registro], list[Registro]]:
    """Carga y valida los perfiles, vacantes y solicitudes del directorio."""
    raiz = Path(directorio)
    perfiles = _leer_validado(raiz / "perfiles.json", validar_perfiles)
    vacantes = _leer_validado(raiz / "vacantes.json", validar_vacantes)
    solicitudes = _leer_validado(raiz / "solicitudes_recomendacion.json", validar_solicitudes)
    validar_referencias_solicitudes(perfiles, vacantes, solicitudes)
    return perfiles, vacantes, solicitudes
