"""Contratos 1.0.0 de la entrevista escrita (secciones 7 y 8 del plan)."""

from functools import partial
from typing import Any

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_lote import (
    Registro,
    _admite_null,
    _campos,
    _categoria,
    _entero,
    _lista_de,
    _texto,
    _unicos,
    _validar_archivo,
)

CRITERIOS = ("pertinencia", "cobertura", "razonamiento", "claridad")
_ID = _texto
_VERSION = partial(_entero, minimo=1)
_PUNTAJE = partial(_entero, minimo=0, maximo=2)
_RUBRICA = dict.fromkeys(CRITERIOS, _texto)
_SOLICITUD = {
    "entrevista_id": _ID,
    "perfil_id": _ID,
    "version_perfil": _VERSION,
    "vacante_id": _ID,
    "version_vacante": _VERSION,
    "cantidad_preguntas": partial(_entero, minimo=3, maximo=5),
    "modalidad_respuesta": partial(_categoria, permitidas=("texto", "voz")),
}
_PREGUNTA = {
    "pregunta_id": _ID,
    "orden": partial(_entero, minimo=1, maximo=5),
    "texto_pregunta": _texto,
    "requisito_evaluado": _texto,
    "rubrica": partial(_campos, reglas=_RUBRICA),
}
_ENTREVISTA = {
    "entrevista_id": _ID,
    "perfil_id": _ID,
    "version_perfil": _VERSION,
    "vacante_id": _ID,
    "version_vacante": _VERSION,
    "estado": partial(_categoria, permitidas=("preparada", "en_curso", "finalizada", "error")),
    "version_rubrica": _texto,
    "preguntas": _lista_de(partial(_campos, reglas=_PREGUNTA)),
}
_RESPUESTA = {
    "respuesta_id": _ID,
    "entrevista_id": _ID,
    "pregunta_id": _ID,
    "texto_respuesta": _texto,
    "origen_respuesta": partial(_categoria, permitidas=("texto", "voz")),
    "transcripcion_id": _admite_null(_ID),
}
_EVALUACION = {
    "respuesta_id": _ID,
    "pregunta_id": _ID,
    "version_rubrica": _texto,
    "puntajes": partial(_campos, reglas=dict.fromkeys(CRITERIOS, _PUNTAJE)),
    "fortalezas": _lista_de(_texto),
    "omisiones": _lista_de(_texto),
    "sugerencia_mejora": _texto,
}


def _promedio(valor: Any, ruta: str) -> None:
    if type(valor) not in (int, float) or not 0 <= valor <= 2:
        raise ErrorValidacion("fuera_de_rango", ruta, "Se esperaba un número entre 0 y 2.")


_RESUMEN = {
    "entrevista_id": _ID,
    "respuestas_evaluadas": partial(_entero, minimo=0),
    "promedio_por_criterio": partial(_campos, reglas=dict.fromkeys(CRITERIOS, _admite_null(_promedio))),
    "fortalezas": _lista_de(_texto),
    "acciones_mejora": _lista_de(_texto),
}


def validar_solicitudes_entrevista(documento: Any) -> list[Registro]:
    return _validar_archivo(documento, partial(_campos, reglas=_SOLICITUD), ("entrevista_id",))


def _validar_entrevista(valor: Any, ruta: str) -> None:
    entrevista = _campos(valor, ruta, _ENTREVISTA)
    preguntas = entrevista["preguntas"]
    if not 3 <= len(preguntas) <= 5:
        raise ErrorValidacion("cantidad_preguntas_invalida", f"{ruta}.preguntas", "Se requieren de 3 a 5 preguntas.")
    _unicos(preguntas, ("pregunta_id",), f"{ruta}.preguntas")
    if [pregunta["orden"] for pregunta in preguntas] != list(range(1, len(preguntas) + 1)):
        raise ErrorValidacion("orden_invalido", f"{ruta}.preguntas", "El orden debe ser consecutivo desde 1.")


def validar_entrevistas(documento: Any) -> list[Registro]:
    registros = _validar_archivo(documento, _validar_entrevista, ("entrevista_id",))
    ids = [pregunta["pregunta_id"] for entrevista in registros for pregunta in entrevista["preguntas"]]
    if len(ids) != len(set(ids)):
        raise ErrorValidacion("duplicado", "$.registros.preguntas", "pregunta_id debe ser único en el lote.")
    return registros


def _validar_respuesta(valor: Any, ruta: str) -> None:
    respuesta = _campos(valor, ruta, _RESPUESTA)
    if respuesta["origen_respuesta"] == "voz":
        if respuesta["transcripcion_id"] is None:
            raise ErrorValidacion("valor_invalido", f"{ruta}.transcripcion_id", "Voz exige una transcripción confirmada.")
    elif respuesta["transcripcion_id"] is not None:
        raise ErrorValidacion("valor_invalido", f"{ruta}.transcripcion_id", "Texto exige null.")


def validar_respuestas_entrevista(documento: Any) -> list[Registro]:
    return _validar_archivo(documento, _validar_respuesta, ("respuesta_id",))


def validar_evaluaciones_respuesta(documento: Any) -> list[Registro]:
    return _validar_archivo(documento, partial(_campos, reglas=_EVALUACION), ("respuesta_id",))


def _validar_resumen(valor: Any, ruta: str) -> None:
    resumen = _campos(valor, ruta, _RESUMEN)
    promedios = resumen["promedio_por_criterio"]
    if resumen["respuestas_evaluadas"] == 0 and any(valor is not None for valor in promedios.values()):
        raise ErrorValidacion("valor_invalido", f"{ruta}.promedio_por_criterio", "Sin respuestas evaluadas, los promedios son null.")
    if resumen["respuestas_evaluadas"] > 0 and any(valor is None for valor in promedios.values()):
        raise ErrorValidacion("valor_invalido", f"{ruta}.promedio_por_criterio", "Con evaluaciones, los promedios son números.")


def validar_resumenes_entrevista(documento: Any) -> list[Registro]:
    return _validar_archivo(documento, _validar_resumen, ("entrevista_id",))
