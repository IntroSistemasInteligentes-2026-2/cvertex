import json
import sys
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("pydantic_settings")
pytest.importorskip("pypdf")
pytest.importorskip("python_multipart")

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.domain.perfil_dto import PerfilDTO
from app.domain.recomendacion_dto import VacanteDTO
from app.exceptions.recomendacion import PerfilNoRecomendable
from app.service import str_cv_a_perfil as extractor_cv
from app.service.recomendacion.perfiles import AlmacenPerfiles, componer_texto_perfil
from app.service.recomendacion.servicio import ServicioRecomendacion, obtener_servicio_recomendacion
from app.domain.contratos_lote import (
    VERSION_ESQUEMA, validar_documentos_entrada, validar_perfiles, validar_rankings, validar_vacantes, leer_json,
)
from app.service.recomendacion.referencias_lote import validar_origen_perfiles, validar_referencias_rankings
from app.service.recomendacion.semantico_lote import CONFIGURACION_E5, RecomendadorSemantico
from app.service.recomendacion.tfidf_lote import RecomendadorTfidf
from main import app


DATOS = Path(__file__).resolve().parents[1] / "datos" / "sinteticos" / "recomendadores"


def lote(*registros):
    return {"version_esquema": VERSION_ESQUEMA, "registros": list(registros)}


@pytest.fixture
def catalogo():
    return validar_vacantes(leer_json(DATOS / "vacantes.json"))


@pytest.fixture
def cliente(catalogo):
    almacen = AlmacenPerfiles()
    servicio = ServicioRecomendacion([VacanteDTO.model_validate(v) for v in catalogo], almacen)
    app.dependency_overrides[obtener_servicio_recomendacion] = lambda: servicio
    try:
        with TestClient(app) as prueba:
            yield prueba, almacen
    finally:
        app.dependency_overrides.pop(obtener_servicio_recomendacion, None)


def test_texto_estable_con_unicode_y_tecnologias_distintas():
    texto = componer_texto_perfil(
        "  Ana\u0301lisis   de datos ", [" Java ", "java", "JavaScript", "C++", " Nu\u0301cleo ", "Núcleo"],
        "  Trabajo\ncon datos ",
    )
    assert texto == "Análisis de datos\nJava, JavaScript, C++, Núcleo\nTrabajo con datos"
    assert componer_texto_perfil(None, ["Python"]) == "Python"


@pytest.mark.parametrize("habilidades", [[], ["  ", "..."]])
def test_descripcion_y_cargo_no_sustituyen_una_habilidad(habilidades):
    with pytest.raises(PerfilNoRecomendable, match="habilidad útil"):
        componer_texto_perfil("Analista", habilidades, "Descripción de prueba")


def test_manual_http_con_origen_resoluble_sin_invocar_extraccion(cliente):
    http, almacen = cliente
    with (
        patch("app.service.str_cv_a_perfil._extraer_habilidades", side_effect=AssertionError("Jobicy invocado")),
        patch("urllib.request.urlopen", side_effect=AssertionError("Conexión externa")),
    ):
        respuesta = http.post("/recomendaciones", json={"habilidades": ["Python"], "tipo_dato": "ficticio"})
    assert respuesta.status_code == 200
    ranking = respuesta.json()
    assert ranking["metodo"] == "tfidf"
    assert len(ranking["resultados"]) == 5
    assert ranking["version_perfil"] == 1
    validar_rankings(lote(ranking))
    guardado = almacen.obtener(ranking["perfil_id"], ranking["version_perfil"])
    perfil = guardado.perfil.model_dump(mode="json")
    documento = guardado.documento.model_dump(mode="json")
    validar_origen_perfiles(validar_perfiles(lote(perfil)), validar_documentos_entrada(lote(documento)))
    assert perfil["texto_perfil"] == "Python" and perfil["experiencia_meses"] is None
    assert documento["origen"] == "texto" and documento["archivo_uri"] is None
    declaracion = json.loads(documento["texto_entrada"])
    assert declaracion["habilidades"] == ["Python"]
    assert declaracion["descripcion_profesional"] is None


@pytest.mark.parametrize("meses", [None, 0, 18])
def test_experiencia_estructurada_sin_inyectar_meses_en_el_texto(cliente, meses):
    http, almacen = cliente
    respuesta = http.post("/recomendaciones", json={
        "habilidades": ["Python"], "cargo_objetivo": "Analista", "experiencia_meses": meses, "tipo_dato": "ficticio",
    })
    assert respuesta.status_code == 200
    r = respuesta.json()
    p = almacen.obtener(r["perfil_id"], r["version_perfil"]).perfil
    assert p.experiencia_meses == meses
    assert p.texto_perfil == "Analista\nPython"


@pytest.mark.parametrize(
    "cambios",
    [{"tipo_dato": None}, {"tipo_dato": "dataset"}, {"experiencia_meses": True}, {"experiencia_meses": -1},
     {"experiencia_meses": "2"}, {"descripcion_profesional": "x" * 501}, {"habilidades": [" "]}],
)
def test_http_rechaza_datos_invalidos_sin_inventar_clasificacion(cliente, cambios):
    http, _ = cliente
    respuesta = http.post("/recomendaciones", json={
        "habilidades": ["Python"], "tipo_dato": "ficticio", **cambios,
    })
    assert respuesta.status_code == 422


def test_edicion_versionada_y_reenvio_identico(cliente):
    http, almacen = cliente
    inicial = {"habilidades": ["Python"], "tipo_dato": "ficticio"}
    primero = http.post("/recomendaciones", json={**inicial, "perfil_id": "id-de-borrador"}).json()
    perfil_id = primero["perfil_id"]
    assert perfil_id != "id-de-borrador"
    ref = {"perfil_id": perfil_id, "version_perfil": 1}
    igual = http.post("/recomendaciones", json={**inicial, **ref, "habilidades": [" Python ", "python"]})
    assert igual.status_code == 200
    assert igual.json()["version_perfil"] == 1
    cambio = {**inicial, **ref, "descripcion_profesional": "Preparo reportes."}
    segundo = http.post("/recomendaciones", json=cambio)
    assert segundo.status_code == 200
    r = segundo.json()
    assert (r["perfil_id"], r["version_perfil"]) == (perfil_id, 2)
    assert http.post("/recomendaciones", json=cambio).json()["version_perfil"] == 2
    conflicto = http.post("/recomendaciones", json={**cambio, "habilidades": ["Java"]})
    assert conflicto.status_code == 409
    v1 = almacen.obtener(perfil_id, 1)
    v2 = almacen.obtener(r["perfil_id"], r["version_perfil"])
    assert v1.perfil.texto_perfil == "Python"
    assert v2.perfil.texto_perfil == "Python\nPreparo reportes."
    assert v1.documento.documento_id != v2.documento.documento_id
    assert v2.perfil.documento_id == v2.documento.documento_id
    v2.perfil.habilidades.append("Cambio externo")
    assert almacen.obtener(perfil_id, 2).perfil.habilidades == ["Python"]
    reinicio = http.post("/recomendaciones", json={**inicial, "perfil_id": "perfil_ausente", "version_perfil": 1})
    assert reinicio.status_code == 404


class CodificadorPrueba:
    configuracion = replace(CONFIGURACION_E5, dimension=2)

    def __init__(self) -> None:
        self.lotes = []

    def codificar(self, textos):
        self.lotes.append(list(textos))
        return np.array([[1.0, 0.2 * (i + 1)] for i, _ in enumerate(textos)], dtype=np.float32)


def test_mismo_perfil_en_tfidf_y_ambas_variantes_e5(catalogo):
    vacantes = catalogo[:5]
    almacen = AlmacenPerfiles()
    perfil = almacen.guardar(PerfilDTO(
        habilidades=["Python", "Java", "JavaScript"], cargo_objetivo="Analista de datos",
        descripcion_profesional="Preparo reportes.", experiencia_meses=None, tipo_dato="ficticio",
    )).model_dump(mode="json")
    candidatas = [{"vacante_id": v["vacante_id"], "version_vacante": v["version_vacante"]} for v in vacantes]
    solicitudes = [
        {
            "solicitud_id": f"prueba_{metodo}", "perfil_id": perfil["perfil_id"], "version_perfil": perfil["version_perfil"],
            "vacantes_candidatas": candidatas, "metodo": metodo, "limite": 5, "aplicar_filtros_excluyentes": False,
        }
        for metodo in ("tfidf", "embeddings", "embeddings_con_requisitos")
    ]
    codificador = CodificadorPrueba()
    semantico = RecomendadorSemantico(vacantes, codificador)
    rankings = RecomendadorTfidf(vacantes).generar_rankings([perfil], solicitudes)
    rankings.extend(semantico.generar_rankings([perfil], solicitudes))
    assert [r["metodo"] for r in rankings] == ["tfidf", "embeddings", "embeddings_con_requisitos"]
    assert all(len(r["resultados"]) == 5 for r in rankings)
    validar_rankings(lote(*rankings))
    validar_referencias_rankings(rankings, solicitudes)
    assert len(codificador.lotes) == 2
    assert codificador.lotes[-1] == ["query: Analista de datos Python, Java, JavaScript Preparo reportes."]
    similitudes = [
        {r["vacante_id"]: r["puntaje_similitud"] for r in ranking["resultados"]} for ranking in rankings[1:]
    ]
    assert similitudes[0] == similitudes[1]
    assert any(c["estado"] == "sin_evidencia" for r in rankings[2]["resultados"] for c in r["comprobaciones_requisitos"])


def pdf_sintetico() -> bytes:
    writer = PdfWriter()
    pagina = writer.add_blank_page(width=612, height=792)
    pagina[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }),
        }),
    })
    capa = DecodedStreamObject()
    capa.set_data(
        b"BT /F1 12 Tf 72 720 Td 18 TL (Target position: Data Analyst) Tj T*"
        b" (Skills: Python, SQL) Tj T*"
        b" (Experience: May 2019 to Oct 2019. Built Python APIs.) Tj ET"
    )
    pagina.replace_contents(capa)
    salida = BytesIO()
    writer.write(salida)
    return salida.getvalue()


def test_se_conserva_extraccion_y_se_recomienda_con_habilidades_corregidas(cliente):
    http, almacen = cliente
    assert http.get("/helloworld").status_code == 200
    assert http.post("/skills", files={"file": ("invalido.pdf", b"invalido", "application/pdf")}).status_code == 422
    with patch("app.service.str_cv_a_perfil._extraer_habilidades", return_value=["Python", "SQL"]) as extraer:
        r = http.post("/skills", files={"file": ("prueba.pdf", pdf_sintetico(), "application/pdf")})
    assert r.status_code == 200
    assert extraer.call_count == 1
    borrador = r.json()
    assert borrador["habilidades"] == ["Python", "SQL"]
    assert borrador["experiencia_meses"] == 5
    assert borrador["tipo_dato"] is None and borrador["version_perfil"] is None
    confirmado = {**borrador, "habilidades": ["Python"], "descripcion_profesional": "Proceso datos.", "tipo_dato": "ficticio"}
    r = http.post("/recomendaciones", json=confirmado)
    assert r.status_code == 200
    ranking = r.json()
    guardado = almacen.obtener(ranking["perfil_id"], ranking["version_perfil"])
    assert guardado.perfil.habilidades == ["Python"]
    assert guardado.perfil.texto_perfil == "Data Analyst\nPython\nProceso datos."
    assert guardado.documento.origen == "texto"


@pytest.mark.parametrize(("fallo", "codigo"), [
    (None, "jobicy_no_configurado"),
    (ModuleNotFoundError("artefacto ficticio", name="decoder"), "jobicy_no_configurado"),
    (ModuleNotFoundError("ruta interna ficticia", name="onnxruntime"), "jobicy_dependencias_ausentes"),
    (RuntimeError("ruta interna ficticia"), "jobicy_carga_fallida"),
])
def test_skills_distingue_configuracion_dependencias_y_carga(cliente, tmp_path, monkeypatch, fallo, codigo):
    http, _ = cliente
    ruta = tmp_path / "jobicy"
    monkeypatch.setattr(extractor_cv.settings, "jobicy_model_dir", ruta)
    if fallo is not None:
        ruta.mkdir()
        (ruta / "skills_extractor.py").write_text("# Doble de prueba", encoding="utf-8")

        def cargar(**_):
            raise fallo

        monkeypatch.setitem(sys.modules, "skills_extractor", SimpleNamespace(SkillExtractor=cargar))

    respuesta = http.post("/skills", files={"file": ("prueba.pdf", pdf_sintetico(), "application/pdf")})

    assert respuesta.status_code == 503
    assert respuesta.headers["x-cvertex-error-code"] == codigo
    assert set(respuesta.json()) == {"detail"}
    assert "ficticia" not in respuesta.json()["detail"]
    assert "readme.txt" not in respuesta.json()["detail"]


@pytest.mark.parametrize(("tipo_fallo", "estado"), [(ValueError, 422), (RuntimeError, 503)])
def test_skills_distingue_fallo_de_procesamiento_y_conserva_estado(cliente, monkeypatch, tipo_fallo, estado):
    http, _ = cliente

    def extraer(*_, **__):
        raise tipo_fallo("contenido privado ficticio")

    monkeypatch.setattr(extractor_cv, "_cargar_extractor", lambda *_: SimpleNamespace(extract=extraer))
    respuesta = http.post("/skills", files={"file": ("prueba.pdf", pdf_sintetico(), "application/pdf")})

    assert respuesta.status_code == estado
    assert respuesta.headers["x-cvertex-error-code"] == "jobicy_procesamiento_fallido"
    assert set(respuesta.json()) == {"detail"}
    assert "contenido privado" not in respuesta.json()["detail"]
