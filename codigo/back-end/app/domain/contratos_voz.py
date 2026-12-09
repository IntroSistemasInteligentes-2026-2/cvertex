"""Contrato 1.0.0 para transcripciones de audio; independiente del Notebook 07."""

import re
from math import isfinite
from typing import Any

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_lote import (
    Registro,
    _admite_null,
    _campos,
    _categoria,
    _lista_de,
    _texto,
    _validar_archivo,
)


def _segundos(valor: Any, ruta: str) -> None:
    if type(valor) not in (int, float) or not isfinite(valor) or valor < 0:
        raise ErrorValidacion("duracion_invalida", ruta, "Se esperaba un número finito no negativo.")


_SEGMENTO = {"inicio": _segundos, "fin": _segundos, "texto": _texto}
_ERROR = {"codigo": _texto, "detalle": _texto}
_TRANSCRIPCION = {
    "transcripcion_id": _texto,
    "audio_ref": _texto,
    "texto_transcrito": _admite_null(_texto),
    "texto_final": _admite_null(_texto),
    "idioma": _admite_null(_texto),
    "origen_idioma": _admite_null(lambda v, r: _categoria(v, r, permitidas=("configurado", "detectado"))),
    "modelo": _texto,
    "dispositivo": lambda v, r: _categoria(v, r, permitidas=("cpu",)),
    "tipo_computo": lambda v, r: _categoria(v, r, permitidas=("int8", "float32")),
    "estado_procesamiento": lambda v, r: _categoria(v, r, permitidas=("generada", "fallida")),
    "estado_confirmacion": lambda v, r: _categoria(v, r, permitidas=("pendiente", "confirmada", "corregida", "no_aplica")),
    "segmentos": _lista_de(lambda v, r: _campos(v, r, _SEGMENTO)),
    "duracion_audio_segundos": _admite_null(_segundos),
    "tiempo_transcripcion_segundos": _admite_null(_segundos),
    "advertencias": _lista_de(_texto),
    "error": _admite_null(lambda v, r: _campos(v, r, _ERROR)),
}


def _validar_transcripcion(valor: Any, ruta: str) -> None:
    registro = _campos(valor, ruta, _TRANSCRIPCION)
    if set(registro) != set(_TRANSCRIPCION):
        raise ErrorValidacion("campos_invalidos", ruta, "La transcripción contiene campos ausentes o adicionales.")
    if registro["idioma"] is not None and re.fullmatch(r"[a-z]{2,3}", registro["idioma"]) is None:
        raise ErrorValidacion("idioma_invalido", f"{ruta}.idioma", "Se esperaba un código de idioma ISO corto.")
    if (registro["idioma"] is None) != (registro["origen_idioma"] is None):
        raise ErrorValidacion("idioma_invalido", ruta, "Idioma y origen deben estar ambos presentes o ausentes.")
    inicio_anterior = -1.0
    for indice, segmento in enumerate(registro["segmentos"]):
        if set(segmento) != set(_SEGMENTO) or segmento["fin"] <= segmento["inicio"]:
            raise ErrorValidacion("segmento_invalido", f"{ruta}.segmentos[{indice}]", "Segmento o intervalo inválido.")
        if segmento["inicio"] < inicio_anterior:
            raise ErrorValidacion("segmento_invalido", f"{ruta}.segmentos[{indice}]", "Los segmentos deben estar ordenados por inicio.")
        inicio_anterior = segmento["inicio"]
    if registro["estado_procesamiento"] == "fallida":
        if (registro["texto_transcrito"] is not None or registro["texto_final"] is not None
                or registro["segmentos"] or registro["estado_confirmacion"] != "no_aplica"
                or registro["error"] is None):
            raise ErrorValidacion("estado_incompatible", ruta, "Una transcripción fallida no puede contener texto ni confirmación.")
        return
    if registro["error"] is not None or not registro["segmentos"] or registro["idioma"] is None:
        raise ErrorValidacion("estado_incompatible", ruta, "Una transcripción generada requiere segmentos y no admite error.")
    esperado = " ".join(s["texto"].strip() for s in registro["segmentos"])
    if registro["texto_transcrito"] != esperado:
        raise ErrorValidacion("texto_incompatible", f"{ruta}.texto_transcrito", "El texto debe coincidir con los segmentos.")
    estado = registro["estado_confirmacion"]
    if estado == "pendiente" and registro["texto_final"] is not None:
        raise ErrorValidacion("confirmacion_invalida", ruta, "Texto automático pendiente no equivale a texto confirmado.")
    if estado == "confirmada" and registro["texto_final"] != registro["texto_transcrito"]:
        raise ErrorValidacion("confirmacion_invalida", ruta, "La confirmación sin corrección conserva el texto transcrito.")
    if estado == "corregida" and (registro["texto_final"] is None or registro["texto_final"] == registro["texto_transcrito"]):
        raise ErrorValidacion("confirmacion_invalida", ruta, "Una corrección requiere texto final distinto del automático.")
    if estado == "no_aplica":
        raise ErrorValidacion("confirmacion_invalida", ruta, "Una transcripción generada requiere confirmación pendiente o explícita.")


def validar_transcripciones(documento: Any) -> list[Registro]:
    """Valida contenedor, IDs únicos, campos y coherencia entre estados y textos."""
    return _validar_archivo(documento, _validar_transcripcion, ("transcripcion_id",))
