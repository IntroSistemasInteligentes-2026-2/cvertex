"""Puente entre transcripciones confirmadas y respuestas textuales de entrevista."""

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_lote import Registro, VERSION_ESQUEMA
from app.domain.contratos_entrevista import validar_entrevistas, validar_respuestas_entrevista
from app.domain.contratos_voz import validar_transcripciones


def _lote(registros: list[Registro]) -> Registro:
    return {"version_esquema": VERSION_ESQUEMA, "registros": registros}


def validar_vinculos_voz(
    respuestas: list[Registro], transcripciones: list[Registro] | None, entrevistas: list[Registro],
) -> None:
    """Exige una transcripción confirmada, única y con texto idéntico por respuesta de voz."""
    validar_respuestas_entrevista(_lote(respuestas))
    validar_entrevistas(_lote(entrevistas))
    voces = [(i, r) for i, r in enumerate(respuestas) if r["origen_respuesta"] == "voz"]
    if transcripciones is None:
        if voces:
            raise ErrorValidacion("transcripcion_requerida", "respuestas_entrevista", "La voz exige transcripciones validadas.")
        return
    validar_transcripciones(_lote(transcripciones))
    por_id = {t["transcripcion_id"]: t for t in transcripciones}
    por_entrevista = {e["entrevista_id"]: {p["pregunta_id"] for p in e["preguntas"]} for e in entrevistas}
    usadas: set[str] = set()
    for indice, respuesta in voces:
        ruta = f"respuestas_entrevista.registros[{indice}]"
        if respuesta["pregunta_id"] not in por_entrevista.get(respuesta["entrevista_id"], set()):
            raise ErrorValidacion("referencia_inexistente", f"{ruta}.pregunta_id", "La pregunta no pertenece a esa entrevista.")
        identificador = respuesta["transcripcion_id"]
        transcripcion = por_id.get(identificador)
        if transcripcion is None:
            raise ErrorValidacion("referencia_inexistente", f"{ruta}.transcripcion_id", "No existe la transcripción referida.")
        if identificador in usadas:
            raise ErrorValidacion("transcripcion_reutilizada", f"{ruta}.transcripcion_id", "Una transcripción no puede respaldar varias respuestas.")
        usadas.add(identificador)
        if transcripcion["estado_procesamiento"] != "generada" or transcripcion["estado_confirmacion"] not in ("confirmada", "corregida"):
            raise ErrorValidacion("transcripcion_no_confirmada", f"{ruta}.transcripcion_id", "La transcripción debe estar generada y confirmada o corregida.")
        if respuesta["texto_respuesta"] != transcripcion["texto_final"]:
            raise ErrorValidacion("texto_no_confirmado", f"{ruta}.texto_respuesta", "Debe coincidir exactamente con texto_final.")


def respuesta_desde_transcripcion(
    transcripcion: Registro, transcripciones: list[Registro], entrevista: Registro,
    pregunta_id: str, respuesta_id: str,
) -> Registro:
    """Construye una respuesta de voz sin copiar texto automático pendiente."""
    if type(transcripcion) is not dict:
        raise ErrorValidacion("tipo_invalido", "transcripcion", "Se esperaba un registro de transcripción.")
    validar_transcripciones(_lote(transcripciones))
    registro = next((t for t in transcripciones if t["transcripcion_id"] == transcripcion.get("transcripcion_id")), None)
    if registro is None:
        raise ErrorValidacion("referencia_inexistente", "transcripcion.transcripcion_id", "No existe en el conjunto de transcripciones.")
    if registro != transcripcion:
        raise ErrorValidacion("referencia_incompatible", "transcripcion", "El registro no coincide con el conjunto validado.")
    if registro["estado_procesamiento"] != "generada" or registro["estado_confirmacion"] not in ("confirmada", "corregida"):
        raise ErrorValidacion("transcripcion_no_confirmada", "transcripcion", "Se requiere confirmación o corrección explícita.")
    respuesta = {
        "respuesta_id": respuesta_id,
        "entrevista_id": entrevista["entrevista_id"],
        "pregunta_id": pregunta_id,
        "texto_respuesta": registro["texto_final"],
        "origen_respuesta": "voz",
        "transcripcion_id": registro["transcripcion_id"],
    }
    validar_vinculos_voz([respuesta], transcripciones, [entrevista])
    return respuesta
