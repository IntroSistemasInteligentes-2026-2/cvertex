import json
from datetime import UTC, datetime
from math import log
from pathlib import Path
from shutil import copyfile

import pytest
from scipy.sparse import coo_matrix, csc_matrix, csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer

from app.service.recomendacion import cargar_entradas_recomendacion
from app.service.recomendacion.contratos import ErrorValidacion, leer_json, validar_rankings
from app.service.recomendacion.referencias import validar_referencias_rankings
from app.service.recomendacion.tfidf import (
    CONFIGURACION_TFIDF,
    RecomendadorTfidf,
    exportar_rankings_tfidf,
    texto_para_perfil,
    texto_para_vacante,
)

RAIZ = Path(__file__).resolve().parents[1] / "back-end"
DATOS = Path("datos/sinteticos/recomendadores")
NOTEBOOK = Path("notebooks_recomendacion/03_recomendador_tfidf.ipynb")


@pytest.fixture
def entradas():
    return cargar_entradas_recomendacion(RAIZ / DATOS)


def referencia(vacante):
    return {"vacante_id": vacante["vacante_id"], "version_vacante": vacante["version_vacante"]}


def solicitud_para(base, vacantes, limite=5):
    return {**base, "vacantes_candidatas": [referencia(vacante) for vacante in vacantes], "limite": limite}


def sin_metadatos(rankings):
    return [
        {clave: valor for clave, valor in ranking.items() if clave not in {"ejecucion_id", "fecha_ejecucion"}}
        for ranking in rankings
    ]


def test_tokenizacion_tecnica_y_tildes():
    analizar = TfidfVectorizer(**CONFIGURACION_TFIDF).build_analyzer()
    consulta = texto_para_perfil({"texto_perfil": "  C# C++ .NET Node.js Java JavaScript \n programacio\u0301n  "})
    documento = texto_para_vacante({"cargo": "ANÁLISIS", "texto_vacante": " \t  de  datos "})
    assert consulta == "C# C++ .NET Node.js Java JavaScript programación"
    assert analizar(consulta) == ["c#", "c++", ".net", "node.js", "java", "javascript", "programación"]
    assert analizar(documento) == ["análisis", "de", "datos"]


def test_coseno_y_orden_descendente(entradas):
    perfiles, vacantes, solicitudes = entradas
    perfil = {**perfiles[0], "texto_perfil": "Python SQL"}
    documentos = [
        {**v, "cargo": cargo, "texto_vacante": texto}
        for v, (cargo, texto) in zip(vacantes[:3], [("Python", "SQL"), ("Python", "Git"), ("Java", "JavaScript")], strict=True)
    ]
    solicitud = solicitud_para(solicitudes[0], documentos[::-1])
    ranking = RecomendadorTfidf(documentos).recomendar(perfil, solicitud)
    assert [r["vacante_id"] for r in ranking["resultados"]] == [v["vacante_id"] for v in documentos]
    idf_python = 1 + log(4 / 3)
    idf_termino_raro = 1 + log(4 / 2)
    parcial = idf_python**2 / (idf_python**2 + idf_termino_raro**2)
    assert [r["puntaje_similitud"] for r in ranking["resultados"]] == pytest.approx([1.0, parcial, 0.0])


def test_desempate_por_id_y_version_antes_del_limite(entradas):
    perfiles, vacantes, solicitudes = entradas
    perfil = {**perfiles[0], "texto_perfil": "Python datos"}
    primero = {**vacantes[0], "cargo": "Python", "texto_vacante": "datos"}
    segunda_version = {**primero, "version_vacante": 2}
    otra_vacante = {**primero, "vacante_id": "vacante_sint_002"}
    candidatas = [otra_vacante, segunda_version, primero]
    solicitud = solicitud_para(solicitudes[0], candidatas, limite=2)
    ranking = RecomendadorTfidf(candidatas).recomendar(perfil, solicitud)
    assert ranking["vacantes_candidatas"] == solicitud["vacantes_candidatas"]
    assert len(ranking["resultados"]) == 2
    assert [(r["vacante_id"], r["version_vacante"], r["posicion"]) for r in ranking["resultados"]] == [
        ("vacante_sint_001", 1, 1),
        ("vacante_sint_001", 2, 2),
    ]
    assert ranking["resultados"][0]["puntaje_similitud"] > 0


def test_el_redondeo_para_visualizar_no_rompe_el_orden(entradas, monkeypatch):
    perfiles, vacantes, solicitudes = entradas
    modelo = RecomendadorTfidf(vacantes[:2])
    monkeypatch.setattr(modelo, "_similitudes", lambda perfil, filas: {0: 0.123456781, 1: 0.123456782})
    solicitud = solicitud_para(solicitudes[0], vacantes[:2], limite=1)
    resultado = modelo.recomendar(perfiles[0], solicitud)["resultados"][0]
    assert resultado["vacante_id"] == vacantes[1]["vacante_id"]
    assert resultado["puntaje_similitud"] == 0.123456782


@pytest.mark.parametrize("catalogo_vacio", [False, True])
def test_candidatas_vacias(entradas, catalogo_vacio):
    perfiles, vacantes, solicitudes = entradas
    modelo = RecomendadorTfidf([] if catalogo_vacio else vacantes)
    ranking = modelo.recomendar(perfiles[0], solicitud_para(solicitudes[0], []))
    assert ranking["vacantes_candidatas"] == ranking["resultados"] == []


def test_consulta_sin_terminos_ordenada_sin_umbral(entradas):
    perfiles, vacantes, solicitudes = entradas
    perfil = {**perfiles[0], "texto_perfil": "terminoexclusivodelperfil"}
    solicitud = solicitud_para(solicitudes[0], vacantes[:2][::-1])
    ranking = RecomendadorTfidf(vacantes).recomendar(perfil, solicitud)
    assert [(r["vacante_id"], r["puntaje_similitud"]) for r in ranking["resultados"]] == [
        (v["vacante_id"], 0.0) for v in vacantes[:2]
    ]


def test_catalogo_sin_terminos_explica_el_error(entradas):
    _, vacantes, _ = entradas
    with pytest.raises(ErrorValidacion) as error:
        RecomendadorTfidf([{**vacantes[0], "cargo": "?", "texto_vacante": "!"}])
    assert error.value.codigo == "vocabulario_vacio"


def test_un_ajuste_completo_y_calculo_disperso(entradas, monkeypatch):
    perfiles, vacantes, solicitudes = entradas
    documentos_por_ajuste = []
    ajustar = TfidfVectorizer.fit_transform

    def registrar_ajuste(vectorizador, documentos):
        documentos = list(documentos)
        documentos_por_ajuste.append(documentos)
        return ajustar(vectorizador, documentos)

    def conversion_densa(*args, **kwargs):
        pytest.fail("El ranking debe conservar el cálculo disperso")

    monkeypatch.setattr(TfidfVectorizer, "fit_transform", registrar_ajuste)
    modelo = RecomendadorTfidf(vacantes)
    for clase in (csr_matrix, csc_matrix, coo_matrix):
        monkeypatch.setattr(clase, "toarray", conversion_densa)
        monkeypatch.setattr(clase, "todense", conversion_densa)
    assert len(modelo.generar_rankings(perfiles, solicitudes)) == 5
    assert len(modelo.generar_rankings(perfiles, solicitudes)) == 5
    assert documentos_por_ajuste == [[texto_para_vacante(v) for v in vacantes]]


def test_referencias_y_perfil_versionado(entradas):
    perfiles, vacantes, solicitudes = entradas
    perfil_v2 = {**perfiles[0], "version_perfil": 2, "texto_perfil": "terminoexclusivodelperfil"}
    solicitud_v2 = {**solicitud_para(solicitudes[0], vacantes[:1]), "version_perfil": 2}
    modelo = RecomendadorTfidf(vacantes)
    ranking = modelo.generar_rankings([perfiles[0], perfil_v2], [solicitud_v2])[0]
    assert ranking["version_perfil"] == 2
    assert ranking["resultados"][0]["puntaje_similitud"] == 0
    with pytest.raises(ErrorValidacion, match="perfil") as error:
        modelo.generar_rankings([perfiles[0]], [solicitud_v2])
    assert error.value.codigo == "referencia_inexistente"

    vacante_inexistente = {**vacantes[0], "version_vacante": 2}
    solicitud_invalida = solicitud_para(solicitudes[0], [vacante_inexistente])
    with pytest.raises(ErrorValidacion, match="vacante.*2") as error:
        modelo.recomendar(perfiles[0], solicitud_invalida)
    assert error.value.codigo == "referencia_inexistente"


def test_filtros_excluyentes_producen_error_explicito(entradas):
    perfiles, vacantes, solicitudes = entradas
    solicitud = {**solicitudes[0], "aplicar_filtros_excluyentes": True}
    with pytest.raises(ErrorValidacion) as error:
        RecomendadorTfidf(vacantes).recomendar(perfiles[0], solicitud)
    assert error.value.codigo == "filtros_no_soportados"


def test_comprobaciones_no_cambian_el_ranking(entradas):
    perfiles, vacantes, solicitudes = entradas
    perfil = {**perfiles[0], "texto_perfil": "Python SQL"}
    candidata = {**vacantes[0], "cargo": "Python", "texto_vacante": "SQL", "experiencia_minima_meses": 48}
    alternativa = {**vacantes[1], "cargo": "Excel", "texto_vacante": "Excel", "experiencia_minima_meses": 0}
    solicitud = solicitud_para(solicitudes[0], [alternativa, candidata])
    primera, segunda = RecomendadorTfidf([candidata, alternativa]).recomendar(perfil, solicitud)["resultados"]
    assert primera["vacante_id"] == candidata["vacante_id"]
    assert primera["puntaje_similitud"] > segunda["puntaje_similitud"]
    assert primera["comprobaciones_requisitos"][-1]["estado"] == "no_cumple"
    assert segunda["comprobaciones_requisitos"][-1]["estado"] == "cumple"


def test_reproducibilidad_y_exportacion(entradas, tmp_path):
    perfiles, vacantes, solicitudes = entradas
    fecha = datetime(2026, 11, 1, tzinfo=UTC)
    rankings = RecomendadorTfidf(vacantes).generar_rankings(perfiles, solicitudes, fecha_ejecucion=fecha)
    repetidos = RecomendadorTfidf(vacantes[::-1]).generar_rankings(perfiles, solicitudes, fecha_ejecucion=fecha)
    assert sin_metadatos(rankings) == sin_metadatos(repetidos)
    assert len(rankings) == 5
    assert all(r["version_modelo"] == "tfidf_v1" and r["version_politica"] == "requisitos_v1" for r in rankings)
    assert all(r["fecha_ejecucion"] == fecha.isoformat() for r in rankings)
    assert len({r["ejecucion_id"] for r in rankings + repetidos}) == 10

    salida = exportar_rankings_tfidf(tmp_path / "salidas" / "rankings_tfidf.json", rankings, solicitudes)
    registros = validar_rankings(leer_json(salida))
    validar_referencias_rankings(registros, solicitudes)
    assert registros == rankings
    with pytest.raises(ErrorValidacion, match="solicitud_id"):
        exportar_rankings_tfidf(salida, [{**rankings[0], "solicitud_id": "ausente"}], solicitudes)
    assert validar_rankings(leer_json(salida)) == rankings


def test_notebook_exporta_los_mismos_resultados_del_paquete(entradas, tmp_path, monkeypatch):
    datos = tmp_path / DATOS
    datos.mkdir(parents=True)
    for nombre in ("perfiles.json", "vacantes.json", "solicitudes_recomendacion.json"):
        copyfile(RAIZ / DATOS / nombre, datos / nombre)
    directorio_notebooks = tmp_path / "notebooks"
    directorio_notebooks.mkdir()
    monkeypatch.chdir(directorio_notebooks)
    notebook = json.loads((RAIZ / NOTEBOOK).read_text(encoding="utf-8"))
    espacio = {"__name__": "__main__"}
    for celda in notebook["cells"]:
        if celda["cell_type"] == "code":
            fuente = "".join(celda["source"])
            exec(compile(fuente, f"{NOTEBOOK}:{celda['id']}", "exec"), espacio)

    perfiles, vacantes, solicitudes = entradas
    directo = RecomendadorTfidf(vacantes).generar_rankings(perfiles, solicitudes)
    exportado = validar_rankings(leer_json(tmp_path / "salidas" / "rankings_tfidf.json"))
    validar_referencias_rankings(exportado, solicitudes)
    assert sin_metadatos(exportado) == sin_metadatos(directo)
