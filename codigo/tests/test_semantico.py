from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from app.service.recomendacion import cargar_entradas_recomendacion
from app.service.recomendacion.contratos import ErrorValidacion, leer_json, validar_rankings
from app.service.recomendacion.referencias import validar_referencias_rankings
from app.service.recomendacion.semantico import (
    CONFIGURACION_E5,
    RecomendadorSemantico,
    exportar_rankings_semanticos,
    huella_catalogo,
    preparar_consulta,
    preparar_documento,
)


class CodificadorSimulado:
    def __init__(self, vectores=None, config=None):
        self.configuracion = config if config is not None else replace(CONFIGURACION_E5, dimension=2)
        self.vectores = vectores if vectores is not None else {}
        self.llamadas = []

    def codificar(self, textos):
        self.llamadas.append(list(textos))
        return np.asarray([self.vectores.get(texto, [2, 0]) for texto in textos], dtype=np.float32)


@pytest.fixture
def entradas():
    raiz = Path(__file__).resolve().parents[1]
    return cargar_entradas_recomendacion(raiz / "datos/sinteticos/recomendadores")


def dos_solicitudes(perfil, vacantes, limite=5):
    return [
        {
            "solicitud_id": f"prueba_{metodo}",
            "perfil_id": perfil["perfil_id"],
            "version_perfil": perfil["version_perfil"],
            "metodo": metodo,
            "limite": limite,
            "aplicar_filtros_excluyentes": False,
            "vacantes_candidatas": [
                {"vacante_id": v["vacante_id"], "version_vacante": v["version_vacante"]} for v in vacantes
            ],
        }
        for metodo in ("embeddings", "embeddings_con_requisitos")
    ]


def identidad(ranking):
    return [(r["vacante_id"], r["version_vacante"]) for r in ranking["resultados"]]


def puntajes(ranking):
    return {(r["vacante_id"], r["version_vacante"]): r["puntaje_similitud"] for r in ranking["resultados"]}


def test_textos_y_prefijos_conservan_tildes_y_grafia():
    perfil = {"texto_perfil": "   Programacio\u0301n  Java\n", "habilidades": ["git"], "experiencia_meses": 12}
    vacante = {"cargo": " Desarrollo C# ", "texto_vacante": "  .NET y Node.js ", "habilidades_requeridas": ["git"]}
    assert preparar_consulta(perfil) == "query: Programación Java"
    assert preparar_documento(vacante) == "passage: Desarrollo C# .NET y Node.js"


def test_coseno_normalizado_y_sin_umbral(entradas):
    perfiles, vacantes, _ = entradas
    vacantes = vacantes[:3]
    vectores = {
        preparar_documento(vacantes[0]): [-3, 0],
        preparar_documento(vacantes[1]): [2, 2],
        preparar_documento(vacantes[2]): [5, 0],
    }
    modelo = RecomendadorSemantico(vacantes, CodificadorSimulado(vectores))
    puro, _ = modelo.generar_rankings(perfiles, dos_solicitudes(perfiles[0], vacantes))
    assert identidad(puro) == [(vacantes[i]["vacante_id"], 1) for i in (2, 1, 0)]
    assert [r["puntaje_similitud"] for r in puro["resultados"]] == pytest.approx([1, 2**-0.5, -1])


@pytest.mark.parametrize(
    ("vector", "codigo"), [
        ([1], "forma_embedding_invalida"),
        ([1, 2, 3], "forma_embedding_invalida"),
        ([float("nan"), 1], "embedding_invalido"),
        ([float("inf"), 0], "embedding_invalido"),
        ([0, 0], "norma_embedding_invalida"),
    ],
)
def test_valida_formas_y_numeros_antes_del_ranking(entradas, vector, codigo):
    _, vacantes, _ = entradas
    codificador = CodificadorSimulado({preparar_documento(vacantes[0]): vector})
    with pytest.raises(ErrorValidacion) as error:
        RecomendadorSemantico(vacantes[:1], codificador)
    assert error.value.codigo == codigo


def test_catalogo_y_perfiles_se_codifican_una_vez_para_ambos_metodos(entradas):
    perfiles, vacantes, solicitudes = entradas
    codificador = CodificadorSimulado()
    modelo = RecomendadorSemantico(vacantes[::-1], codificador)
    primeros = modelo.generar_rankings(perfiles, solicitudes)
    repetidos = modelo.generar_rankings(perfiles, solicitudes)
    assert len(primeros) == len(repetidos) == 10
    assert [r["resultados"] for r in primeros] == [r["resultados"] for r in repetidos]
    assert codificador.llamadas == [
        [preparar_documento(v) for v in vacantes],
        *([preparar_consulta(p)] for p in perfiles),
    ]


def test_cache_identifica_contenido_revision_y_configuracion(entradas):
    _, vacantes, _ = entradas
    cache = {}
    codificador = CodificadorSimulado()
    primero = RecomendadorSemantico(vacantes, codificador, cache=cache)
    repetido = RecomendadorSemantico(vacantes[::-1], codificador, cache=cache)
    assert primero.huella == repetido.huella == huella_catalogo(vacantes)
    assert len(cache) == len(codificador.llamadas) == 1

    cambio = {**vacantes[0], "texto_vacante": "Otro texto."}
    diferente = RecomendadorSemantico([cambio, *vacantes[1:]], codificador, cache=cache)
    assert diferente.huella != primero.huella
    assert len(cache) == len(codificador.llamadas) == 2

    for config in (
        replace(codificador.configuracion, revision="revision_distinta"),
        replace(codificador.configuracion, lote=4),
    ):
        otro = CodificadorSimulado(config=config)
        RecomendadorSemantico(vacantes, otro, cache=cache)
        assert len(otro.llamadas) == 1
    assert len(cache) == 4


def test_desempate_versionado_y_limite(entradas):
    perfiles, vacantes, _ = entradas
    perfil = {**perfiles[0], "experiencia_meses": None}
    primera = vacantes[0]
    segunda_version = {**primera, "version_vacante": 2}
    candidatas = [vacantes[1], segunda_version, primera]
    modelo = RecomendadorSemantico(candidatas, CodificadorSimulado())
    puro, requisitos = modelo.generar_rankings([perfil], dos_solicitudes(perfil, candidatas, limite=2))
    assert identidad(puro) == identidad(requisitos) == [(primera["vacante_id"], 1), (primera["vacante_id"], 2)]
    assert [r["posicion"] for r in requisitos["resultados"]] == [1, 2]
    assert any(c["estado"] == "sin_evidencia" for c in requisitos["resultados"][0]["comprobaciones_requisitos"])


def test_requisitos_se_aplican_antes_del_top_y_preservan_coseno(entradas):
    perfiles, vacantes, _ = entradas
    perfil = perfiles[0]
    candidatas = [{**v, "experiencia_minima_meses": 48} for v in vacantes[:5]]
    alternativa = {**vacantes[5], "experiencia_minima_meses": 0}
    candidatas.append(alternativa)
    simulado = CodificadorSimulado({preparar_documento(alternativa): [0, 2]})
    modelo = RecomendadorSemantico(candidatas, simulado)
    puro, requisitos = modelo.generar_rankings(perfiles, dos_solicitudes(perfil, candidatas))
    clave_alternativa = alternativa["vacante_id"], 1
    assert clave_alternativa not in identidad(puro)
    assert identidad(requisitos)[0] == clave_alternativa
    assert requisitos["resultados"][0]["puntaje_similitud"] == 0.0
    for clave in puntajes(puro).keys() & puntajes(requisitos).keys():
        assert puntajes(puro)[clave] == puntajes(requisitos)[clave]


def test_candidatas_vacias_no_codifican_el_perfil(entradas):
    perfiles, _, _ = entradas
    simulado = CodificadorSimulado()
    modelo = RecomendadorSemantico([], simulado)
    rankings = modelo.generar_rankings(perfiles, dos_solicitudes(perfiles[0], []))
    assert len(rankings) == 2
    assert all(r["resultados"] == r["vacantes_candidatas"] == [] for r in rankings)
    assert simulado.llamadas == []


def test_perfil_y_vacante_se_resuelven_por_version_exacta(entradas):
    perfiles, vacantes, _ = entradas
    perfil_v2 = {**perfiles[0], "version_perfil": 2, "texto_perfil": "Otro perfil."}
    candidata = {**vacantes[0], "version_vacante": 2}
    vacantes_modelo = [vacantes[0], candidata]
    codificador = CodificadorSimulado({preparar_consulta(perfil_v2): [0, 3]})
    modelo = RecomendadorSemantico(vacantes_modelo, codificador)
    solicitudes = dos_solicitudes(perfil_v2, [candidata])
    rankings = modelo.generar_rankings([perfiles[0], perfil_v2], solicitudes)
    assert all(r["version_perfil"] == 2 for r in rankings)
    assert all(identidad(r) == [(candidata["vacante_id"], 2)] for r in rankings)
    assert all(r["resultados"][0]["puntaje_similitud"] == 0 for r in rankings)
    with pytest.raises(ErrorValidacion, match="perfil.*2"):
        modelo.generar_rankings(perfiles, solicitudes)
    solicitudes[0]["vacantes_candidatas"][0]["version_vacante"] = 3
    with pytest.raises(ErrorValidacion, match="vacante.*3"):
        modelo.generar_rankings([perfil_v2], solicitudes)


def test_exportacion_de_ambos_metodos_valida_referencias(entradas, tmp_path):
    perfiles, vacantes, solicitudes = entradas
    modelo = RecomendadorSemantico(vacantes, CodificadorSimulado())
    rankings = modelo.generar_rankings(perfiles, solicitudes)
    rutas = exportar_rankings_semanticos(tmp_path, rankings, solicitudes)
    assert {ruta.name for ruta in rutas.values()} == {"rankings_semanticos.json", "rankings_con_requisitos.json"}
    for metodo, ruta in rutas.items():
        salida = validar_rankings(leer_json(ruta))
        validar_referencias_rankings(salida, solicitudes)
        assert salida == [r for r in rankings if r["metodo"] == metodo]
    with pytest.raises(ErrorValidacion, match="solicitud_id"):
        exportar_rankings_semanticos(tmp_path, [{**rankings[0], "solicitud_id": "ausente"}], solicitudes)
    assert validar_rankings(leer_json(rutas["embeddings"]))[0] == rankings[0]
