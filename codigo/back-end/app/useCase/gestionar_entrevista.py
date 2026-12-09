from copy import deepcopy
from statistics import mean

from app.domain.contratos_lote import Registro, validar_perfiles, validar_vacantes
from app.domain.contratos_entrevista import (
    CRITERIOS, validar_entrevistas, validar_evaluaciones_respuesta,
    validar_respuestas_entrevista, validar_resumenes_entrevista, validar_solicitudes_entrevista,
)
from app.domain.motores_entrevista import EvaluadorRespuesta, GeneradorPreguntas
from app.exceptions.recomendacion import ErrorValidacion
from app.service.entrevistas.entrevista_texto import (
    EvaluadorReglas, GeneradorReglas, VERSION_RUBRICA, lote,
    validar_referencias_entrevistas, validar_referencias_evaluaciones,
    validar_referencias_respuestas, validar_referencias_resumenes,
    validar_referencias_solicitudes_entrevista,
)
from app.useCase.integrar_respuesta_voz import validar_vinculos_voz


def preparar_entrevista(
    solicitud: Registro, perfiles: list[Registro], vacantes: list[Registro],
    generador: GeneradorPreguntas | None = None,
) -> Registro:
    validar_solicitudes_entrevista(lote([solicitud]))
    validar_perfiles(lote(perfiles))
    validar_vacantes(lote(vacantes))
    validar_referencias_solicitudes_entrevista([solicitud], perfiles, vacantes)
    # La modalidad voz llega al evaluador como texto confirmado por el adaptador STT.
    perfil = next(p for p in perfiles if (p["perfil_id"], p["version_perfil"]) == (solicitud["perfil_id"], solicitud["version_perfil"]))
    vacante = next(v for v in vacantes if (v["vacante_id"], v["version_vacante"]) == (solicitud["vacante_id"], solicitud["version_vacante"]))
    entrevista = {
        "entrevista_id": solicitud["entrevista_id"],
        "perfil_id": solicitud["perfil_id"], "version_perfil": solicitud["version_perfil"],
        "vacante_id": solicitud["vacante_id"], "version_vacante": solicitud["version_vacante"],
        "estado": "preparada", "version_rubrica": VERSION_RUBRICA,
        "preguntas": (generador or GeneradorReglas()).generar(solicitud, perfil, vacante),
    }
    validar_entrevistas(lote([entrevista]))
    requisitos = set(vacante["habilidades_requeridas"])
    if vacante["experiencia_minima_meses"] is not None and vacante["experiencia_minima_meses"] > 0:
        requisitos.add("experiencia_minima_meses")
    if any(p["requisito_evaluado"] not in requisitos for p in entrevista["preguntas"]):
        raise ErrorValidacion("requisito_inexistente", "entrevista.preguntas", "Cada pregunta debe referirse a un requisito explícito de la vacante.")
    validar_referencias_entrevistas([entrevista], [solicitud])
    return entrevista


def evaluar_respuestas(
    entrevista: Registro, respuestas: list[Registro], evaluador: EvaluadorRespuesta | None = None,
    transcripciones: list[Registro] | None = None,
) -> tuple[Registro, list[Registro], Registro]:
    validar_entrevistas(lote([entrevista]))
    validar_respuestas_entrevista(lote(respuestas))
    validar_referencias_respuestas(respuestas, [entrevista])
    validar_vinculos_voz(respuestas, transcripciones, [entrevista])
    por_id = {p["pregunta_id"]: p for p in entrevista["preguntas"]}
    evaluaciones = []
    pendientes = []
    motor = evaluador or EvaluadorReglas()
    for respuesta in respuestas:
        evaluacion = motor.evaluar(por_id[respuesta["pregunta_id"]], respuesta, entrevista["version_rubrica"])
        if evaluacion is None:
            pendientes.append(respuesta["pregunta_id"])
        else:
            evaluaciones.append(evaluacion)
    validar_evaluaciones_respuesta(lote(evaluaciones))
    validar_referencias_evaluaciones(evaluaciones, respuestas, [entrevista])
    pendientes.extend(p["pregunta_id"] for p in entrevista["preguntas"] if p["pregunta_id"] not in {r["pregunta_id"] for r in respuestas})
    resumen = {
        "entrevista_id": entrevista["entrevista_id"],
        "respuestas_evaluadas": len(evaluaciones),
        "promedio_por_criterio": {c: mean(e["puntajes"][c] for e in evaluaciones) if evaluaciones else None for c in CRITERIOS},
        "fortalezas": list(dict.fromkeys(f for e in evaluaciones for f in e["fortalezas"])),
        "acciones_mejora": list(dict.fromkeys(
            [e["sugerencia_mejora"] for e in evaluaciones]
            + ([f"Revisión pendiente de: {', '.join(pendientes)}."] if pendientes else [])
        )),
    }
    validar_resumenes_entrevista(lote([resumen]))
    validar_referencias_resumenes([resumen], evaluaciones, respuestas, [entrevista])
    actualizada = deepcopy(entrevista)
    actualizada["estado"] = "finalizada" if not pendientes else "en_curso" if respuestas else "preparada"
    return actualizada, evaluaciones, resumen
