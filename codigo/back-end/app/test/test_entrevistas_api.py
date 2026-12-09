"""Recorrido HTTP y estados de entrevistas sin modelos externos."""

import json

import pytest
from fastapi.testclient import TestClient

from app.controllers.asistente import obtener_servicio_asistente
from app.controllers.entrevistas import obtener_servicio_entrevistas
from app.domain.asistente_dto import ConsultaAsistenteDTO
from app.domain.perfil_dto import PerfilDTO
from app.exceptions.entrevista import EntrevistaEnConflicto
from app.exceptions.recomendacion import VersionPerfilDesactualizada
from app.repository.entrevistas import RepositorioEntrevistas
from app.service.asistente.servicio import ServicioAsistente
from app.service.entrevistas.servicio import ServicioEntrevistas
from app.service.recomendacion.perfiles import AlmacenPerfiles
from app.service.recomendacion.servicio import ServicioRecomendacion, obtener_servicio_recomendacion
from app.domain.contratos_entrevista import (
    validar_entrevistas,
    validar_evaluaciones_respuesta,
    validar_respuestas_entrevista,
    validar_resumenes_entrevista,
)
from app.exceptions.inferencia_entrevista import ErrorInferencia
from app.service.entrevistas.entrevista_texto import EvaluadorReglas, GeneradorReglas, lote
from app.service.recomendacion.requisitos_lote import comprobar_requisitos
from app.service.recomendacion.tfidf_lote import RecomendadorTfidf
from main import app


PERFIL = {"perfil_id": "perfil_api_entrevista", "habilidades": ["python", "sql"],
          "cargo_objetivo": "Analista de datos", "experiencia_meses": 12, "tipo_dato": "ficticio"}


@pytest.fixture
def entorno(tmp_path):
    servicio = ServicioEntrevistas(obtener_servicio_recomendacion(),
                                   RepositorioEntrevistas(tmp_path / "sesiones.sqlite3"))
    app.dependency_overrides[obtener_servicio_entrevistas] = lambda: servicio
    try:
        with TestClient(app) as cliente:
            ranking = cliente.post("/recomendaciones", json=PERFIL)
            assert ranking.status_code == 200
            vacante = ranking.json()["resultados"][0]
            yield cliente, servicio, vacante
    finally:
        app.dependency_overrides.clear()


def crear(cliente, vacante, **cambios):
    return cliente.post("/entrevistas", json={
        "perfil": PERFIL, "vacante_id": vacante["vacante_id"],
        "version_vacante": vacante["version_vacante"], "motor": "reglas", **cambios,
    })


def texto_para(pregunta):
    requisito = pregunta["requisito_evaluado"]
    if requisito == "experiencia_minima_meses":
        requisito = "experiencia de doce meses"
    return (f"Primero aplicaría {requisito} para resolver la tarea. Luego validaría el resultado "
            "porque necesito comprobar su calidad y explicar claramente cada paso.")


def test_flujo_http_completo_y_contratos(entorno):
    cliente, servicio, vacante = entorno
    creada = crear(cliente, vacante)
    assert creada.status_code == 201, creada.text
    vista = creada.json()
    entrevista = vista["entrevista"]
    assert vista["version_esquema"] == "1.0.0"
    assert entrevista["estado"] == "preparada"
    assert len(entrevista["preguntas"]) == 3
    assert len({p["pregunta_id"] for p in entrevista["preguntas"]}) == 3
    validar_entrevistas(lote([entrevista]))
    identificador = entrevista["entrevista_id"]
    assert cliente.get(f"/entrevistas/{identificador}").json() == vista
    respuestas = [{"pregunta_id": p["pregunta_id"], "texto_respuesta": texto_para(p)} for p in entrevista["preguntas"]]
    guardada = cliente.post(f"/entrevistas/{identificador}/respuestas", json={"respuestas": respuestas})
    assert guardada.status_code == 200, guardada.text
    assert guardada.json()["entrevista"]["estado"] == "en_curso"
    validar_respuestas_entrevista(lote(guardada.json()["respuestas"]))
    assert all(r["origen_respuesta"] == "texto" and r["transcripcion_id"] is None for r in guardada.json()["respuestas"])
    evaluada = cliente.post(f"/entrevistas/{identificador}/evaluar")
    assert evaluada.status_code == 200, evaluada.text
    final = evaluada.json()
    assert final["entrevista"]["estado"] == "finalizada"
    assert final["resumen"]["respuestas_evaluadas"] == 3
    validar_evaluaciones_respuesta(lote(final["evaluaciones"]))
    validar_resumenes_entrevista(lote([final["resumen"]]))
    assert cliente.post(f"/entrevistas/{identificador}/evaluar").json() == final
    assert cliente.post(f"/entrevistas/{identificador}/respuestas", json={"respuestas": respuestas}).json() == final
    assert cliente.get(f"/entrevistas/{identificador}").json() == final
    # El almacén sobrevive a la construcción de un nuevo servicio.
    nuevo = ServicioEntrevistas(servicio.recomendaciones, RepositorioEntrevistas(servicio.repositorio.ruta))
    assert nuevo.consultar(identificador).entrevista["estado"] == "finalizada"


def test_respuestas_parciales_e_idempotencia(entorno):
    cliente, _, vacante = entorno
    vista = crear(cliente, vacante).json()
    identificador = vista["entrevista"]["entrevista_id"]
    primera = vista["entrevista"]["preguntas"][0]
    cuerpo = {"respuestas": [{"pregunta_id": primera["pregunta_id"], "texto_respuesta": texto_para(primera)}]}
    ruta = f"/entrevistas/{identificador}/respuestas"
    una = cliente.post(ruta, json=cuerpo).json()
    repetida = cliente.post(ruta, json=cuerpo).json()
    assert repetida == una
    parcial = cliente.post(f"/entrevistas/{identificador}/evaluar").json()
    assert parcial["entrevista"]["estado"] == "en_curso"
    assert parcial["resumen"]["respuestas_evaluadas"] == 1
    assert len(parcial["respuestas"]) == 1
    cuerpo["respuestas"][0]["texto_respuesta"] = "Respuesta diferente"
    assert cliente.post(ruta, json=cuerpo).status_code == 409
    segunda = vista["entrevista"]["preguntas"][1]
    nueva = cliente.post(ruta, json={"respuestas": [{"pregunta_id": segunda["pregunta_id"], "texto_respuesta": texto_para(segunda)}]})
    assert nueva.status_code == 200
    assert nueva.json()["resumen"] is None
    assert nueva.json()["evaluaciones"] == parcial["evaluaciones"]
    recalculada = cliente.post(f"/entrevistas/{identificador}/evaluar").json()
    assert recalculada["resumen"]["respuestas_evaluadas"] == 2
    assert recalculada["evaluaciones"][0] == parcial["evaluaciones"][0]


def _registrar(cliente, vista, preguntas):
    identificador = vista["entrevista"]["entrevista_id"]
    respuesta = cliente.post(f"/entrevistas/{identificador}/respuestas", json={"respuestas": [
        {"pregunta_id": p["pregunta_id"], "texto_respuesta": texto_para(p)} for p in preguntas]})
    assert respuesta.status_code == 200, respuesta.text
    return identificador


@pytest.mark.parametrize("segundo_intento_exitoso", [True, False])
def test_reintento_acotado_conserva_evaluaciones_validas(entorno, monkeypatch, segundo_intento_exitoso):
    cliente, servicio, vacante = entorno
    vista = crear(cliente, vacante).json()
    preguntas = vista["entrevista"]["preguntas"]
    identificador = _registrar(cliente, vista, preguntas)
    llamadas = []

    class Parcial:
        def evaluar(self, pregunta, respuesta, version_rubrica):
            llamadas.append(pregunta["pregunta_id"])
            if pregunta["pregunta_id"] == preguntas[2]["pregunta_id"] and (
                    llamadas.count(pregunta["pregunta_id"]) == 1 or not segundo_intento_exitoso):
                return None
            return EvaluadorReglas().evaluar(pregunta, respuesta, version_rubrica)

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), Parcial()))
    ruta = f"/entrevistas/{identificador}/evaluar"
    parcial = cliente.post(ruta)
    assert parcial.status_code == 200, parcial.text
    parcial = parcial.json()
    assert parcial["entrevista"]["estado"] == "en_curso"
    assert parcial["resumen"]["respuestas_evaluadas"] == 2
    assert len(llamadas) == 3
    assert cliente.post(ruta).json() == parcial
    assert len(llamadas) == 3
    reintento = cliente.post(ruta + "?reintentar_pendientes=true")
    assert reintento.status_code == 200, reintento.text
    resultado = reintento.json()
    assert llamadas.count(preguntas[0]["pregunta_id"]) == 1
    assert llamadas.count(preguntas[1]["pregunta_id"]) == 1
    assert llamadas.count(preguntas[2]["pregunta_id"]) == 2
    assert resultado["evaluaciones"][:2] == parcial["evaluaciones"]
    assert resultado["resumen"]["respuestas_evaluadas"] == (3 if segundo_intento_exitoso else 2)
    assert resultado["entrevista"]["estado"] == ("finalizada" if segundo_intento_exitoso else "en_curso")
    assert cliente.post(ruta + "?reintentar_pendientes=true").json() == resultado
    assert len(llamadas) == 4


def test_sesion_anterior_sin_contador_reintenta_solo_con_senal_explicita(entorno, monkeypatch):
    cliente, servicio, vacante = entorno
    vista = crear(cliente, vacante).json()
    pregunta = vista["entrevista"]["preguntas"][0]
    identificador = _registrar(cliente, vista, [pregunta])
    llamadas = []

    class Pendiente:
        def evaluar(self, pregunta, respuesta, version_rubrica):
            llamadas.append(1)
            return None if len(llamadas) == 1 else EvaluadorReglas().evaluar(pregunta, respuesta, version_rubrica)

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), Pendiente()))
    ruta = f"/entrevistas/{identificador}/evaluar"
    parcial = cliente.post(ruta).json()
    assert parcial["resumen"]["respuestas_evaluadas"] == 0
    sesion, revision = servicio.repositorio.obtener(identificador)
    del sesion["intentos_evaluacion"]  # Documento SQLite creado antes de esta corrección.
    servicio.repositorio.actualizar(sesion, revision)
    assert cliente.post(ruta).json() == parcial
    assert len(llamadas) == 1
    recuperada = cliente.post(ruta + "?reintentar_pendientes=true").json()
    assert recuperada["resumen"]["respuestas_evaluadas"] == 1
    assert len(llamadas) == 2


def test_nueva_respuesta_no_repite_inferencia_anterior_y_recalcula_resumen(entorno, monkeypatch):
    cliente, servicio, vacante = entorno
    vista = crear(cliente, vacante).json()
    preguntas = vista["entrevista"]["preguntas"]
    identificador = _registrar(cliente, vista, preguntas[:2])
    llamadas = []

    class Contador:
        def evaluar(self, pregunta, respuesta, version_rubrica):
            llamadas.append(pregunta["pregunta_id"])
            return EvaluadorReglas().evaluar(pregunta, respuesta, version_rubrica)

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), Contador()))
    ruta = f"/entrevistas/{identificador}/evaluar"
    parcial = cliente.post(ruta).json()
    assert parcial["resumen"]["respuestas_evaluadas"] == 2
    assert cliente.post(ruta + "?reintentar_pendientes=true").json() == parcial
    assert len(llamadas) == 2  # Las preguntas sin respuesta nunca se evalúan.
    nueva = cliente.post(f"/entrevistas/{identificador}/respuestas", json={"respuestas": [
        {"pregunta_id": preguntas[2]["pregunta_id"], "texto_respuesta": texto_para(preguntas[2])}]})
    assert nueva.json()["evaluaciones"] == parcial["evaluaciones"]
    assert nueva.json()["resumen"] is None
    final = cliente.post(ruta).json()
    assert final["resumen"]["respuestas_evaluadas"] == 3
    assert final["entrevista"]["estado"] == "finalizada"
    assert final["evaluaciones"][:2] == parcial["evaluaciones"]
    assert llamadas == [p["pregunta_id"] for p in preguntas]
    assert cliente.post(ruta).json() == final
    assert len(llamadas) == 3


def test_error_y_conflicto_concurrente_preservan_evaluaciones(entorno, monkeypatch):
    cliente, servicio, vacante = entorno
    vista = crear(cliente, vacante).json()
    preguntas = vista["entrevista"]["preguntas"]
    identificador = _registrar(cliente, vista, preguntas[:1])
    parcial = cliente.post(f"/entrevistas/{identificador}/evaluar").json()
    _registrar(cliente, vista, preguntas[1:2])

    class Fallido:
        def evaluar(self, *args):
            raise ErrorInferencia("respuesta_ollama_invalida", "Salida inválida")

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), Fallido()))
    ruta = f"/entrevistas/{identificador}/evaluar"
    assert cliente.post(ruta).status_code == 502
    guardada = cliente.get(f"/entrevistas/{identificador}").json()
    assert len(guardada["respuestas"]) == 2
    assert guardada["evaluaciones"] == parcial["evaluaciones"]

    class Concurrente:
        def evaluar(self, pregunta, respuesta, version_rubrica):
            actual, revision = servicio.repositorio.obtener(identificador)
            servicio.repositorio.actualizar(actual, revision)
            return EvaluadorReglas().evaluar(pregunta, respuesta, version_rubrica)

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), Concurrente()))
    assert cliente.post(ruta + "?reintentar_pendientes=true").status_code == 409
    assert cliente.get(f"/entrevistas/{identificador}").json() == guardada


def test_error_a_mitad_de_lote_conserva_resultado_nuevo_ya_validado(entorno, monkeypatch):
    cliente, servicio, vacante = entorno
    vista = crear(cliente, vacante).json()
    preguntas = vista["entrevista"]["preguntas"]
    identificador = _registrar(cliente, vista, preguntas[:2])
    llamadas = []

    class FallaEnSegunda:
        def evaluar(self, pregunta, respuesta, version_rubrica):
            llamadas.append(pregunta["pregunta_id"])
            if pregunta["pregunta_id"] == preguntas[1]["pregunta_id"]:
                raise ErrorInferencia("respuesta_ollama_invalida", "Salida inválida")
            return EvaluadorReglas().evaluar(pregunta, respuesta, version_rubrica)

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), FallaEnSegunda()))
    ruta = f"/entrevistas/{identificador}/evaluar"
    assert cliente.post(ruta).status_code == 502
    guardada = cliente.get(f"/entrevistas/{identificador}").json()
    assert len(guardada["evaluaciones"]) == 1
    assert guardada["resumen"] is None
    parcial = cliente.post(ruta).json()
    assert parcial["resumen"]["respuestas_evaluadas"] == 1
    assert llamadas == [p["pregunta_id"] for p in preguntas[:2]]
    assert cliente.post(ruta + "?reintentar_pendientes=true").status_code == 502
    assert llamadas.count(preguntas[0]["pregunta_id"]) == 1
    assert llamadas.count(preguntas[1]["pregunta_id"]) == 2


def test_perfil_minimo_confirmado_y_continuidad_sin_almacen_temporal(entorno):
    cliente, servicio, _ = entorno
    minimo = {"habilidades": ["Python"], "tipo_dato": "ficticio"}
    ranking = cliente.post("/recomendaciones", json=minimo)
    assert ranking.status_code == 200, ranking.text
    datos = ranking.json()
    confirmado = {**minimo, "perfil_id": datos["perfil_id"], "version_perfil": datos["version_perfil"]}
    vacante = datos["resultados"][0]
    creada = cliente.post("/entrevistas", json={"perfil": confirmado, "vacante_id": vacante["vacante_id"],
        "version_vacante": vacante["version_vacante"], "motor": "reglas"})
    assert creada.status_code == 201, creada.text
    vista = creada.json()
    identificador = vista["entrevista"]["entrevista_id"]
    sesion, _ = servicio.repositorio.obtener(identificador)
    assert (sesion["perfil"]["perfil_id"], sesion["perfil"]["version_perfil"]) == (
        confirmado["perfil_id"], confirmado["version_perfil"])
    assert sesion["perfil"]["experiencia_meses"] is None
    assert sesion["vacante"]["vacante_id"] == vacante["vacante_id"]
    assert all("experiencia del candidato" not in p["texto_pregunta"].lower()
               for p in vista["entrevista"]["preguntas"])
    _registrar(cliente, vista, vista["entrevista"]["preguntas"][:1])
    # Reconstrucción con el mismo catálogo y un almacén de perfiles completamente vacío.
    nuevo_recomendador = ServicioRecomendacion(list(servicio.recomendaciones._vacantes.values()), AlmacenPerfiles())
    nuevo = ServicioEntrevistas(nuevo_recomendador, RepositorioEntrevistas(servicio.repositorio.ruta))
    assert nuevo.consultar(identificador).respuestas
    resultado = nuevo.evaluar(identificador)
    assert resultado.resumen["respuestas_evaluadas"] == 1
    restante = vista["entrevista"]["preguntas"][1]
    from app.domain.entrevista_dto import RegistrarRespuestasDTO
    nuevo.registrar(identificador, RegistrarRespuestasDTO.model_validate({"respuestas": [
        {"pregunta_id": restante["pregunta_id"], "texto_respuesta": texto_para(restante)}]}))
    assert nuevo.evaluar(identificador).resumen["respuestas_evaluadas"] == 2


def test_perfil_editado_crea_version_nueva_y_rechaza_contenido_desactualizado(entorno):
    cliente, servicio, _ = entorno
    primera = cliente.post("/recomendaciones", json={"habilidades": ["Python"], "tipo_dato": "ficticio"})
    assert primera.status_code == 200, primera.text
    base = primera.json()
    editado = {"perfil_id": base["perfil_id"], "version_perfil": base["version_perfil"],
               "habilidades": ["Python", "SQL"], "tipo_dato": "ficticio"}
    segunda = cliente.post("/recomendaciones", json=editado)
    assert segunda.status_code == 200, segunda.text
    ranking = segunda.json()
    assert ranking["version_perfil"] == base["version_perfil"] + 1
    vacante = ranking["resultados"][0]
    datos = {"perfil": {**editado, "version_perfil": ranking["version_perfil"]},
             "vacante_id": vacante["vacante_id"], "version_vacante": vacante["version_vacante"], "motor": "reglas"}
    creada = cliente.post("/entrevistas", json=datos)
    assert creada.status_code == 201, creada.text
    sesion, _ = servicio.repositorio.obtener(creada.json()["entrevista"]["entrevista_id"])
    assert sesion["perfil"]["version_perfil"] == ranking["version_perfil"]
    assert set(sesion["perfil"]["habilidades"]) == {"Python", "SQL"}
    assert sesion["vacante"]["vacante_id"] == vacante["vacante_id"]
    assert cliente.post("/entrevistas", json={**datos, "perfil": editado}).status_code == 409


def test_metodo_del_ranking_se_conserva_en_asistente_y_entrevista(entorno, monkeypatch):
    cliente, servicio, _ = entorno

    class MotorSemanticoSimulado:
        def recomendar(self, catalogo, huella, perfil, solicitud):
            base = RecomendadorTfidf(catalogo).recomendar(perfil, {**solicitud, "metodo": "tfidf"})
            claves_tfidf = {(r["vacante_id"], r["version_vacante"]) for r in base["resultados"]}
            ajena = next(v for v in catalogo if v["habilidades_requeridas"] and
                         (v["vacante_id"], v["version_vacante"]) not in claves_tfidf)
            primera = {"vacante_id": ajena["vacante_id"], "version_vacante": ajena["version_vacante"],
                       "posicion": 1, "puntaje_similitud": 0.9,
                       "comprobaciones_requisitos": comprobar_requisitos(perfil, ajena)}
            restantes = [{**r, "posicion": i} for i, r in enumerate(base["resultados"][:4], start=2)]
            return {**base, "solicitud_id": solicitud["solicitud_id"], "metodo": solicitud["metodo"],
                    "version_modelo": "e5_simulado", "version_politica": "requisitos_v1",
                    "resultados": [primera, *restantes]}

    class ProveedorAsistenteSimulado:
        modelo = "simulado"
        version_modelo = "simulado"

        def generar(self, mensajes, esquema):
            datos = json.loads(mensajes[1]["content"])
            assert datos["resumen_ranking"]["metodo"] == "embeddings"
            assert "puntaje_similitud_semantica" in datos["resumen_ranking"]
            assert "puntaje_similitud_textual" not in datos["resumen_ranking"]
            fuente = next(e for e in datos["evidencias"] if e["origen"] == "vacante" and
                          e["campo"].startswith("habilidades_requeridas["))
            return json.dumps({"estado": "respondida", "respuesta": f"La vacante requiere {fuente['valor']}.",
                               "evidencia_ids": [fuente["evidencia_id"]], "advertencias": []})

    monkeypatch.setattr(servicio.recomendaciones, "_motor_semantico", MotorSemanticoSimulado())
    app.dependency_overrides[obtener_servicio_asistente] = lambda: ServicioAsistente(
        servicio.recomendaciones, ProveedorAsistenteSimulado())
    perfil = {"habilidades": ["Python"], "tipo_dato": "ficticio"}
    ranking_http = cliente.post("/recomendaciones?metodo=embeddings", json=perfil)
    assert ranking_http.status_code == 200, ranking_http.text
    ranking = ranking_http.json()
    assert ranking["metodo"] == "embeddings"
    vacante = ranking["resultados"][0]
    confirmado = {**perfil, "perfil_id": ranking["perfil_id"], "version_perfil": ranking["version_perfil"]}
    seleccion = {"perfil": confirmado, "vacante_id": vacante["vacante_id"],
                 "version_vacante": vacante["version_vacante"]}
    assert cliente.post("/asistente/consultar", json={**seleccion,
        "pregunta": "¿Qué habilidades requiere la vacante?"}).status_code == 422
    explicacion = cliente.post("/asistente/consultar", json={**seleccion,
        "metodo_recomendacion": "embeddings", "pregunta": "¿Qué habilidades requiere la vacante?"})
    assert explicacion.status_code == 200, explicacion.text
    assert explicacion.json()["metodo_recomendacion"] == "embeddings"
    assert explicacion.json()["version_prompt"] == "asistente_vacantes_v8"
    assert explicacion.json()["evidencias"][0]["origen"] == "vacante"
    assert cliente.post("/entrevistas", json={**seleccion, "motor": "reglas"}).status_code == 422
    creada = cliente.post("/entrevistas", json={**seleccion,
        "metodo_recomendacion": "embeddings", "motor": "reglas"})
    assert creada.status_code == 201, creada.text
    vista = creada.json()
    identificador = _registrar(cliente, vista, vista["entrevista"]["preguntas"])
    assert cliente.post(f"/entrevistas/{identificador}/evaluar").json()["entrevista"]["estado"] == "finalizada"
    sesion, _ = servicio.repositorio.obtener(identificador)
    assert sesion["metodo_recomendacion"] == "embeddings"


def test_repositorio_detecta_actualizacion_con_revision_obsoleta(entorno):
    cliente, servicio, vacante = entorno
    identificador = crear(cliente, vacante).json()["entrevista"]["entrevista_id"]
    sesion, revision = servicio.repositorio.obtener(identificador)
    servicio.repositorio.actualizar(sesion, revision)
    with pytest.raises(EntrevistaEnConflicto):
        servicio.repositorio.actualizar(sesion, revision)


def test_perfil_confirmado_compartido_por_asistente_y_entrevista(entorno):
    cliente, servicio, _ = entorno
    ranking_http = cliente.post("/recomendaciones", json=PERFIL)
    assert ranking_http.status_code == 200
    ranking = ranking_http.json()
    confirmado = {**PERFIL, "perfil_id": ranking["perfil_id"], "version_perfil": ranking["version_perfil"]}
    vacante = ranking["resultados"][0]
    asistente = ServicioAsistente(servicio.recomendaciones, object())
    consulta = ConsultaAsistenteDTO(
        perfil=PerfilDTO.model_validate(confirmado), vacante_id=vacante["vacante_id"],
        version_vacante=vacante["version_vacante"], pregunta="¿Qué habilidades coinciden?",
    )
    perfil, ranking_asistente, _, contexto = asistente.preparar(consulta)
    assert (perfil.perfil_id, perfil.version_perfil) == (ranking["perfil_id"], ranking["version_perfil"])
    assert (ranking_asistente.perfil_id, ranking_asistente.version_perfil) == (perfil.perfil_id, perfil.version_perfil)
    assert all(e.entidad_id == perfil.perfil_id and e.version == perfil.version_perfil
               for e in contexto.evidencias if e.origen == "perfil")
    entrevista = cliente.post("/entrevistas", json={
        "perfil": confirmado, "vacante_id": vacante["vacante_id"],
        "version_vacante": vacante["version_vacante"], "motor": "reglas",
    })
    assert entrevista.status_code == 201, entrevista.text
    assert entrevista.json()["entrevista"]["perfil_id"] == perfil.perfil_id
    assert entrevista.json()["entrevista"]["version_perfil"] == perfil.version_perfil

    alterado = {**confirmado, "habilidades": ["Java"]}
    with pytest.raises(VersionPerfilDesactualizada):
        asistente.preparar(consulta.model_copy(update={"perfil": PerfilDTO.model_validate(alterado)}))
    assert cliente.post("/entrevistas", json={
        "perfil": alterado, "vacante_id": vacante["vacante_id"],
        "version_vacante": vacante["version_vacante"], "motor": "reglas",
    }).status_code == 409


@pytest.mark.parametrize("cambio,estado", [
    ({"cantidad_preguntas": 2}, 422), ({"cantidad_preguntas": 6}, 422),
    ({"version_vacante": 999}, 404), ({"motor": "otro"}, 422),
])
def test_creacion_invalida(entorno, cambio, estado):
    cliente, _, vacante = entorno
    assert crear(cliente, vacante, **cambio).status_code == estado


def test_pregunta_ajena_vacia_y_operaciones_fuera_de_orden(entorno):
    cliente, _, vacante = entorno
    vista = crear(cliente, vacante).json()
    identificador = vista["entrevista"]["entrevista_id"]
    assert cliente.get("/entrevistas/inexistente").status_code == 404
    assert cliente.post(f"/entrevistas/{identificador}/evaluar").status_code == 409
    ruta = f"/entrevistas/{identificador}/respuestas"
    assert cliente.post(ruta, json={"respuestas": [{"pregunta_id": "otro", "texto_respuesta": "Algo"}]}).status_code == 422
    pregunta = vista["entrevista"]["preguntas"][0]
    assert cliente.post(ruta, json={"respuestas": [{"pregunta_id": pregunta["pregunta_id"], "texto_respuesta": "  "}]}).status_code == 422
    otra = crear(cliente, vacante).json()
    id_ajeno = otra["entrevista"]["preguntas"][0]["pregunta_id"]
    assert cliente.post(ruta, json={"respuestas": [{"pregunta_id": id_ajeno, "texto_respuesta": "Texto"}]}).status_code == 422


def test_rechaza_vacante_existente_fuera_del_top_cinco(entorno):
    cliente, servicio, vacante = entorno
    ranking = servicio.recomendaciones.recomendar(PerfilDTO.model_validate(PERFIL))
    top = {(r.vacante_id, r.version_vacante) for r in ranking.resultados}
    ajena = next(v for v in servicio.recomendaciones._vacantes.values()
                 if (v.vacante_id, v.version_vacante) not in top)
    respuesta = crear(cliente, {"vacante_id": ajena.vacante_id, "version_vacante": ajena.version_vacante})
    assert respuesta.status_code == 422


def test_error_del_evaluador_no_pierde_respuestas(entorno, monkeypatch):
    cliente, servicio, vacante = entorno
    vista = crear(cliente, vacante).json()
    identificador = vista["entrevista"]["entrevista_id"]
    pregunta = vista["entrevista"]["preguntas"][0]
    cliente.post(f"/entrevistas/{identificador}/respuestas", json={"respuestas": [
        {"pregunta_id": pregunta["pregunta_id"], "texto_respuesta": texto_para(pregunta)}]})

    llamadas = []

    class Fallido:
        def evaluar(self, *args):
            llamadas.append(1)
            raise ErrorInferencia("respuesta_ollama_invalida", "Salida inválida")

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), Fallido()))
    respuesta = cliente.post(f"/entrevistas/{identificador}/evaluar")
    assert respuesta.status_code == 502
    conservada = cliente.get(f"/entrevistas/{identificador}").json()
    assert len(conservada["respuestas"]) == 1
    assert conservada["entrevista"]["estado"] == "en_curso"
    assert conservada["evaluaciones"] == []
    # El error consume el primer intento; las repeticiones ordinarias no relanzan el modelo.
    pendiente = cliente.post(f"/entrevistas/{identificador}/evaluar")
    assert pendiente.status_code == 200
    assert pendiente.json()["resumen"]["respuestas_evaluadas"] == 0
    assert len(llamadas) == 1
    assert cliente.post(f"/entrevistas/{identificador}/evaluar?reintentar_pendientes=true").status_code == 502
    assert len(llamadas) == 2
    assert cliente.post(f"/entrevistas/{identificador}/evaluar?reintentar_pendientes=true").status_code == 200
    assert len(llamadas) == 2


def test_puntaje_fuera_de_contrato_se_rechaza_sin_perder_respuesta(entorno, monkeypatch):
    cliente, servicio, vacante = entorno
    vista = crear(cliente, vacante).json()
    identificador = vista["entrevista"]["entrevista_id"]
    pregunta = vista["entrevista"]["preguntas"][0]
    cliente.post(f"/entrevistas/{identificador}/respuestas", json={"respuestas": [
        {"pregunta_id": pregunta["pregunta_id"], "texto_respuesta": texto_para(pregunta)}]})

    class PuntajeInvalido:
        def evaluar(self, pregunta, respuesta, version_rubrica):
            return {"respuesta_id": respuesta["respuesta_id"], "pregunta_id": pregunta["pregunta_id"],
                    "version_rubrica": version_rubrica,
                    "puntajes": {"pertinencia": 3, "cobertura": 1, "razonamiento": 1, "claridad": 1},
                    "fortalezas": [], "omisiones": [], "sugerencia_mejora": "Amplía la respuesta."}

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorReglas(), PuntajeInvalido()))
    assert cliente.post(f"/entrevistas/{identificador}/evaluar").status_code == 502
    assert len(cliente.get(f"/entrevistas/{identificador}").json()["respuestas"]) == 1


def test_generador_invalido_y_modelo_no_disponible(entorno, monkeypatch):
    cliente, servicio, vacante = entorno

    class GeneradorInvalido:
        def generar(self, solicitud, perfil, vacante):
            preguntas = GeneradorReglas().generar(solicitud, perfil, vacante)
            preguntas[0]["pregunta_id"] = preguntas[1]["pregunta_id"]
            return preguntas

    monkeypatch.setattr(servicio, "_motores", lambda sesion: (GeneradorInvalido(), None))
    assert crear(cliente, vacante).status_code == 502
    monkeypatch.undo()

    class ProveedorCaido:
        def comprobar_disponibilidad(self):
            raise ErrorInferencia("conexion_ollama", "No disponible")

    servicio.proveedor_factory = ProveedorCaido
    assert crear(cliente, vacante, motor="llm").status_code == 503


@pytest.mark.parametrize("codigo,esperado", [
    ("tiempo_espera_ollama", 504), ("json_llm_invalido", 201),
])
def test_errores_controlados_del_modelo(entorno, codigo, esperado):
    cliente, servicio, vacante = entorno

    class ProveedorFallido:
        def comprobar_disponibilidad(self):
            return "simulado"

        def generar(self, mensajes, esquema):
            raise ErrorInferencia(codigo, "Error interno del proveedor")

    servicio.proveedor_factory = ProveedorFallido
    respuesta = crear(cliente, vacante, motor="llm")
    assert respuesta.status_code == esperado
    if codigo == "json_llm_invalido":
        assert respuesta.json()["metodo_generacion"] == "respaldo_reglas"
    assert "Error interno del proveedor" not in respuesta.text


def test_motor_llm_simulado_usa_adaptadores_originales(entorno):
    cliente, servicio, vacante = entorno

    class ChatSimulado:
        modelo = "simulado"
        version_modelo = "simulado"

        def comprobar_disponibilidad(self):
            return self.version_modelo

        def generar(self, mensajes, esquema):
            datos = json.loads(mensajes[1]["content"])
            if "pregunta_ids" in datos:
                solicitud = {"entrevista_id": datos["pregunta_ids"][0].split("_pregunta_")[0],
                             "cantidad_preguntas": datos["cantidad_preguntas"]}
                preguntas = GeneradorReglas().generar(solicitud, datos["perfil"], datos["vacante"])
                return json.dumps({"preguntas": preguntas}, ensure_ascii=False)
            pregunta = datos["pregunta"]
            return json.dumps({
                "estado": "evaluada",
                "puntajes": {"pertinencia": 2, "cobertura": 1, "razonamiento": 1, "claridad": 2},
                "evidencias_criterios": {c: "E1" for c in ("pertinencia", "cobertura", "razonamiento", "claridad")},
                "fortalezas": [{"texto": "Describe una acción concreta.", "cita_id": "E1"}],
                "omisiones": [
                    {"criterio": c, "elemento_esperado": pregunta["rubrica"][c], "tipo": "ausencia",
                     "explicacion": "No desarrolla todo el elemento esperado."}
                    for c in ("cobertura", "razonamiento")
                ],
                "sugerencia_mejora": {"texto": "Explica mejor cómo se verificó el resultado.", "cita_id": "E1"},
                "motivo_pendiente": None,
            }, ensure_ascii=False)

    servicio.proveedor_factory = ChatSimulado
    creada = crear(cliente, vacante, motor="llm")
    assert creada.status_code == 201, creada.text
    vista = creada.json()
    pregunta = vista["entrevista"]["preguntas"][0]
    identificador = vista["entrevista"]["entrevista_id"]
    guardada = cliente.post(f"/entrevistas/{identificador}/respuestas", json={"respuestas": [
        {"pregunta_id": pregunta["pregunta_id"], "texto_respuesta": texto_para(pregunta)}]})
    assert guardada.status_code == 200
    evaluada = cliente.post(f"/entrevistas/{identificador}/evaluar")
    assert evaluada.status_code == 200, evaluada.text
    assert evaluada.json()["resumen"]["respuestas_evaluadas"] == 1
    assert evaluada.json()["evaluaciones"][0]["puntajes"]["pertinencia"] == 2
