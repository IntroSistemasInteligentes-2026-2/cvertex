"""Integración HTTP de voz con STT simulado y SQLite real; no descarga pesos."""

import io
import wave
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.controllers.entrevistas import obtener_servicio_entrevistas
from app.controllers.voz import obtener_servicio_voz
from app.repository.entrevistas import RepositorioEntrevistas
from app.repository.temporalidad import RetencionTemporal
from app.service.entrevistas.servicio import ServicioEntrevistas
from app.service.recomendacion.servicio import obtener_servicio_recomendacion
from app.service.voz.servicio import ServicioVoz
from app.domain.contratos_entrevista import validar_respuestas_entrevista
from app.domain.contratos_voz import validar_transcripciones
from app.service.entrevistas.entrevista_texto import lote
from app.configuration.stt import ConfiguracionSTT
from app.domain.transcripcion_interna_dto import ResultadoMotor
from app.service.voz.transcripcion import Transcriptor
from main import app


class MotorFalso:
    def __init__(self, texto="Usé Python para limpiar datos y luego comprobé el resultado."):
        self.texto = texto
        self.llamadas = 0

    def transcribir(self, audio, configuracion):
        self.llamadas += 1
        return ResultadoMotor([{"inicio": 0.0, "fin": 0.4, "texto": self.texto}], 0.5, "es") if self.texto else ResultadoMotor([], 0.5, "es")


def wav_breve():
    memoria = io.BytesIO()
    with wave.open(memoria, "wb") as archivo:
        archivo.setnchannels(1)
        archivo.setsampwidth(2)
        archivo.setframerate(16000)
        archivo.writeframes(b"\x01\x00" * 8000)
    return memoria.getvalue()


def wav_largo():
    memoria = io.BytesIO()
    with wave.open(memoria, "wb") as archivo:
        archivo.setnchannels(1)
        archivo.setsampwidth(2)
        archivo.setframerate(16000)
        archivo.writeframes(b"\x01\x00" * (61 * 16000))
    return memoria.getvalue()


@pytest.fixture
def entorno(tmp_path):
    repositorio = RepositorioEntrevistas(tmp_path / "entrevistas.sqlite3")
    entrevistas = ServicioEntrevistas(obtener_servicio_recomendacion(), repositorio)
    motor = MotorFalso()
    voz = ServicioVoz(entrevistas, Transcriptor(ConfiguracionSTT(), motor))
    app.dependency_overrides[obtener_servicio_entrevistas] = lambda: entrevistas
    app.dependency_overrides[obtener_servicio_voz] = lambda: voz
    try:
        with TestClient(app) as cliente:
            perfil = {"perfil_id": "perfil_voz_http", "habilidades": ["python", "sql"],
                      "tipo_dato": "ficticio", "experiencia_meses": 12}
            ranking = cliente.post("/recomendaciones", json=perfil)
            assert ranking.status_code == 200
            vacante = ranking.json()["resultados"][0]
            yield cliente, entrevistas, voz, motor, perfil, vacante, repositorio
    finally:
        app.dependency_overrides.clear()


def crear(entorno, modalidad="voz"):
    cliente, _, _, _, perfil, vacante, _ = entorno
    resultado = cliente.post("/entrevistas", json={
        "perfil": perfil, "vacante_id": vacante["vacante_id"],
        "version_vacante": vacante["version_vacante"], "motor": "reglas",
        "modalidad_respuesta": modalidad,
    })
    assert resultado.status_code == 201, resultado.text
    return resultado.json()


def subir(cliente, entrevista_id, pregunta_id, audio=None, nombre="respuesta.wav"):
    return cliente.post(f"/entrevistas/{entrevista_id}/preguntas/{pregunta_id}/transcripciones",
                        files={"archivo": (nombre, wav_breve() if audio is None else audio, "audio/wav")})


def test_confirmacion_persistencia_evaluacion_y_reinicio(entorno):
    cliente, entrevistas, _, motor, _, _, repositorio = entorno
    inicial = crear(entorno)
    entrevista_id = inicial["entrevista"]["entrevista_id"]
    preguntas = inicial["entrevista"]["preguntas"]
    subida = subir(cliente, entrevista_id, preguntas[0]["pregunta_id"])
    assert subida.status_code == 201, subida.text
    registro = subida.json()["transcripcion"]
    transcripcion_id = registro["transcripcion_id"]
    assert registro["estado_confirmacion"] == "pendiente"
    assert registro["texto_final"] is None
    assert "cvertex_voz_" not in registro["audio_ref"]
    validar_transcripciones(lote([registro]))
    assert cliente.post(f"/entrevistas/{entrevista_id}/evaluar").status_code == 409
    consulta = cliente.get(f"/entrevistas/{entrevista_id}/transcripciones/{transcripcion_id}")
    assert consulta.status_code == 200
    assert consulta.json()["pregunta_id"] == preguntas[0]["pregunta_id"]
    ruta_confirmar = f"/entrevistas/{entrevista_id}/transcripciones/{transcripcion_id}/confirmar"
    requisito = preguntas[0]["requisito_evaluado"].replace("_", " ")
    final = (f"Primero apliqué {requisito} para resolver la tarea. Luego validé el resultado "
             "porque necesitaba comprobar su calidad y explicar los pasos.")
    if preguntas[0]["requisito_evaluado"] == "experiencia_minima_meses":
        final = "Primero usé mi experiencia de doce meses para resolver la tarea. Luego validé el resultado porque era necesario."
    confirmacion = cliente.post(ruta_confirmar, json={"texto_final": final})
    assert confirmacion.status_code == 200, confirmacion.text
    assert confirmacion.json()["transcripcion"]["transcripcion"]["estado_confirmacion"] == "corregida"
    assert cliente.post(ruta_confirmar, json={"texto_final": final}).status_code == 200
    assert cliente.post(ruta_confirmar, json={"texto_final": "Otro texto"}).status_code == 409
    guardada = cliente.get(f"/entrevistas/{entrevista_id}").json()
    respuesta = guardada["respuestas"][0]
    assert respuesta["origen_respuesta"] == "voz" and respuesta["transcripcion_id"] == transcripcion_id
    assert respuesta["texto_respuesta"] == final
    validar_respuestas_entrevista(lote(guardada["respuestas"]))
    assert cliente.get(f"/entrevistas/{entrevista_id}/transcripciones/{transcripcion_id}").json()["transcripcion"]["texto_transcrito"] != final
    # El servicio nuevo solo necesita SQLite; no consulta el almacén de perfiles.
    reconstruido = ServicioEntrevistas(entrevistas.recomendaciones, RepositorioEntrevistas(repositorio.ruta))
    app.dependency_overrides[obtener_servicio_entrevistas] = lambda: reconstruido
    app.dependency_overrides[obtener_servicio_voz] = lambda: ServicioVoz(reconstruido, Transcriptor(ConfiguracionSTT(), motor))
    assert cliente.get(f"/entrevistas/{entrevista_id}").json()["respuestas"][0] == respuesta
    for pregunta in preguntas[1:]:
        requisito = pregunta["requisito_evaluado"].replace("_", " ")
        motor.texto = (f"Primero apliqué {requisito} para resolver la tarea. Luego validé el resultado "
                       "porque necesitaba comprobar su calidad y explicar los pasos.")
        if pregunta["requisito_evaluado"] == "experiencia_minima_meses":
            motor.texto = "Primero usé mi experiencia de doce meses para resolver la tarea. Luego validé el resultado porque era necesario."
        nueva = subir(cliente, entrevista_id, pregunta["pregunta_id"])
        assert nueva.status_code == 201
        tid = nueva.json()["transcripcion"]["transcripcion_id"]
        assert cliente.post(f"/entrevistas/{entrevista_id}/transcripciones/{tid}/confirmar",
                            json={"texto_final": motor.texto}).status_code == 200
    evaluada = cliente.post(f"/entrevistas/{entrevista_id}/evaluar")
    assert evaluada.status_code == 200, evaluada.text
    assert evaluada.json()["entrevista"]["estado"] == "finalizada"
    assert evaluada.json()["resumen"]["respuestas_evaluadas"] == 3
    assert len(evaluada.json()["evaluaciones"]) == 3
    assert motor.llamadas == 3


@pytest.mark.parametrize("audio,nombre,esperado", [
    (b"", "respuesta.wav", 422),
    (b"no es audio", "respuesta.wav", 422),
    (b"no es audio", "respuesta.txt", 422),
    (b"a" * (10 * 1024 * 1024 + 1), "respuesta.wav", 422),
])
def test_audio_rechazado_antes_de_inferencia(entorno, audio, nombre, esperado):
    cliente, _, _, motor, _, _, _ = entorno
    entrevista = crear(entorno)
    respuesta = subir(cliente, entrevista["entrevista"]["entrevista_id"],
                      entrevista["entrevista"]["preguntas"][0]["pregunta_id"], audio, nombre)
    assert respuesta.status_code == esperado
    assert motor.llamadas == 0


def test_referencias_modalidad_y_confirmacion_invalida(entorno):
    cliente, _, _, _, _, _, _ = entorno
    voz = crear(entorno)
    otra = crear(entorno)
    texto = crear(entorno, "texto")
    vid = voz["entrevista"]["entrevista_id"]
    pregunta = voz["entrevista"]["preguntas"][0]["pregunta_id"]
    ajena = otra["entrevista"]["preguntas"][0]["pregunta_id"]
    assert subir(cliente, vid, ajena).status_code == 422
    assert subir(cliente, texto["entrevista"]["entrevista_id"], texto["entrevista"]["preguntas"][0]["pregunta_id"]).status_code == 409
    subida = subir(cliente, vid, pregunta).json()
    tid = subida["transcripcion"]["transcripcion_id"]
    assert cliente.get(f"/entrevistas/{otra['entrevista']['entrevista_id']}/transcripciones/{tid}").status_code == 404
    assert cliente.post(f"/entrevistas/{vid}/transcripciones/{tid}/confirmar", json={"texto_final": "  "}).status_code == 422
    assert cliente.post(f"/entrevistas/{otra['entrevista']['entrevista_id']}/transcripciones/{tid}/confirmar",
                        json={"texto_final": "texto"}).status_code == 404
    assert cliente.post(f"/entrevistas/{vid}/respuestas", json={"respuestas": [{"pregunta_id": pregunta,
                       "texto_respuesta": "falso", "origen_respuesta": "voz", "transcripcion_id": tid}]}).status_code == 422


def test_sin_voz_y_modelo_ausente(entorno):
    cliente, _, voz, motor, _, _, _ = entorno
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    pid = entrevista["entrevista"]["preguntas"][0]["pregunta_id"]
    motor.texto = ""
    assert subir(cliente, eid, pid).status_code == 422
    assert cliente.get(f"/entrevistas/{eid}").json()["transcripciones"] == []

    class MotorSinModelo:
        def transcribir(self, audio, configuracion):
            from app.exceptions.transcripcion import ErrorVoz
            raise ErrorVoz("modelo_no_disponible", "ruta privada")

    voz.transcriptor.motor = MotorSinModelo()
    respuesta = subir(cliente, eid, pid)
    assert respuesta.status_code == 503
    assert "ruta privada" not in respuesta.text


def test_duracion_y_conflicto_de_pregunta_respondida(entorno):
    cliente, _, _, motor, _, _, _ = entorno
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    pid = entrevista["entrevista"]["preguntas"][0]["pregunta_id"]
    assert subir(cliente, eid, pid, wav_largo()).status_code == 422
    assert motor.llamadas == 0
    tid = subir(cliente, eid, pid).json()["transcripcion"]["transcripcion_id"]
    assert cliente.post(f"/entrevistas/{eid}/transcripciones/{tid}/confirmar",
                       json={"texto_final": motor.texto}).status_code == 200
    assert subir(cliente, eid, pid).status_code == 409


def test_confirmacion_atomica_ante_conflicto_sqlite(entorno, monkeypatch):
    cliente, _, _, motor, _, _, repositorio = entorno
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    pid = entrevista["entrevista"]["preguntas"][0]["pregunta_id"]
    tid = subir(cliente, eid, pid).json()["transcripcion"]["transcripcion_id"]
    original = repositorio.actualizar

    def conflicto(*args):
        from app.exceptions.entrevista import EntrevistaEnConflicto
        raise EntrevistaEnConflicto("La revisión cambió.")

    monkeypatch.setattr(repositorio, "actualizar", conflicto)
    assert cliente.post(f"/entrevistas/{eid}/transcripciones/{tid}/confirmar",
                       json={"texto_final": motor.texto}).status_code == 409
    monkeypatch.setattr(repositorio, "actualizar", original)
    actual = cliente.get(f"/entrevistas/{eid}").json()
    assert actual["respuestas"] == []
    assert actual["transcripciones"][0]["transcripcion"]["estado_confirmacion"] == "pendiente"


def test_respuesta_voz_pendiente_sin_puntajes_ficticios(entorno):
    cliente, _, _, motor, _, _, repositorio = entorno
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    pid = entrevista["entrevista"]["preguntas"][0]["pregunta_id"]
    motor.texto = "No sé."
    tid = subir(cliente, eid, pid).json()["transcripcion"]["transcripcion_id"]
    assert cliente.post(f"/entrevistas/{eid}/transcripciones/{tid}/confirmar",
                       json={"texto_final": motor.texto}).status_code == 200
    primera = cliente.post(f"/entrevistas/{eid}/evaluar").json()
    assert primera["evaluaciones"] == [] and primera["resumen"]["respuestas_evaluadas"] == 0
    assert primera["entrevista"]["estado"] == "en_curso"
    respuesta_id = primera["respuestas"][0]["respuesta_id"]
    assert repositorio.obtener(eid)[0]["intentos_evaluacion"][respuesta_id] == 1
    segunda = cliente.post(f"/entrevistas/{eid}/evaluar?reintentar_pendientes=true").json()
    assert segunda["evaluaciones"] == []
    assert repositorio.obtener(eid)[0]["intentos_evaluacion"][respuesta_id] == 2


def test_texto_y_voz_conservan_evaluacion_previa(entorno):
    cliente, _, _, motor, _, _, _ = entorno
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    primera, segunda = entrevista["entrevista"]["preguntas"][:2]
    requisito = primera["requisito_evaluado"].replace("_", " ")
    texto = f"Primero apliqué {requisito} para resolver la tarea y luego validé el resultado porque era necesario."
    if primera["requisito_evaluado"] == "experiencia_minima_meses":
        texto = "Primero usé mi experiencia de doce meses y luego validé el resultado porque era necesario."
    assert cliente.post(f"/entrevistas/{eid}/respuestas", json={"respuestas": [
        {"pregunta_id": primera["pregunta_id"], "texto_respuesta": texto}]}).status_code == 200
    parcial = cliente.post(f"/entrevistas/{eid}/evaluar").json()
    assert parcial["resumen"]["respuestas_evaluadas"] == 1
    evaluacion_previa = parcial["evaluaciones"][0]
    requisito = segunda["requisito_evaluado"].replace("_", " ")
    motor.texto = f"Primero apliqué {requisito} para resolver la tarea y luego validé el resultado porque era necesario."
    if segunda["requisito_evaluado"] == "experiencia_minima_meses":
        motor.texto = "Primero usé mi experiencia de doce meses y luego validé el resultado porque era necesario."
    tid = subir(cliente, eid, segunda["pregunta_id"]).json()["transcripcion"]["transcripcion_id"]
    assert cliente.post(f"/entrevistas/{eid}/transcripciones/{tid}/confirmar",
                       json={"texto_final": motor.texto}).status_code == 200
    completa = cliente.post(f"/entrevistas/{eid}/evaluar").json()
    assert completa["resumen"]["respuestas_evaluadas"] == 2
    assert completa["evaluaciones"][0] == evaluacion_previa
    assert {r["origen_respuesta"] for r in completa["respuestas"]} == {"texto", "voz"}


@pytest.mark.parametrize("misma_pregunta", [False, True])
def test_transcripcion_con_modificacion_concurrente(entorno, misma_pregunta):
    cliente, _, voz, motor, _, _, _ = entorno
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    primera, segunda = entrevista["entrevista"]["preguntas"][:2]
    transcripcion_ajena = None
    if not misma_pregunta:
        transcripcion_ajena = subir(cliente, eid, segunda["pregunta_id"]).json()["transcripcion"]["transcripcion_id"]

    inicio, continuar = Event(), Event()

    class MotorBloqueado:
        llamadas = 0

        def transcribir(self, audio, configuracion):
            self.llamadas += 1
            inicio.set()
            assert continuar.wait(5), "La solicitud concurrente no llegó al transcriptor"
            return ResultadoMotor([{"inicio": 0.0, "fin": 0.4, "texto": motor.texto}], 0.5, "es")

    bloqueado = MotorBloqueado()
    voz.transcriptor.motor = bloqueado
    with ThreadPoolExecutor(max_workers=2) as executor:
        futuro = executor.submit(subir, cliente, eid, primera["pregunta_id"])
        assert inicio.wait(5)
        if misma_pregunta:
            cambio = cliente.post(f"/entrevistas/{eid}/respuestas", json={"respuestas": [
                {"pregunta_id": primera["pregunta_id"], "texto_respuesta": "Respuesta escrita concurrente."}]})
        else:
            cambio = cliente.post(f"/entrevistas/{eid}/transcripciones/{transcripcion_ajena}/confirmar",
                                  json={"texto_final": motor.texto})
        assert cambio.status_code == 200, cambio.text
        continuar.set()
        salida = futuro.result(timeout=10)

    estado = cliente.get(f"/entrevistas/{eid}").json()
    assert bloqueado.llamadas == 1
    if misma_pregunta:
        assert salida.status_code == 409
        assert len(estado["respuestas"]) == 1
        assert estado["respuestas"][0]["origen_respuesta"] == "texto"
        assert estado["transcripciones"] == []
    else:
        assert salida.status_code == 201, salida.text
        assert len(estado["respuestas"]) == 1
        assert estado["respuestas"][0]["transcripcion_id"] == transcripcion_ajena
        assert {v["pregunta_id"] for v in estado["transcripciones"]} == {
            primera["pregunta_id"], segunda["pregunta_id"]}
        assert salida.json()["transcripcion"]["estado_confirmacion"] == "pendiente"


def test_reintenta_solo_escritura_si_revision_cambia_despues_de_whisper(entorno, monkeypatch):
    cliente, _, _, motor, _, _, repositorio = entorno
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    primera, segunda = entrevista["entrevista"]["preguntas"][:2]
    original = repositorio.actualizar
    intentos_escritura = 0

    def actualizacion_concurrente(sesion, revision):
        nonlocal intentos_escritura
        intentos_escritura += 1
        if intentos_escritura == 1:
            vigente, revision_vigente = repositorio.obtener(eid)
            vigente["respuestas"].append({
                "respuesta_id": "respuesta_concurrente", "entrevista_id": eid,
                "pregunta_id": segunda["pregunta_id"], "texto_respuesta": "Respuesta de otra solicitud.",
                "origen_respuesta": "texto", "transcripcion_id": None,
            })
            original(vigente, revision_vigente)
        original(sesion, revision)

    monkeypatch.setattr(repositorio, "actualizar", actualizacion_concurrente)
    subida = subir(cliente, eid, primera["pregunta_id"])
    assert subida.status_code == 201, subida.text
    assert intentos_escritura == 2
    assert motor.llamadas == 1
    guardada = cliente.get(f"/entrevistas/{eid}").json()
    assert guardada["respuestas"][0]["pregunta_id"] == segunda["pregunta_id"]
    assert guardada["transcripciones"][0]["pregunta_id"] == primera["pregunta_id"]


def test_whisper_no_pierde_entrevista_si_vence_durante_inferencia(entorno):
    cliente, _, voz, motor, _, _, repositorio = entorno
    tiempo = [1000.0]
    repositorio.retencion = RetencionTemporal(horas=1 / 3600, reloj=lambda: tiempo[0])
    entrevista = crear(entorno)
    eid = entrevista["entrevista"]["entrevista_id"]
    pregunta = entrevista["entrevista"]["preguntas"][0]["pregunta_id"]
    original = motor.transcribir

    def transcribir_lento(audio, configuracion):
        tiempo[0] += 2
        assert repositorio.limpiar_vencidos() == 0
        return original(audio, configuracion)

    motor.transcribir = transcribir_lento
    salida = subir(cliente, eid, pregunta)
    assert salida.status_code == 201, salida.text
    assert repositorio.obtener(eid)[0]["transcripciones"][0]["pregunta_id"] == pregunta
