"""Orquesta entrevistas HTTP con los motores y contratos existentes de cvertex."""

import logging
from time import perf_counter

from uuid import uuid4

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_entrevista import (
    validar_entrevistas,
    validar_evaluaciones_respuesta,
    validar_respuestas_entrevista,
    validar_resumenes_entrevista,
)
from app.exceptions.inferencia_entrevista import ErrorInferencia
from app.service.entrevistas.entrevista_llm import crear_cliente_llm, seleccionar_motores
from app.exceptions.llm import ErrorLlamaCpp
from app.useCase.gestionar_entrevista import evaluar_respuestas, preparar_entrevista
from app.service.entrevistas.entrevista_texto import GeneradorReglas, lote, validar_referencias_evaluaciones

from app.configuration.settings import PROJECT_ROOT
from app.domain.entrevista_dto import CrearEntrevistaDTO, EntrevistaVistaDTO, RegistrarRespuestasDTO
from app.exceptions.entrevista import (
    EntrevistaEnConflicto, EntrevistaInferenciaInvalida, EntrevistaInvalida,
    EntrevistaModeloNoDisponible, EntrevistaNoEncontrada, EntrevistaTiempoAgotado,
)
from app.repository.entrevistas import RepositorioEntrevistas
from app.service.recomendacion.servicio import ServicioRecomendacion

MAX_INTENTOS_EVALUACION = 2  # Intento inicial y un reintento explícito entre solicitudes.
log = logging.getLogger(__name__)


class _EvaluadorConservandoValidas:
    """Entrega resultados persistidos al flujo original y limita las inferencias nuevas."""

    def __init__(self, previas: list[dict], intentos: dict[str, int], real, reintentar: bool):
        self.previas = {e["respuesta_id"]: e for e in previas}
        self.nuevas_validas = {}
        self.intentos = intentos
        self.real = real
        self.reintentar = reintentar

    def evaluar(self, pregunta: dict, respuesta: dict, version_rubrica: str):
        respuesta_id = respuesta["respuesta_id"]
        previa = self.previas.get(respuesta_id)
        if previa is not None:
            if (previa["pregunta_id"] != pregunta["pregunta_id"]
                    or previa["version_rubrica"] != version_rubrica):
                raise EntrevistaInferenciaInvalida("La evaluación guardada no coincide con la pregunta o rúbrica.")
            return previa
        usados = self.intentos.get(respuesta_id, 0)
        if usados == 0 or (self.reintentar and usados < MAX_INTENTOS_EVALUACION):
            self.intentos[respuesta_id] = usados + 1
            resultado = self.real.evaluar(pregunta, respuesta, version_rubrica)
            if resultado is not None:
                validar_evaluaciones_respuesta(lote([resultado]))
                if (resultado["respuesta_id"] != respuesta_id or
                        resultado["pregunta_id"] != pregunta["pregunta_id"] or
                        resultado["version_rubrica"] != version_rubrica):
                    raise EntrevistaInferenciaInvalida("La evaluación no coincide con la respuesta o rúbrica.")
                self.nuevas_validas[respuesta_id] = resultado
            return resultado
        return None


def _traducir_error(error: Exception, *, salida_motor: bool = False) -> Exception:
    if isinstance(error, ErrorValidacion):
        if salida_motor and error.codigo != "requisitos_insuficientes":
            return EntrevistaInferenciaInvalida(f"El motor devolvió datos fuera de contrato ({error.codigo}).")
        return EntrevistaInvalida(f"Datos de entrevista inválidos ({error.codigo}): {error.detalle}")
    if isinstance(error, ErrorInferencia):
        if error.codigo == "tiempo_espera_ollama":
            return EntrevistaTiempoAgotado("Ollama agotó el tiempo de espera.")
        if error.codigo in {"conexion_ollama", "modelo_no_disponible", "http_ollama"}:
            return EntrevistaModeloNoDisponible("Ollama o el modelo de entrevista no están disponibles.")
        return EntrevistaInferenciaInvalida(f"La inferencia de entrevista no fue válida ({error.codigo}).")
    if isinstance(error, ErrorLlamaCpp):
        if error.codigo in {"modelo_no_disponible", "gpu_no_disponible"}:
            return EntrevistaModeloNoDisponible(str(error))
        return EntrevistaInferenciaInvalida(f"La inferencia de entrevista no fue válida ({error.codigo}).")
    return error


class ServicioEntrevistas:
    def __init__(self, recomendaciones: ServicioRecomendacion, repositorio: RepositorioEntrevistas,
                 proveedor_factory=crear_cliente_llm):
        self.recomendaciones = recomendaciones
        self.repositorio = repositorio
        self.proveedor_factory = proveedor_factory

    @staticmethod
    def _vista(sesion: dict) -> EntrevistaVistaDTO:
        return EntrevistaVistaDTO(
            motor=sesion["motor"], metodo_generacion=sesion.get("metodo_generacion", sesion["motor"]),
            vacante_cargo=sesion["vacante"]["cargo"],
            entrevista=sesion["entrevista"], respuestas=sesion["respuestas"],
            evaluaciones=sesion["evaluaciones"], resumen=sesion["resumen"],
            modalidad_respuesta=sesion["solicitud"]["modalidad_respuesta"],
            transcripciones=sesion.get("transcripciones", []),
        )

    def _obtener(self, entrevista_id: str) -> tuple[dict, int]:
        if len(entrevista_id) > 90:
            raise EntrevistaNoEncontrada("Entrevista inexistente.")
        encontrado = self.repositorio.obtener(entrevista_id)
        if encontrado is None:
            raise EntrevistaNoEncontrada("Entrevista inexistente.")
        return encontrado

    def _motores(self, sesion: dict):
        modo = sesion["motor"]
        try:
            cliente = self.proveedor_factory() if modo == "llm" else None
        except ValueError as exc:
            raise EntrevistaModeloNoDisponible(str(exc)) from exc
        if cliente is not None:
            cliente.comprobar_disponibilidad()
        return seleccionar_motores(modo, sesion["perfil"], sesion["vacante"], cliente)

    def crear(self, solicitud: CrearEntrevistaDTO) -> EntrevistaVistaDTO:
        inicio_endpoint = perf_counter()
        perfil_adaptado, ranking = self.recomendaciones.preparar_contexto(
            solicitud.perfil, metodo=solicitud.metodo_recomendacion,
        )
        perfil = perfil_adaptado.model_dump(mode="json")
        if len(perfil["habilidades"]) > 40 or sum(map(len, perfil["habilidades"])) > 4000:
            raise EntrevistaInvalida("El perfil contiene demasiadas habilidades.")
        vacante = self.recomendaciones.obtener_vacante(solicitud.vacante_id, solicitud.version_vacante)
        if vacante is None:
            raise EntrevistaNoEncontrada("La vacante y versión indicadas no existen en el catálogo.")
        if not any((r.vacante_id, r.version_vacante) == (vacante.vacante_id, vacante.version_vacante)
                   for r in ranking.resultados):
            raise EntrevistaInvalida("La vacante no aparece en el top 5 calculado para este perfil.")
        vacante_datos = vacante.model_dump(mode="json")
        entrevista_id = f"entrevista_web_{uuid4().hex}"
        registro = {
            "entrevista_id": entrevista_id, "perfil_id": perfil["perfil_id"],
            "version_perfil": perfil["version_perfil"], "vacante_id": vacante.vacante_id,
            "version_vacante": vacante.version_vacante,
            "cantidad_preguntas": solicitud.cantidad_preguntas, "modalidad_respuesta": solicitud.modalidad_respuesta,
        }
        sesion = {"motor": solicitud.motor, "perfil": perfil, "vacante": vacante_datos,
                  "metodo_recomendacion": ranking.metodo.value,
                  "solicitud": registro, "respuestas": [], "evaluaciones": [], "resumen": None,
                  "intentos_evaluacion": {}, "transcripciones": []}
        try:
            generador, _ = self._motores(sesion)
            try:
                sesion["entrevista"] = preparar_entrevista(registro, [perfil], [vacante_datos], generador)
                sesion["metodo_generacion"] = "qwen3" if solicitud.motor == "llm" else "reglas"
            except (ErrorInferencia, ErrorValidacion, ErrorLlamaCpp) as exc:
                recuperable = (isinstance(exc, ErrorInferencia) and exc.codigo not in {
                    "tiempo_espera_ollama", "conexion_ollama", "modelo_no_disponible", "http_ollama"
                }) or (isinstance(exc, ErrorLlamaCpp) and exc.codigo == "salida_truncada_llama_cpp") or (
                    isinstance(exc, ErrorValidacion) and exc.codigo != "requisitos_insuficientes")
                if solicitud.motor != "llm" or not recuperable:
                    raise
                log.warning("entrevista respaldo_reglas causa=%s cantidad=%s",
                            exc.codigo, solicitud.cantidad_preguntas)
                sesion["entrevista"] = preparar_entrevista(registro, [perfil], [vacante_datos], GeneradorReglas())
                sesion["metodo_generacion"] = "respaldo_reglas"
        except (ErrorValidacion, ErrorInferencia, ErrorLlamaCpp) as exc:
            log.info("entrevista crear total_s=%.3f cantidad=%s causa=%s",
                     perf_counter() - inicio_endpoint, solicitud.cantidad_preguntas, exc.codigo)
            raise _traducir_error(exc, salida_motor=True) from exc
        textos = [p["texto_pregunta"].strip().casefold() for p in sesion["entrevista"]["preguntas"]]
        if len(textos) != len(set(textos)):
            raise EntrevistaInferenciaInvalida("El generador devolvió preguntas repetidas.")
        self.repositorio.crear(sesion)
        log.info("entrevista crear total_s=%.3f cantidad=%s metodo=%s",
                 perf_counter() - inicio_endpoint, solicitud.cantidad_preguntas, sesion["metodo_generacion"])
        return self._vista(sesion)

    def consultar(self, entrevista_id: str) -> EntrevistaVistaDTO:
        sesion, _ = self._obtener(entrevista_id)
        return self._vista(sesion)

    def registrar(self, entrevista_id: str, datos: RegistrarRespuestasDTO) -> EntrevistaVistaDTO:
        sesion, revision = self._obtener(entrevista_id)
        entrevista = sesion["entrevista"]
        ids_preguntas = {p["pregunta_id"] for p in entrevista["preguntas"]}
        recibidas = [r.pregunta_id for r in datos.respuestas]
        if len(recibidas) != len(set(recibidas)):
            raise EntrevistaEnConflicto("La solicitud repite una pregunta.")
        if any(i not in ids_preguntas for i in recibidas):
            raise EntrevistaInvalida("Una pregunta no pertenece a esta entrevista.")
        anteriores = {r["pregunta_id"]: r for r in sesion["respuestas"]}
        nuevas = []
        for respuesta in datos.respuestas:
            previa = anteriores.get(respuesta.pregunta_id)
            if previa is not None:
                if previa["texto_respuesta"] != respuesta.texto_respuesta:
                    raise EntrevistaEnConflicto("La pregunta ya tiene una respuesta distinta.")
                continue  # Reenvío idéntico: idempotente.
            nuevas.append({
                "respuesta_id": f"respuesta_web_{uuid4().hex}", "entrevista_id": entrevista_id,
                "pregunta_id": respuesta.pregunta_id, "texto_respuesta": respuesta.texto_respuesta,
                "origen_respuesta": "texto", "transcripcion_id": None,
            })
        if entrevista["estado"] == "finalizada":
            if nuevas:
                raise EntrevistaEnConflicto("La entrevista ya está finalizada.")
            return self._vista(sesion)
        if nuevas:
            sesion["respuestas"].extend(nuevas)
            try:
                validar_respuestas_entrevista(lote(sesion["respuestas"]))
            except ErrorValidacion as exc:
                raise _traducir_error(exc) from exc
            sesion["resumen"] = None
            entrevista["estado"] = "en_curso"
            self.repositorio.actualizar(sesion, revision)
        return self._vista(sesion)

    def evaluar(self, entrevista_id: str, *, reintentar_pendientes: bool = False) -> EntrevistaVistaDTO:
        self._obtener(entrevista_id)
        self.repositorio.proteger(entrevista_id)
        try:
            return self._evaluar_protegida(entrevista_id, reintentar_pendientes=reintentar_pendientes)
        finally:
            self.repositorio.liberar(entrevista_id)

    def _evaluar_protegida(self, entrevista_id: str, *, reintentar_pendientes: bool = False) -> EntrevistaVistaDTO:
        sesion, revision = self._obtener(entrevista_id)
        if not sesion["respuestas"]:
            raise EntrevistaEnConflicto("Registra al menos una respuesta antes de evaluar.")
        if sesion["entrevista"]["estado"] == "finalizada" and sesion["resumen"] is not None:
            return self._vista(sesion)
        intentos = dict(sesion.get("intentos_evaluacion", {}))
        # Una sesión anterior sin contador y con resumen ya tuvo su primer intento.
        if "intentos_evaluacion" not in sesion and sesion["resumen"] is not None:
            intentos.update({r["respuesta_id"]: 1 for r in sesion["respuestas"]})
        previas = sesion["evaluaciones"]
        vinculos = sesion.get("transcripciones", [])
        por_transcripcion = {v["transcripcion"]["transcripcion_id"]: v["pregunta_id"] for v in vinculos}
        if len(por_transcripcion) != len(vinculos) or any(
            r["origen_respuesta"] == "voz" and por_transcripcion.get(r["transcripcion_id"]) != r["pregunta_id"]
            for r in sesion["respuestas"]
        ):
            raise EntrevistaInferenciaInvalida("El vínculo guardado entre voz y pregunta no es válido.")
        ids_validos = {e["respuesta_id"] for e in previas}
        if len(ids_validos) != len(previas):
            raise EntrevistaInferenciaInvalida("Hay evaluaciones guardadas duplicadas.")
        pendientes = [r for r in sesion["respuestas"] if r["respuesta_id"] not in ids_validos]
        elegibles = [r for r in pendientes if intentos.get(r["respuesta_id"], 0) == 0 or
                     (reintentar_pendientes and intentos.get(r["respuesta_id"], 0) < MAX_INTENTOS_EVALUACION)]
        if sesion["resumen"] is not None and not elegibles:
            return self._vista(sesion)
        intentos_anteriores = dict(intentos)
        evaluador = None
        try:
            _, real = self._motores(sesion) if elegibles else (None, None)
            evaluador = _EvaluadorConservandoValidas(previas, intentos, real, reintentar_pendientes)
            actualizada, evaluaciones, resumen = evaluar_respuestas(
                sesion["entrevista"], sesion["respuestas"], evaluador,
                transcripciones=[v["transcripcion"] for v in vinculos],
            )
            validar_entrevistas(lote([actualizada]))
            validar_evaluaciones_respuesta(lote(evaluaciones))
            validar_resumenes_entrevista(lote([resumen]))
        except (ErrorValidacion, ErrorInferencia, ErrorLlamaCpp, EntrevistaInferenciaInvalida) as exc:
            if intentos != intentos_anteriores:
                # El intento consumido también cuenta cuando el proveedor falla.
                # Conserva también los resultados ya validados en esta llamada.
                nuevas = list(evaluador.nuevas_validas.values()) if evaluador else []
                if nuevas:
                    acumuladas = previas + nuevas
                    validar_evaluaciones_respuesta(lote(acumuladas))
                    validar_referencias_evaluaciones(acumuladas, sesion["respuestas"], [sesion["entrevista"]])
                    sesion["evaluaciones"] = acumuladas
                    sesion["resumen"] = None
                sesion["intentos_evaluacion"] = intentos
                self.repositorio.actualizar(sesion, revision)
            raise _traducir_error(exc, salida_motor=True) from exc
        sesion.update(entrevista=actualizada, evaluaciones=evaluaciones, resumen=resumen,
                     intentos_evaluacion=intentos)
        self.repositorio.actualizar(sesion, revision)
        return self._vista(sesion)

    def eliminar(self, entrevista_id: str) -> None:
        if len(entrevista_id) > 90 or not self.repositorio.eliminar(entrevista_id):
            raise EntrevistaNoEncontrada("Entrevista inexistente.")


def repositorio_predeterminado() -> RepositorioEntrevistas:
    return RepositorioEntrevistas(PROJECT_ROOT / "app" / "data" / "entrevistas.sqlite3")
