"""Chatbot HTTP con proveedor simulado; ninguna prueba descarga modelos."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.controllers.conversaciones import obtener_servicio_conversaciones
from app.controllers.entrevistas import obtener_servicio_entrevistas
from app.repository.conversaciones import RepositorioConversaciones
from app.repository.entrevistas import RepositorioEntrevistas
from app.repository.temporalidad import RetencionTemporal
from app.service.asistente.conversaciones import ServicioConversaciones
from app.service.asistente.conversaciones import MAX_CONTEXTO, MAX_EVIDENCIAS, _entrevista_fuentes, _validar_chat
from app.exceptions.asistente import InferenciaAsistenteInvalida, ModeloAsistenteNoDisponible
from app.service.entrevistas.servicio import ServicioEntrevistas
from app.service.recomendacion.servicio import obtener_servicio_recomendacion
from main import app


class ProveedorSimulado:
    modelo = "simulado"
    version_modelo = None

    def __init__(self):
        self.llamadas = 0
        self.mensajes = []

    def generar(self, mensajes, esquema):
        self.llamadas += 1
        datos = json.loads(mensajes[1]["content"])
        self.mensajes.append(datos)
        fuentes = datos["evidencias"]
        resumen = next((e for e in fuentes if e["campo"] == "resumen.promedio_por_criterio.razonamiento"), None)
        if resumen:
            return json.dumps({"estado": "respondida", "respuesta": f"Razonamiento obtuvo {resumen['valor']}/2.",
                               "evidencia_ids": [resumen["evidencia_id"]], "advertencias": []})
        habilidad = next(e for e in fuentes if e["origen"] == "perfil" and e["campo"].startswith("habilidades["))
        return json.dumps({"estado": "respondida", "respuesta": f"El perfil declara {habilidad['valor']}.",
                           "evidencia_ids": [habilidad["evidencia_id"]], "advertencias": []})


@pytest.fixture
def entorno(tmp_path):
    recomendaciones = obtener_servicio_recomendacion()
    entrevistas = RepositorioEntrevistas(tmp_path / "cvertex.sqlite3")
    conversaciones = RepositorioConversaciones(tmp_path / "cvertex.sqlite3")
    proveedor = ProveedorSimulado()
    servicio = ServicioConversaciones(recomendaciones, entrevistas, conversaciones, proveedor)
    app.dependency_overrides[obtener_servicio_conversaciones] = lambda: servicio
    app.dependency_overrides[obtener_servicio_entrevistas] = lambda: ServicioEntrevistas(recomendaciones, entrevistas)
    try:
        with TestClient(app) as cliente:
            perfil = {"habilidades": ["Python", "SQL"], "cargo_objetivo": "Analista de datos junior",
                      "experiencia_meses": 12, "tipo_dato": "ficticio"}
            ranking = cliente.post("/recomendaciones", json=perfil)
            assert ranking.status_code == 200, ranking.text
            datos = ranking.json()
            perfil.update(perfil_id=datos["perfil_id"], version_perfil=datos["version_perfil"])
            yield cliente, servicio, proveedor, perfil, datos
    finally:
        app.dependency_overrides.clear()


def _crear(entorno, *, vacante=True, entrevista_id=None):
    cliente, _, _, perfil, ranking = entorno
    datos = {"entrevista_id": entrevista_id} if entrevista_id else {"perfil": perfil}
    if vacante and not entrevista_id:
        primera = ranking["resultados"][0]
        datos.update(vacante_id=primera["vacante_id"], version_vacante=primera["version_vacante"])
    creada = cliente.post("/asistente/conversaciones", json=datos)
    assert creada.status_code == 201, creada.text
    return creada.json()


def test_conversacion_persistida_historial_seguimiento_e_idempotencia(entorno):
    cliente, servicio, proveedor, perfil, _ = entorno
    conversacion = _crear(entorno)
    cid = conversacion["conversacion_id"]
    assert (conversacion["perfil_id"], conversacion["version_perfil"]) == (perfil["perfil_id"], 1)
    primero = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_primero", "texto": "¿Qué habilidades tengo?"})
    assert primero.status_code == 200, primero.text
    segundo = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_segundo", "texto": "¿Y eso cómo me ayuda?"})
    assert segundo.status_code == 200, segundo.text
    assert len(segundo.json()["mensajes"]) == 2
    assert proveedor.mensajes[-1]["historial_reciente"][0]["pregunta"] == "¿Qué habilidades tengo?"
    assert cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_segundo", "texto": "¿Y eso cómo me ayuda?"}).json() == segundo.json()
    assert proveedor.llamadas == 2
    nuevo = ServicioConversaciones(servicio.recomendaciones, servicio.entrevistas,
                                   RepositorioConversaciones(servicio.repositorio.ruta), proveedor)
    assert len(nuevo.consultar(cid).mensajes) == 2
    assert cliente.get(f"/asistente/conversaciones/{cid}").json()["mensajes"][0]["evidencias"][0]["origen"] == "perfil"


def test_perfil_confirmado_vacante_top5_y_version_incorrecta(entorno):
    cliente, _, _, perfil, ranking = entorno
    primera = ranking["resultados"][0]
    conversacion = _crear(entorno)
    assert conversacion["vacante_id"] == primera["vacante_id"]
    assert conversacion["metodo_recomendacion"] == "tfidf"
    mala = {**perfil, "habilidades": ["Java"]}
    assert cliente.post("/asistente/conversaciones", json={"perfil": mala}).status_code == 409
    assert cliente.post("/asistente/conversaciones", json={"perfil": perfil,
        "vacante_id": "vacante_inexistente", "version_vacante": 1}).status_code == 422


def test_consulta_de_habilidades_no_entrega_experiencia_ajena_al_tema(entorno):
    cliente, _, proveedor, _, _ = entorno
    cid = _crear(entorno)["conversacion_id"]
    respuesta = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_solo_habilidades",
        "texto": "¿Qué habilidades de mi perfil coinciden con los requisitos de esta vacante?"})
    assert respuesta.status_code == 200, respuesta.text
    assert not any("experiencia" in fuente["campo"] or '"requisito":"experiencia_minima_meses"' in fuente["valor"]
                   for fuente in proveedor.mensajes[0]["evidencias"])


def test_entrevista_evaluada_y_puntuacion_verificable(entorno):
    cliente, _, proveedor, perfil, ranking = entorno
    primera = ranking["resultados"][0]
    creada = cliente.post("/entrevistas", json={"perfil": perfil, "vacante_id": primera["vacante_id"],
                                                "version_vacante": primera["version_vacante"], "motor": "reglas"})
    assert creada.status_code == 201, creada.text
    entrevista = creada.json()
    eid = entrevista["entrevista"]["entrevista_id"]
    pregunta = entrevista["entrevista"]["preguntas"][0]
    guardada = cliente.post(f"/entrevistas/{eid}/respuestas", json={"respuestas": [
        {"pregunta_id": pregunta["pregunta_id"],
         "texto_respuesta": "Aplicaría Python al análisis y verificaría el resultado con pruebas."}]})
    assert guardada.status_code == 200
    evaluada = cliente.post(f"/entrevistas/{eid}/evaluar")
    assert evaluada.status_code == 200, evaluada.text
    chat = _crear(entorno, entrevista_id=eid)
    assert (chat["perfil_id"], chat["version_perfil"]) == (perfil["perfil_id"], 1)

    def puntaje_entrevista(mensajes, esquema):
        datos = json.loads(mensajes[1]["content"])
        fuente = next(e for e in datos["evidencias"]
                      if e["campo"] == "resumen.promedio_por_criterio.razonamiento")
        proveedor.mensajes.append(datos)
        return json.dumps({"estado": "respondida",
                           "respuesta": f"El puntaje promedio de razonamiento fue {fuente['valor']}/2.",
                           "evidencia_ids": [fuente["evidencia_id"]], "advertencias": []})

    proveedor.generar = puntaje_entrevista
    respuesta = cliente.post(f"/asistente/conversaciones/{chat['conversacion_id']}/mensajes", json={
        "mensaje_id": "mensaje_entrevista", "texto": "¿Cómo me fue en razonamiento?"})
    assert respuesta.status_code == 200, respuesta.text
    mensaje = respuesta.json()["mensajes"][0]
    assert mensaje["modelo"] == "simulado"
    assert mensaje["evidencias"][0]["campo"] == "resumen.promedio_por_criterio.razonamiento"
    assert mensaje["evidencias"][0]["valor"] in mensaje["respuesta"]
    assert proveedor.mensajes[-1]["entrevista_id"] == eid


def test_entrevista_sin_evaluaciones_informa_insuficiencia(entorno):
    cliente, _, proveedor, perfil, ranking = entorno
    primera = ranking["resultados"][0]
    creada = cliente.post("/entrevistas", json={"perfil": perfil, "vacante_id": primera["vacante_id"],
                                                "version_vacante": primera["version_vacante"], "motor": "reglas"}).json()
    chat = _crear(entorno, entrevista_id=creada["entrevista"]["entrevista_id"])
    salida = cliente.post(f"/asistente/conversaciones/{chat['conversacion_id']}/mensajes", json={
        "mensaje_id": "mensaje_sin_evaluar", "texto": "¿Cómo me fue en la entrevista?"})
    assert salida.status_code == 200
    mensaje = salida.json()["mensajes"][0]
    assert mensaje["estado"] == "informacion_insuficiente"
    assert mensaje["modelo"] == "determinista" and mensaje["evidencias"] == []
    assert proveedor.llamadas == 0


@pytest.mark.parametrize("falsa", ["id", "puntaje", "habilidad"])
def test_salida_infundada_rechazada_sin_guardar_respuesta(entorno, falsa, monkeypatch):
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "1")
    cliente, servicio, proveedor, _, _ = entorno
    chat = _crear(entorno)
    cid = chat["conversacion_id"]

    def generar(mensajes, esquema):
        proveedor.llamadas += 1
        fuentes = json.loads(mensajes[1]["content"])["evidencias"]
        referencia = fuentes[0]["evidencia_id"]
        texto = {"id": "El perfil declara Python.", "puntaje": "Razonamiento obtuvo 2/2.",
                 "habilidad": "El perfil declara Java."}[falsa]
        return json.dumps({"estado": "respondida", "respuesta": texto,
                           "evidencia_ids": ["evidencia_inventada" if falsa == "id" else referencia],
                           "advertencias": []})

    proveedor.generar = generar
    fallo = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_invalido", "texto": "¿Qué habilidades tengo?"})
    assert fallo.status_code == 502, fallo.text
    assert proveedor.llamadas == 2
    recuperada = cliente.get(f"/asistente/conversaciones/{cid}").json()
    assert recuperada["mensajes"] == [] and recuperada["estado"] == "lista"


def test_modo_flexible_guarda_respuesta_y_conserva_contexto(entorno, monkeypatch):
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "0")
    cliente, _, proveedor, _, _ = entorno
    cid = _crear(entorno)["conversacion_id"]

    def generar(mensajes, esquema):
        proveedor.llamadas += 1
        datos = json.loads(mensajes[1]["content"])
        proveedor.mensajes.append(datos)
        return json.dumps({"estado": "respondida", "respuesta": "El perfil declara Java.",
                           "evidencia_ids": ["evidencia_inventada"], "advertencias": []})

    proveedor.generar = generar
    preguntas = ["¿Por qué me recomendaste esta vacante?",
                 "¿Cuáles de mis habilidades se adaptan mejor a este puesto?",
                 "¿Y cuáles debería mejorar?", "Explícamelo de una manera más sencilla"]
    for numero, pregunta in enumerate(preguntas, 1):
        respuesta = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
            "mensaje_id": f"mensaje_flexible_{numero}", "texto": pregunta})
        assert respuesta.status_code == 200, respuesta.text
        mensaje = respuesta.json()["mensajes"][-1]
        assert mensaje["respuesta"] == "El perfil declara Java."
        assert mensaje["evidencias"] == []
        assert "no ha pasado la validación" in mensaje["advertencias"][0]
        assert mensaje["intentos_inferencia"] == 1
    assert proveedor.llamadas == 4
    assert proveedor.mensajes[-1]["historial_reciente"][-1]["pregunta"] == preguntas[-2]
    assert len(cliente.get(f"/asistente/conversaciones/{cid}").json()["mensajes"]) == 4


def test_modo_flexible_recupera_texto_sin_json_y_rechaza_vacio(entorno, monkeypatch):
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "0")
    cliente, _, proveedor, _, _ = entorno
    cid = _crear(entorno)["conversacion_id"]
    proveedor.generar = lambda *_: '```json\n{"respuesta":"Puedes mejorar Python."\n```'
    respuesta = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_texto_recuperado", "texto": "¿Qué conocimientos debería mejorar?"})
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["mensajes"][0]["respuesta"] == "Puedes mejorar Python."
    proveedor.generar = lambda *_: "  "
    assert cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_vacio_real", "texto": "¿Y cuáles debería mejorar?"}).status_code == 502


def test_mensajes_concurrentes_no_se_duplican(entorno):
    cliente, _, proveedor, _, _ = entorno
    cid = _crear(entorno)["conversacion_id"]
    inicio, continuar = Event(), Event()
    original = proveedor.generar

    def esperar(mensajes, esquema):
        inicio.set()
        assert continuar.wait(5)
        return original(mensajes, esquema)

    proveedor.generar = esperar
    with ThreadPoolExecutor(max_workers=2) as executor:
        futuro = executor.submit(cliente.post, f"/asistente/conversaciones/{cid}/mensajes",
                                 json={"mensaje_id": "mensaje_concurrente", "texto": "¿Qué habilidades tengo?"})
        assert inicio.wait(5)
        segunda = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
            "mensaje_id": "mensaje_concurrente", "texto": "¿Qué habilidades tengo?"})
        assert segunda.status_code == 409
        continuar.set()
        assert futuro.result(timeout=10).status_code == 200
    assert len(cliente.get(f"/asistente/conversaciones/{cid}").json()["mensajes"]) == 1


def test_perfil_minimo_y_experiencia_ausente(entorno):
    cliente, _, proveedor, _, _ = entorno
    minimo = cliente.post("/recomendaciones", json={"habilidades": ["Python"], "tipo_dato": "ficticio"}).json()
    perfil = {"habilidades": ["Python"], "tipo_dato": "ficticio",
              "perfil_id": minimo["perfil_id"], "version_perfil": minimo["version_perfil"]}
    creada = cliente.post("/asistente/conversaciones", json={"perfil": perfil})
    assert creada.status_code == 201, creada.text
    cid = creada.json()["conversacion_id"]
    salida = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_experiencia", "texto": "¿Qué experiencia tengo registrada?"})
    assert salida.status_code == 200
    mensaje = salida.json()["mensajes"][0]
    assert mensaje["estado"] == "informacion_insuficiente" and mensaje["modelo"] == "determinista"
    assert proveedor.llamadas == 0


def test_identificador_repetido_con_otro_texto_y_conversacion_inexistente(entorno):
    cliente, _, _, _, _ = entorno
    cid = _crear(entorno)["conversacion_id"]
    assert cliente.get("/asistente/conversaciones/inexistente").status_code == 404
    assert cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_repetido", "texto": "¿Qué habilidades tengo?"}).status_code == 200
    assert cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_repetido", "texto": "Otra pregunta"}).status_code == 409


def test_error_de_proveedor_no_guarda_asistente_exitoso(entorno):
    cliente, _, proveedor, _, _ = entorno
    cid = _crear(entorno)["conversacion_id"]

    def fallar(*_):
        raise ModeloAsistenteNoDisponible("Ollama no está disponible.")

    proveedor.generar = fallar
    assert cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_sin_modelo", "texto": "¿Qué habilidades tengo?"}).status_code == 503
    assert cliente.get(f"/asistente/conversaciones/{cid}").json()["mensajes"] == []

    def inferencia_fallida(*_):
        raise InferenciaAsistenteInvalida("Falló la inferencia local.")

    proveedor.generar = inferencia_fallida
    assert cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_inferencia_fallida", "texto": "¿Qué habilidades tengo?"}).status_code == 502
    assert cliente.get(f"/asistente/conversaciones/{cid}").json()["mensajes"] == []


def test_contexto_acotado_y_puntuacion_falsa_rechazada(entorno, monkeypatch):
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "1")
    cliente, _, proveedor, perfil, ranking = entorno
    primera = ranking["resultados"][0]
    entrevista = cliente.post("/entrevistas", json={"perfil": perfil, "vacante_id": primera["vacante_id"],
                                                   "version_vacante": primera["version_vacante"], "motor": "reglas"}).json()
    eid = entrevista["entrevista"]["entrevista_id"]
    pregunta = entrevista["entrevista"]["preguntas"][0]
    cliente.post(f"/entrevistas/{eid}/respuestas", json={"respuestas": [
        {"pregunta_id": pregunta["pregunta_id"],
         "texto_respuesta": "Aplicaría Python al análisis y verificaría el resultado con pruebas."}]})
    assert cliente.post(f"/entrevistas/{eid}/evaluar").status_code == 200
    cid = _crear(entorno, entrevista_id=eid)["conversacion_id"]

    def falso(mensajes, esquema):
        datos = json.loads(mensajes[1]["content"])
        assert len(datos["evidencias"]) <= MAX_EVIDENCIAS
        assert len(mensajes[0]["content"]) + len(mensajes[1]["content"]) <= MAX_CONTEXTO
        fuente = next(e for e in datos["evidencias"] if e["campo"] == "resumen.promedio_por_criterio.razonamiento")
        falso_valor = 0 if float(fuente["valor"]) != 0 else 2
        return json.dumps({"estado": "respondida", "respuesta": f"Razonamiento obtuvo {falso_valor}/2.",
                           "evidencia_ids": [fuente["evidencia_id"]], "advertencias": []})

    proveedor.generar = falso
    salida = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_puntaje_falso", "texto": "¿Cómo me fue en razonamiento?"})
    assert salida.status_code == 502, salida.text
    assert cliente.get(f"/asistente/conversaciones/{cid}").json()["mensajes"] == []


def test_voz_provisional_no_se_usa_como_respuesta_confirmada(entorno):
    cliente, servicio, _, perfil, ranking = entorno
    primera = ranking["resultados"][0]
    entrevista = cliente.post("/entrevistas", json={"perfil": perfil, "vacante_id": primera["vacante_id"],
                                                   "version_vacante": primera["version_vacante"], "motor": "reglas"}).json()
    eid = entrevista["entrevista"]["entrevista_id"]
    pid = entrevista["entrevista"]["preguntas"][0]["pregunta_id"]
    sesion, revision = servicio.entrevistas.obtener(eid)
    sesion["respuestas"] = [{"respuesta_id": "respuesta_voz", "entrevista_id": eid, "pregunta_id": pid,
                            "texto_respuesta": "Texto provisional", "origen_respuesta": "voz",
                            "transcripcion_id": "transcripcion_voz"}]
    sesion["transcripciones"] = [{"pregunta_id": pid, "transcripcion": {
        "transcripcion_id": "transcripcion_voz", "texto_final": None,
        "estado_confirmacion": "pendiente"}}]
    servicio.entrevistas.actualizar(sesion, revision)
    assert not any(e["campo"].startswith("respuestas.") for e in _entrevista_fuentes(sesion, "respuesta"))
    sesion["transcripciones"][0]["transcripcion"].update(texto_final="Texto provisional", estado_confirmacion="confirmada")
    assert any(e["campo"].startswith("respuestas.") for e in _entrevista_fuentes(sesion, "respuesta"))
    assert not any(e["campo"].startswith("evaluaciones.") for e in _entrevista_fuentes(sesion, "respuesta"))


def test_no_niega_meses_que_constan_en_respuesta_confirmada(entorno, monkeypatch):
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "1")
    cliente, _, proveedor, perfil, ranking = entorno
    primera = ranking["resultados"][0]
    entrevista = cliente.post("/entrevistas", json={"perfil": perfil, "vacante_id": primera["vacante_id"],
                                                   "version_vacante": primera["version_vacante"],
                                                   "motor": "reglas"}).json()
    eid = entrevista["entrevista"]["entrevista_id"]
    pregunta = entrevista["entrevista"]["preguntas"][0]
    registrada = cliente.post(f"/entrevistas/{eid}/respuestas", json={"respuestas": [
        {"pregunta_id": pregunta["pregunta_id"],
         "texto_respuesta": "Usé mi experiencia de doce meses y verifiqué el resultado."}]})
    assert registrada.status_code == 200, registrada.text
    assert cliente.post(f"/entrevistas/{eid}/evaluar").status_code == 200
    cid = _crear(entorno, entrevista_id=eid)["conversacion_id"]

    def inventar_ausencia(mensajes, esquema):
        datos = json.loads(mensajes[1]["content"])
        fuente = next(e for e in datos["evidencias"] if e["origen"] == "entrevista")
        return json.dumps({"estado": "respondida",
                           "respuesta": "No se encontró evidencia que confirme la mención específica de la cantidad de meses de experiencia en la respuesta.",
                           "evidencia_ids": [fuente["evidencia_id"]], "advertencias": []})

    proveedor.generar = inventar_ausencia
    salida = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_meses_inventados", "texto": "¿Cuántos meses mencioné en mi respuesta?"})
    assert salida.status_code == 502, salida.text
    assert cliente.get(f"/asistente/conversaciones/{cid}").json()["mensajes"] == []


def test_criterio_minimo_debe_coincidir_con_el_resumen():
    fuente = {"evidencia_id": "evidencia_claridad", "origen": "entrevista",
              "campo": "resumen.promedio_por_criterio.claridad", "valor": "2"}
    salida = json.dumps({"estado": "respondida",
                         "respuesta": "El criterio con el promedio más bajo es claridad, con 2/2.",
                         "evidencia_ids": [fuente["evidencia_id"]], "advertencias": []})
    with pytest.raises(InferenciaAsistenteInvalida, match="menor promedio"):
        _validar_chat(salida, [fuente], "¿Qué criterio fue el más bajo?", faltante=False,
                      base=[], comprobaciones=[], evaluaciones=[{}], total_preguntas=None,
                      respuestas_confirmadas=[], promedios={"pertinencia": 1, "claridad": 2})


def test_qwen_simulado_no_pierde_conversacion_si_vence_durante_inferencia(entorno):
    cliente, servicio, proveedor, _, _ = entorno
    tiempo = [1000.0]
    servicio.repositorio.retencion = RetencionTemporal(horas=1 / 3600, reloj=lambda: tiempo[0])
    cid = _crear(entorno)["conversacion_id"]
    original = proveedor.generar

    def generar_lento(mensajes, esquema):
        tiempo[0] += 2
        assert servicio.repositorio.limpiar_vencidos() == 0
        return original(mensajes, esquema)

    proveedor.generar = generar_lento
    salida = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_lento", "texto": "¿Qué habilidades tengo?"})
    assert salida.status_code == 200, salida.text
    assert len(servicio.repositorio.obtener(cid)[0]["mensajes"]) == 1


def test_actividad_de_chat_renueva_entrevista_vinculada(entorno):
    cliente, servicio, _, perfil, ranking = entorno
    tiempo = [1000.0]
    retencion = RetencionTemporal(horas=1 / 3600, reloj=lambda: tiempo[0])
    servicio.repositorio.retencion = retencion
    servicio.entrevistas.retencion = retencion
    primera = ranking["resultados"][0]
    creada = cliente.post("/entrevistas", json={"perfil": perfil, "vacante_id": primera["vacante_id"],
                                                "version_vacante": primera["version_vacante"], "motor": "reglas"})
    assert creada.status_code == 201, creada.text
    eid = creada.json()["entrevista"]["entrevista_id"]
    tiempo[0] += 0.5
    cid = _crear(entorno, entrevista_id=eid)["conversacion_id"]
    tiempo[0] += 0.6
    salida = cliente.post(f"/asistente/conversaciones/{cid}/mensajes", json={
        "mensaje_id": "mensaje_renueva_fuente", "texto": "¿Qué habilidades tengo?"})
    assert salida.status_code == 200, salida.text
    tiempo[0] += 0.5
    assert cliente.get(f"/entrevistas/{eid}").status_code == 200
    assert cliente.get(f"/asistente/conversaciones/{cid}").status_code == 200
