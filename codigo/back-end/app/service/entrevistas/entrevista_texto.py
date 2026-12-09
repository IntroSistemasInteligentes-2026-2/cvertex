"""Flujo reutilizable de entrevistas escritas con una línea base de reglas explícita."""

from app.domain.motores_entrevista import GeneradorPreguntas, EvaluadorRespuesta

import json
import re
from copy import deepcopy
from math import isclose
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile
from unicodedata import normalize

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_lote import (
    Registro,
    VERSION_ESQUEMA,
    leer_json,
    validar_perfiles,
    validar_vacantes,
)
from app.domain.contratos_entrevista import (
    CRITERIOS,
    validar_entrevistas,
    validar_evaluaciones_respuesta,
    validar_respuestas_entrevista,
    validar_resumenes_entrevista,
    validar_solicitudes_entrevista,
)
from app.useCase.integrar_respuesta_voz import validar_vinculos_voz

VERSION_RUBRICA = "rubrica_v1"


def lote(registros: list[Registro]) -> Registro:
    return {"version_esquema": VERSION_ESQUEMA, "registros": registros}


def validar_referencias_solicitudes_entrevista(
    solicitudes: list[Registro], perfiles: list[Registro], vacantes: list[Registro]
) -> None:
    """Exige ID y versión exactos del perfil y de la vacante."""
    perfiles_disponibles = {(p["perfil_id"], p["version_perfil"]) for p in perfiles}
    vacantes_disponibles = {(v["vacante_id"], v["version_vacante"]) for v in vacantes}
    for indice, solicitud in enumerate(solicitudes):
        for tipo, disponibles, clave in (
            ("perfil", perfiles_disponibles, (solicitud["perfil_id"], solicitud["version_perfil"])),
            ("vacante", vacantes_disponibles, (solicitud["vacante_id"], solicitud["version_vacante"])),
        ):
            if clave not in disponibles:
                raise ErrorValidacion("referencia_inexistente", f"solicitudes_entrevista.registros[{indice}].{tipo}_id", f"No existe {clave}.")


def validar_referencias_entrevistas(entrevistas: list[Registro], solicitudes: list[Registro]) -> None:
    por_id = {solicitud["entrevista_id"]: solicitud for solicitud in solicitudes}
    for indice, entrevista in enumerate(entrevistas):
        solicitud = por_id.get(entrevista["entrevista_id"])
        if solicitud is None:
            raise ErrorValidacion("referencia_inexistente", f"entrevistas.registros[{indice}].entrevista_id", "No existe la solicitud.")
        for campo in ("perfil_id", "version_perfil", "vacante_id", "version_vacante"):
            if entrevista[campo] != solicitud[campo]:
                raise ErrorValidacion("solicitud_incompatible", f"entrevistas.registros[{indice}].{campo}", "Debe coincidir con la solicitud.")
        if len(entrevista["preguntas"]) != solicitud["cantidad_preguntas"]:
            raise ErrorValidacion("cantidad_preguntas_invalida", f"entrevistas.registros[{indice}].preguntas", "Debe coincidir con la solicitud.")


def validar_referencias_respuestas(respuestas: list[Registro], entrevistas: list[Registro]) -> None:
    por_id = {entrevista["entrevista_id"]: entrevista for entrevista in entrevistas}
    pares = set()
    for indice, respuesta in enumerate(respuestas):
        ruta = f"respuestas_entrevista.registros[{indice}]"
        entrevista = por_id.get(respuesta["entrevista_id"])
        if entrevista is None or respuesta["pregunta_id"] not in {p["pregunta_id"] for p in entrevista["preguntas"]}:
            raise ErrorValidacion("referencia_inexistente", f"{ruta}.pregunta_id", "La pregunta no pertenece a la entrevista.")
        par = respuesta["entrevista_id"], respuesta["pregunta_id"]
        if par in pares:
            raise ErrorValidacion("duplicado", ruta, "Solo se admite una respuesta por pregunta.")
        pares.add(par)


def validar_referencias_evaluaciones(
    evaluaciones: list[Registro], respuestas: list[Registro], entrevistas: list[Registro]
) -> None:
    por_respuesta = {r["respuesta_id"]: r for r in respuestas}
    por_entrevista = {e["entrevista_id"]: e for e in entrevistas}
    for indice, evaluacion in enumerate(evaluaciones):
        ruta = f"evaluaciones_respuesta.registros[{indice}]"
        respuesta = por_respuesta.get(evaluacion["respuesta_id"])
        if respuesta is None or evaluacion["pregunta_id"] != respuesta["pregunta_id"]:
            raise ErrorValidacion("referencia_inexistente", f"{ruta}.respuesta_id", "La evaluación no coincide con una respuesta.")
        if evaluacion["version_rubrica"] != por_entrevista[respuesta["entrevista_id"]]["version_rubrica"]:
            raise ErrorValidacion("rubrica_incompatible", f"{ruta}.version_rubrica", "Debe coincidir con la entrevista.")


def validar_referencias_resumenes(
    resumenes: list[Registro], evaluaciones: list[Registro], respuestas: list[Registro], entrevistas: list[Registro]
) -> None:
    ids = {e["entrevista_id"] for e in entrevistas}
    respuesta_por_id = {r["respuesta_id"]: r for r in respuestas}
    conteos = {identificador: 0 for identificador in ids}
    for evaluacion in evaluaciones:
        conteos[respuesta_por_id[evaluacion["respuesta_id"]]["entrevista_id"]] += 1
    if {r["entrevista_id"] for r in resumenes} != ids:
        raise ErrorValidacion("referencia_inexistente", "resumenes_entrevista", "Se requiere un resumen por entrevista.")
    for indice, resumen in enumerate(resumenes):
        if resumen["respuestas_evaluadas"] != conteos[resumen["entrevista_id"]]:
            raise ErrorValidacion("conteo_incompatible", f"resumenes_entrevista.registros[{indice}].respuestas_evaluadas", "El conteo no coincide.")
        asociadas = [e for e in evaluaciones if respuesta_por_id[e["respuesta_id"]]["entrevista_id"] == resumen["entrevista_id"]]
        for criterio in CRITERIOS:
            esperado = mean(e["puntajes"][criterio] for e in asociadas) if asociadas else None
            actual = resumen["promedio_por_criterio"][criterio]
            if (esperado is None and actual is not None) or (esperado is not None and not isclose(actual, esperado, abs_tol=1e-9)):
                raise ErrorValidacion("promedio_incompatible", f"resumenes_entrevista.registros[{indice}].promedio_por_criterio.{criterio}", "El promedio no coincide con las evaluaciones.")


class GeneradorReglas:
    """Plantillas ancladas solo a habilidades y experiencia explícitas de la oferta."""

    def generar(self, solicitud: Registro, perfil: Registro, vacante: Registro) -> list[Registro]:
        requisitos = list(dict.fromkeys(vacante["habilidades_requeridas"]))
        minimo = vacante["experiencia_minima_meses"]
        if minimo is not None and minimo > 0:
            requisitos.append("experiencia_minima_meses")
        if not requisitos:
            raise ErrorValidacion("requisitos_insuficientes", "vacante.habilidades_requeridas", "No hay requisitos explícitos para generar preguntas.")
        preguntas = []
        for indice in range(solicitud["cantidad_preguntas"]):
            requisito = requisitos[indice % len(requisitos)]
            if requisito == "experiencia_minima_meses":
                contexto = f"el mínimo declarado de {minimo} meses de experiencia"
                texto = f"Para el cargo {vacante['cargo']}, describe una actividad relacionada con {contexto} y cómo verificaste su resultado."
            else:
                contexto = f"la habilidad {requisito}"
                texto = f"Para el cargo {vacante['cargo']}, describe cómo aplicarías {contexto} y cómo verificarías el resultado."
            if indice >= len(requisitos):
                texto += " Incluye un segundo ejemplo distinto al anterior."
            preguntas.append({
                "pregunta_id": f"{solicitud['entrevista_id']}_pregunta_{indice + 1:02d}",
                "orden": indice + 1,
                "texto_pregunta": texto,
                "requisito_evaluado": requisito,
                "rubrica": {
                    "pertinencia": f"Relaciona la respuesta con {contexto}.",
                    "cobertura": "Explica una aplicación y una forma de verificar el resultado.",
                    "razonamiento": "Justifica por qué seguiría los pasos descritos.",
                    "claridad": "Organiza la explicación de manera comprensible.",
                },
            })
        return preguntas


def _palabras(texto: str) -> list[str]:
    return re.findall(r"[\w]+", normalize("NFC", texto).lower())


class EvaluadorReglas:
    """Puntúa señales textuales observables; devuelve None si falta anclaje literal.

    Los valores son indicadores provisionales, no juicios de competencia profesional.
    """

    def evaluar(self, pregunta: Registro, respuesta: Registro, version_rubrica: str) -> Registro | None:
        texto = respuesta["texto_respuesta"]
        palabras = _palabras(texto)
        requisito = pregunta["requisito_evaluado"]
        if requisito == "experiencia_minima_meses":
            anclada = "experiencia" in palabras and ("meses" in palabras or "años" in palabras)
        else:
            anclada = set(_palabras(requisito.replace("_", " "))).issubset(set(palabras))
        if not anclada or len(palabras) < 8:
            return None
        explicacion = any(p in palabras for p in ("porque", "debido", "para"))
        pasos = any(p in palabras for p in ("primero", "luego", "después", "finalmente"))
        verificacion = any(p in palabras for p in ("verificar", "verificaría", "validar", "validaría", "comprobar", "comprobaría"))
        puntajes = {
            "pertinencia": 1,  # La coincidencia literal no demuestra pertinencia técnica.
            "cobertura": 2 if verificacion and len(palabras) >= 14 else 1 if verificacion or len(palabras) >= 14 else 0,
            "razonamiento": 2 if explicacion and pasos else 1 if explicacion or pasos else 0,
            "claridad": 2 if 8 <= len(palabras) <= 60 and texto.rstrip().endswith((".", "?", "!")) else 1,
        }
        etiqueta = "el mínimo de experiencia" if requisito == "experiencia_minima_meses" else requisito
        fortalezas = [f"Menciona explícitamente {etiqueta}."]
        if verificacion:
            fortalezas.append("Menciona una acción de verificación.")
        omisiones = []
        if not verificacion:
            omisiones.append("No se detectó una acción explícita de verificación.")
        if not explicacion:
            omisiones.append("No se detectó una justificación explícita.")
        sugerencia = " ".join(omisiones) if omisiones else "Solicita revisión humana de la calidad técnica y aporta evidencia concreta de los resultados."
        return {
            "respuesta_id": respuesta["respuesta_id"], "pregunta_id": pregunta["pregunta_id"],
            "version_rubrica": version_rubrica, "puntajes": puntajes,
            "fortalezas": fortalezas, "omisiones": omisiones,
            "sugerencia_mejora": sugerencia,
        }


def cargar_entradas_entrevista(directorio: str | Path) -> tuple[list[Registro], list[Registro]]:
    raiz = Path(directorio)
    solicitudes = validar_solicitudes_entrevista(leer_json(raiz / "solicitudes_entrevista.json"))
    respuestas = validar_respuestas_entrevista(leer_json(raiz / "respuestas_entrevista.json"))
    return solicitudes, respuestas


def exportar_resultados_entrevista(
    directorio: str | Path, entrevistas: list[Registro], evaluaciones: list[Registro],
    resumenes: list[Registro], solicitudes: list[Registro], respuestas: list[Registro],
    transcripciones: list[Registro] | None = None,
) -> dict[str, Path]:
    """Valida las cinco relaciones antes de escribir las tres salidas de la fase 07."""
    validar_solicitudes_entrevista(lote(solicitudes))
    validar_respuestas_entrevista(lote(respuestas))
    validar_entrevistas(lote(entrevistas))
    validar_evaluaciones_respuesta(lote(evaluaciones))
    validar_resumenes_entrevista(lote(resumenes))
    validar_referencias_entrevistas(entrevistas, solicitudes)
    validar_referencias_respuestas(respuestas, entrevistas)
    validar_vinculos_voz(respuestas, transcripciones, entrevistas)
    validar_referencias_evaluaciones(evaluaciones, respuestas, entrevistas)
    validar_referencias_resumenes(resumenes, evaluaciones, respuestas, entrevistas)
    raiz = Path(directorio)
    raiz.mkdir(parents=True, exist_ok=True)
    salidas = {
        "entrevistas.json": entrevistas,
        "evaluaciones_respuesta.json": evaluaciones,
        "resumenes_entrevista.json": resumenes,
    }
    for nombre, registros in salidas.items():
        destino = raiz / nombre
        contenido = json.dumps(lote(registros), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        archivo = NamedTemporaryFile(dir=raiz, mode="w", encoding="utf-8", newline="\n", suffix=".tmp", delete=False)
        temporal = Path(archivo.name)
        try:
            with archivo:
                archivo.write(contenido)
            temporal.replace(destino)
        finally:
            temporal.unlink(missing_ok=True)
    return {nombre: raiz / nombre for nombre in salidas}
