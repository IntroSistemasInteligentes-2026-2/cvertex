"""Integración HTTP del asistente con proveedor LLM simulado."""

import json

import pytest
from fastapi.testclient import TestClient

from app.configuration.settings import Settings
from app.controllers.asistente import obtener_servicio_asistente
from app.exceptions.asistente import ModeloAsistenteNoDisponible
from app.service.asistente.servicio import ServicioAsistente
from app.service.recomendacion.servicio import obtener_servicio_recomendacion
from main import app


def test_configuracion_prefiere_variable_del_proceso(tmp_path, monkeypatch):
    archivo = tmp_path / ".env"
    archivo.write_text("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA=0\n", encoding="utf-8")
    assert Settings(_env_file=archivo).cvertex_asistente_validacion_estricta == 0
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "1")
    assert Settings(_env_file=archivo).cvertex_asistente_validacion_estricta == 1


class ProveedorAPI:
    modelo = "simulado_api"
    version_modelo = None

    def generar(self, mensajes, esquema):
        datos = json.loads(mensajes[1]["content"])
        comprobacion = next(e for e in datos["evidencias"] if e["origen"] == "recomendacion"
                            and '"valor_requerido":"python"' in e["valor"])
        return json.dumps({
            "estado": "respondida",
            "respuesta": "Python está declarado en el perfil y coincide con el requisito.",
            "evidencia_ids": [datos["evidencias"][0]["evidencia_id"], comprobacion["evidencia_id"]],
            "advertencias": [],
        })


@pytest.fixture
def cliente():
    app.dependency_overrides[obtener_servicio_asistente] = lambda: ServicioAsistente(
        obtener_servicio_recomendacion(), ProveedorAPI(),
    )
    try:
        with TestClient(app) as prueba:
            yield prueba
    finally:
        app.dependency_overrides.clear()


def test_recomendacion_y_asistente_comparten_perfil_y_vacante(cliente):
    perfil = {"perfil_id": "perfil_api_001", "habilidades": ["Python", "SQL"],
              "cargo_objetivo": "Analista de datos junior", "tipo_dato": "ficticio"}
    ranking = cliente.post("/recomendaciones", json=perfil)
    assert ranking.status_code == 200
    elegida = ranking.json()["resultados"][0]
    respuesta = cliente.post("/asistente/consultar", json={
        "perfil": perfil, "vacante_id": elegida["vacante_id"],
        "version_vacante": elegida["version_vacante"],
        "pregunta": "¿Qué habilidades coinciden?",
    })
    assert respuesta.status_code == 200, respuesta.text
    documento = respuesta.json()
    assert documento["version_esquema"] == "1.0.0"
    assert documento["modelo"] == "simulado_api"
    assert documento["perfil_id"] == perfil["perfil_id"]
    assert documento["vacante_id"] == elegida["vacante_id"]
    assert documento["evidencias"][0]["valor"] == "Python"


def test_asistente_con_perfil_confirmado_versionado(cliente):
    borrador = {"habilidades": ["Python", "SQL"], "cargo_objetivo": "Analista de datos junior",
                "tipo_dato": "ficticio"}
    ranking = cliente.post("/recomendaciones", json=borrador)
    assert ranking.status_code == 200
    datos = ranking.json()
    vacante = datos["resultados"][0]
    confirmado = {**borrador, "perfil_id": datos["perfil_id"], "version_perfil": datos["version_perfil"]}
    respuesta = cliente.post("/asistente/consultar", json={
        "perfil": confirmado, "vacante_id": vacante["vacante_id"],
        "version_vacante": vacante["version_vacante"], "pregunta": "¿Qué habilidades coinciden?",
    })
    assert respuesta.status_code == 200, respuesta.text
    assert (respuesta.json()["perfil_id"], respuesta.json()["version_perfil"]) == (
        datos["perfil_id"], datos["version_perfil"])


def test_api_rechaza_pregunta_vacia_y_vacante_ajena(cliente):
    perfil = {"perfil_id": "perfil_api_002", "habilidades": ["Python"],
              "cargo_objetivo": "Analista de datos junior", "tipo_dato": "ficticio"}
    cuerpo = {"perfil": perfil, "vacante_id": "vacante_sint_001", "version_vacante": 1}
    assert cliente.post("/asistente/consultar", json={**cuerpo, "pregunta": "  "}).status_code == 422
    assert cliente.post("/asistente/consultar", json={**cuerpo, "vacante_id": "inventada",
                                                         "pregunta": "¿Por qué?"}).status_code == 404
    servicio = obtener_servicio_recomendacion()
    ranking = cliente.post("/recomendaciones", json=perfil).json()
    top = {r["vacante_id"] for r in ranking["resultados"]}
    otra = next(v for v in servicio._vacantes.values() if v.vacante_id not in top)
    assert cliente.post("/asistente/consultar", json={**cuerpo, "vacante_id": otra.vacante_id,
                                                         "pregunta": "¿Por qué?"}).status_code == 422


def test_api_controla_salida_invalida_y_modelo_ausente(cliente, monkeypatch):
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "1")
    perfil = {"perfil_id": "perfil_api_003", "habilidades": ["Python"], "tipo_dato": "ficticio"}
    primera = cliente.post("/recomendaciones", json=perfil).json()["resultados"][0]
    cuerpo = {"perfil": perfil, "vacante_id": primera["vacante_id"],
              "version_vacante": primera["version_vacante"], "pregunta": "¿Por qué?"}

    class Invalido:
        modelo = "simulado"
        version_modelo = None

        def generar(self, mensajes, esquema):
            return "JSON inválido"

    app.dependency_overrides[obtener_servicio_asistente] = lambda: ServicioAsistente(
        obtener_servicio_recomendacion(), Invalido(),
    )
    assert cliente.post("/asistente/consultar", json=cuerpo).status_code == 502

    class Ausente(Invalido):
        def generar(self, mensajes, esquema):
            raise ModeloAsistenteNoDisponible("Modelo ausente.")

    app.dependency_overrides[obtener_servicio_asistente] = lambda: ServicioAsistente(
        obtener_servicio_recomendacion(), Ausente(),
    )
    assert cliente.post("/asistente/consultar", json=cuerpo).status_code == 503


def test_consulta_compatible_entrega_texto_no_verificado(cliente, monkeypatch):
    monkeypatch.setenv("CVERTEX_ASISTENTE_VALIDACION_ESTRICTA", "0")
    perfil = {"perfil_id": "perfil_api_flexible", "habilidades": ["Python"], "tipo_dato": "ficticio"}
    vacante = cliente.post("/recomendaciones", json=perfil).json()["resultados"][0]

    class Texto:
        modelo = "simulado"
        version_modelo = None
        llamadas = 0

        def generar(self, mensajes, esquema):
            self.llamadas += 1
            return "El perfil declara Java."

    proveedor = Texto()
    app.dependency_overrides[obtener_servicio_asistente] = lambda: ServicioAsistente(
        obtener_servicio_recomendacion(), proveedor)
    respuesta = cliente.post("/asistente/consultar", json={
        "perfil": perfil, "vacante_id": vacante["vacante_id"],
        "version_vacante": vacante["version_vacante"],
        "pregunta": "¿Qué tan compatible es mi perfil con esta oferta?"})
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["respuesta"] == "El perfil declara Java."
    assert respuesta.json()["evidencias"] == []
    assert respuesta.json()["intentos_inferencia"] == proveedor.llamadas == 1
