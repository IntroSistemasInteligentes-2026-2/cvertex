import csv
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from app.script import piloto
from app.domain.contratos_lote import ErrorValidacion, leer_json, validar_solicitudes
from app.service.recomendacion.evaluacion_lote import cargar_rankings, validar_diseno_comparativo
from app.service.recomendacion.semantico_lote import CONFIGURACION_E5


@pytest.fixture
def insumos(tmp_path):
    origen = Path(__file__).resolve().parents[1] / "datos" / "sinteticos" / "recomendadores"
    directorio = tmp_path / "datos"
    directorio.mkdir()
    perfil = leer_json(origen / "perfiles.json")["registros"][0]
    perfil["experiencia_meses"] = None
    vacantes = leer_json(origen / "vacantes.json")["registros"][:6]
    documentos = leer_json(origen / "documentos_entrada.json")
    for nombre, registros in (
        ("perfiles.json", [perfil]), ("vacantes.json", vacantes[::-1]),
        ("documentos_entrada.json", documentos["registros"]),
    ):
        (directorio / nombre).write_text(json.dumps(piloto.lote(registros)), encoding="utf-8")
    return directorio, perfil, vacantes


def test_exporta_tres_metodos_con_desempate_y_plantilla_ciega(insumos, tmp_path, monkeypatch):
    class CodificadorPrueba:
        configuracion = replace(CONFIGURACION_E5, dimension=2)

        def __init__(self, cache):
            pass

        def codificar(self, textos):
            return np.tile(np.array([1, 0], dtype=np.float32), (len(textos), 1))

        def longitudes_tokens(self, textos):
            return [513 if indice == 1 else 512 for indice, _ in enumerate(textos)]

    monkeypatch.setattr(piloto, "CodificadorE5", CodificadorPrueba)
    datos, perfil, vacantes = insumos
    originales = {p.name: p.read_bytes() for p in datos.iterdir()}
    salida = tmp_path / "salida"
    opciones = {"conjunto": "prueba", "uso": "desarrollo", "cache_e5": tmp_path}
    resumen = piloto.ejecutar(datos, salida, **opciones)

    solicitudes = validar_solicitudes(leer_json(salida / "solicitudes_recomendacion.json"))
    rankings = cargar_rankings(salida)
    assert list(resumen["ejecuciones_por_metodo"].values()) == [1, 1, 1]
    validar_diseno_comparativo([perfil], vacantes, solicitudes, rankings)
    referencias = sorted((v["vacante_id"], v["version_vacante"]) for v in vacantes)
    for ranking in rankings[1:]:
        assert [(r["vacante_id"], r["version_vacante"]) for r in ranking["resultados"]] == referencias[:5]
    assert resumen["tokens_e5"]["vacantes"] == {"maximo_observado": 513, "exceden_limite": 1}
    assert resumen["tokens_e5"]["perfiles"] == {"maximo_observado": 512, "exceden_limite": 0}
    assert resumen["etiquetado_al_exportar"] == {"semilla": 2026, "pares": 6, "con_dos_juicios": 0, "con_consenso": 0}
    with (salida / "plantilla_etiquetado.csv").open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        assert set(lector.fieldnames).isdisjoint({"metodo", "posicion", "puntaje_similitud"})
        filas = list(lector)
    assert len(filas) == 6
    assert len({(fila["vacante_id"], fila["version_vacante"]) for fila in filas}) == 6
    assert all(not fila["relevancia"] and not fila["evaluador_id"] and not fila["justificacion"] for fila in filas)
    assert not list(salida.glob("*metricas*"))
    assert {p.name: p.read_bytes() for p in datos.iterdir()} == originales
    with pytest.raises(FileExistsError):
        piloto.ejecutar(datos, salida, **opciones)


def test_origen_inexistente_impide_exportar_antes_de_cargar_e5(insumos, tmp_path, monkeypatch):
    datos, _, _ = insumos
    (datos / "documentos_entrada.json").write_text(json.dumps(piloto.lote([])), encoding="utf-8")
    salida = tmp_path / "salida"
    monkeypatch.setattr(piloto, "CodificadorE5", lambda _: pytest.fail("E5 se cargó antes de validar el origen"))
    with pytest.raises(ErrorValidacion) as error:
        piloto.ejecutar(datos, salida, conjunto="prueba", uso="desarrollo", cache_e5=tmp_path)
    assert error.value.codigo == "referencia_inexistente"
    assert not salida.exists()
