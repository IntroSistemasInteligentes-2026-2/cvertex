import json
from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("pydantic_settings")
pytest.importorskip("pypdf")
pytest.importorskip("python_multipart")

from fastapi.testclient import TestClient

from app.domain.recomendacion_dto import VacanteDTO
from app.service.recomendacion import servicio
from app.service.recomendacion.motor_semantico import MotorSemantico
from app.service.recomendacion.perfiles import AlmacenPerfiles
from app.domain.contratos_lote import VERSION_ESQUEMA, validar_rankings
from app.service.recomendacion.referencias_lote import validar_referencias_rankings
from app.service.recomendacion.semantico_lote import CONFIGURACION_E5
from main import app


def lote(*registros):
    return {"version_esquema": VERSION_ESQUEMA, "registros": list(registros)}


@pytest.fixture
def catalogo():
    base = {
        "habilidades_requeridas": ["Python"], "modalidad": "remoto", "tipo_dato": "ficticio",
        "ubicacion": None, "fuente_url": None, "fecha_consulta": "2026-01-01",
    }
    cercana = {
        **base, "vacante_id": "datos", "version_vacante": 3, "cargo": "Analista Python",
        "texto_vacante": "Análisis cercano con Python.", "experiencia_minima_meses": 12,
    }
    inicial = {
        **base, "vacante_id": "soporte", "version_vacante": 2, "cargo": "Soporte Python",
        "texto_vacante": "Soporte remoto con Python.", "experiencia_minima_meses": 0,
    }
    return [cercana, inicial, {**inicial, "version_vacante": 3, "experiencia_minima_meses": None}]


class CodificadorPrueba:
    configuracion = replace(CONFIGURACION_E5, dimension=2)

    def __init__(self):
        self.cargas = 0
        self.lotes = []

    def cargar(self):
        self.cargas += 1
        return self

    def codificar(self, textos):
        self.lotes.append(list(textos))
        return np.array([
            [1, 0] if texto.startswith("query: ") or "cercano" in texto else [0.6, 0.8]
            for texto in textos
        ], dtype=np.float32)


@pytest.fixture
def cliente(monkeypatch, catalogo):
    codificador = CodificadorPrueba()
    almacen = AlmacenPerfiles()
    instancia = servicio.ServicioRecomendacion(
        [VacanteDTO.model_validate(v) for v in catalogo], almacen, MotorSemantico(codificador.cargar),
    )
    monkeypatch.setitem(app.dependency_overrides, servicio.obtener_servicio_recomendacion, lambda: instancia)
    with TestClient(app) as http:
        yield http, codificador, almacen


def pedir_ranking(http, perfil, metodo=None):
    parametros = {} if metodo is None else {"metodo": metodo}
    respuesta = http.post("/recomendaciones", params=parametros, json=perfil)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def perfil_ref(ranking):
    return {k: ranking[k] for k in ("perfil_id", "version_perfil")}


def vacante_ref(registro):
    return registro["vacante_id"], registro["version_vacante"]


def similitudes(ranking):
    return {vacante_ref(r): r["puntaje_similitud"] for r in ranking["resultados"]}


def estado_experiencia(resultado):
    return next(c for c in resultado["comprobaciones_requisitos"] if c["requisito"] == "experiencia_minima_meses")


def test_tres_metodos_comparten_perfil_y_candidatas_versionadas(cliente, catalogo):
    http, codificador, almacen = cliente
    perfil = {"habilidades": ["Python"], "tipo_dato": "ficticio", "experiencia_meses": 0}
    tfidf = pedir_ranking(http, perfil)
    assert tfidf["metodo"] == "tfidf"
    assert codificador.cargas == 0 and codificador.lotes == []
    perfil.update(perfil_ref(tfidf))

    base = pedir_ranking(http, perfil, "embeddings")
    requisitos = pedir_ranking(http, perfil, "embeddings_con_requisitos")
    assert base["metodo"] == "embeddings" and requisitos["metodo"] == "embeddings_con_requisitos"
    assert base["version_modelo"] == requisitos["version_modelo"] == CONFIGURACION_E5.version_modelo
    assert requisitos["version_politica"] == "requisitos_v1"
    assert codificador.cargas == 1
    passages, consultas = codificador.lotes
    assert len(passages) == len(catalogo)
    assert all(texto.startswith("passage: ") for texto in passages)
    assert consultas == ["query: Python"]

    rankings = [tfidf, base, requisitos]
    validar_rankings(lote(*rankings))
    candidatas = [{"vacante_id": v["vacante_id"], "version_vacante": v["version_vacante"]} for v in catalogo]
    solicitudes = []
    for ranking in rankings:
        assert perfil_ref(ranking) == perfil_ref(tfidf)
        assert ranking["vacantes_candidatas"] == candidatas
        assert [r["posicion"] for r in ranking["resultados"]] == [1, 2, 3]
        assert set(similitudes(ranking)) == set(map(vacante_ref, catalogo))
        solicitudes.append({
            **perfil_ref(tfidf), "solicitud_id": ranking["solicitud_id"], "metodo": ranking["metodo"],
            "vacantes_candidatas": candidatas, "limite": 5, "aplicar_filtros_excluyentes": False,
        })
    validar_referencias_rankings(rankings, solicitudes)
    assert similitudes(base) == similitudes(requisitos)
    assert list(similitudes(base)) == [("datos", 3), ("soporte", 2), ("soporte", 3)]
    assert list(similitudes(requisitos)) == [("soporte", 2), ("soporte", 3), ("datos", 3)]
    assert estado_experiencia(base["resultados"][0])["estado"] == "no_cumple"
    assert estado_experiencia(requisitos["resultados"][0])["estado"] == "cumple"

    desconocida = pedir_ranking(http, {**perfil, "experiencia_meses": None}, "embeddings_con_requisitos")
    assert desconocida["perfil_id"] == perfil["perfil_id"]
    assert desconocida["version_perfil"] == perfil["version_perfil"] + 1
    assert list(similitudes(desconocida)) == list(similitudes(base))
    assert similitudes(desconocida) == similitudes(base)
    assert estado_experiencia(desconocida["resultados"][0]) == {
        "requisito": "experiencia_minima_meses", "estado": "sin_evidencia", "valor_perfil": None, "valor_requerido": 12,
    }
    assert almacen.obtener(perfil["perfil_id"], perfil["version_perfil"]).perfil.experiencia_meses == 0
    assert codificador.lotes == [passages, consultas, consultas]


def test_recarga_con_texto_y_version_distintos_en_la_misma_ruta(tmp_path, monkeypatch, catalogo):
    ruta = tmp_path / "vacantes.json"
    ruta.write_text(json.dumps(lote(*catalogo)), encoding="utf-8")
    codificador = CodificadorPrueba()
    monkeypatch.setattr(servicio.settings, "catalogo_vacantes", ruta)
    monkeypatch.setattr(servicio, "_motor_semantico", MotorSemantico(codificador.cargar))
    monkeypatch.setattr(servicio, "_perfiles", AlmacenPerfiles())
    monkeypatch.setattr(servicio, "_catalogo_activo", None)

    with TestClient(app) as http:
        perfil = {"habilidades": ["Python"], "tipo_dato": "ficticio"}
        primero = pedir_ranking(http, perfil, "embeddings")
        perfil.update(perfil_ref(primero))
        ruta.write_text(json.dumps(lote(*catalogo), indent=2), encoding="utf-8")
        igual = pedir_ranking(http, perfil, "embeddings_con_requisitos")
        assert similitudes(primero) == similitudes(igual)
        assert len(codificador.lotes) == 2

        catalogo[0]["texto_vacante"] = "Atención remota."
        ruta.write_text(json.dumps(lote(*catalogo)), encoding="utf-8")
        nuevo = pedir_ranking(http, perfil, "embeddings")
        assert nuevo["vacantes_candidatas"] == primero["vacantes_candidatas"]
        assert similitudes(nuevo)[("datos", 3)] < similitudes(primero)[("datos", 3)]
        assert any("Atención remota" in texto for texto in codificador.lotes[2])

        catalogo[0]["version_vacante"] = 4
        ruta.write_text(json.dumps(lote(*catalogo)), encoding="utf-8")
        versionado = pedir_ranking(http, perfil, "embeddings")
        assert ("datos", 4) in similitudes(versionado) and ("datos", 3) not in similitudes(versionado)
        assert versionado["vacantes_candidatas"] == pedir_ranking(http, perfil)["vacantes_candidatas"]
        assert perfil_ref(versionado) == perfil_ref(primero)
    assert codificador.cargas == 1
    assert len(codificador.lotes) == 6


def test_e5_indisponible_devuelve_503_y_tfidf_sigue_disponible(monkeypatch, catalogo):
    def cargar():
        raise OSError("Ruta privada del modelo")

    instancia = servicio.ServicioRecomendacion(
        [VacanteDTO.model_validate(v) for v in catalogo], motor_semantico=MotorSemantico(cargar),
    )
    monkeypatch.setitem(app.dependency_overrides, servicio.obtener_servicio_recomendacion, lambda: instancia)
    perfil = {"habilidades": ["Python"], "tipo_dato": "ficticio"}
    with TestClient(app) as http:
        for metodo in ("embeddings", "embeddings_con_requisitos"):
            respuesta = http.post("/recomendaciones", params={"metodo": metodo}, json=perfil)
            assert respuesta.status_code == 503
            assert respuesta.json() == {
                "detail": "E5 no está disponible. Revisa las dependencias semánticas y la caché local del modelo.",
            }
        assert pedir_ranking(http, perfil)["metodo"] == "tfidf"
        invalido = http.post("/recomendaciones", params={"metodo": "sin_definir"}, json=perfil)
        assert invalido.status_code == 422
