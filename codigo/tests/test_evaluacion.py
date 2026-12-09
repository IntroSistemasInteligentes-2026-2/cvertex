import csv
import json
from copy import deepcopy
from math import log2

import pytest

from app.service.recomendacion.contratos import METODOS, ErrorValidacion
from app.service.recomendacion.etiquetado import exportar_plantilla_etiquetado, importar_juicios_csv
from app.service.recomendacion.evaluacion import (
    ARCHIVOS_RANKINGS,
    analizar_cambios,
    cargar_etiquetas,
    cargar_rankings,
    comparar_metricas,
    dcg_at_5,
    lote,
    medir_cobertura,
    ndcg_at_5,
    precision_at_5,
    registros_errores_requisitos,
    resumir_metricas,
    validar_diseno_comparativo,
)


@pytest.fixture
def diseno_prueba():
    perfil_ref = {"perfil_id": "perfil_prueba_01", "version_perfil": 2}
    perfiles = [{
        **perfil_ref,
        "documento_id": "documento_prueba_01",
        "texto_perfil": "Perfil de una prueba unitaria.",
        "habilidades": [],
        "experiencia_meses": None,
        "ubicaciones_preferidas": [],
        "modalidades_preferidas": [],
        "tipo_dato": "ficticio",
    }]
    referencias = [
        {"vacante_id": f"vacante_prueba_{i:02d}", "version_vacante": 3} for i in range(1, 7)
    ]
    vacantes = [
        {
            **ref,
            "cargo": "Cargo de prueba",
            "texto_vacante": "Vacante de una prueba unitaria.",
            "habilidades_requeridas": [],
            "experiencia_minima_meses": 0,
            "ubicacion": None,
            "modalidad": "no_especificado",
            "fuente_url": None,
            "fecha_consulta": "2026-01-01",
            "tipo_dato": "ficticio",
        }
        for ref in referencias
    ]
    solicitudes = []
    rankings = []
    ordenes = ((0, 1, 2, 3, 4), (0, 1, 2, 3, 4), (1, 5, 0, 2, 3))
    for metodo, orden in zip(METODOS, ordenes, strict=True):
        comun = {
            "solicitud_id": f"solicitud_prueba_{metodo}",
            **perfil_ref,
            "metodo": metodo,
            "vacantes_candidatas": deepcopy(referencias),
        }
        solicitudes.append({**comun, "limite": 5, "aplicar_filtros_excluyentes": False})
        rankings.append({
            **deepcopy(comun),
            "ejecucion_id": f"ejecucion_prueba_{metodo}",
            "version_modelo": "modelo_prueba_01",
            "version_politica": "politica_prueba_01",
            "fecha_ejecucion": "2026-01-01T12:00:00Z",
            "resultados": [
                {
                    **referencias[indice],
                    "posicion": posicion,
                    "puntaje_similitud": 0.5,
                    "comprobaciones_requisitos": [],
                }
                for posicion, indice in enumerate(orden, start=1)
            ],
        })

    consenso = [
        {
            **perfil_ref,
            **ref,
            "evaluador_id": "consenso",
            "relevancia": relevancia,
            "justificacion": "Etiqueta de una prueba unitaria.",
        }
        for ref, relevancia in zip(referencias, (2, 0, 1, 0, 0, 2), strict=True)
    ]
    juicios = [
        {**etiqueta, "evaluador_id": evaluador}
        for etiqueta in consenso for evaluador in ("evaluador_prueba_a", "evaluador_prueba_b")
    ]
    return perfiles, vacantes, solicitudes, rankings, juicios, consenso


@pytest.mark.parametrize(
    ("top", "candidatas", "precision", "dcg", "ndcg"),
    [
        ([2, 2, 1, 0, 0], [2, 0, 1, 0, 0, 2], 0.4, 2 + 2 / log2(3) + 0.5, 1),
        ([2, 0, 1, 0, 0], [2, 0, 1, 0, 0, 2], 0.2, 2.5, 2.5 / (2 + 2 / log2(3) + 0.5)),
        ([0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0], 0, 0, 0),
    ],
)
def test_metricas_calculables_a_mano(top, candidatas, precision, dcg, ndcg):
    assert precision_at_5(top) == pytest.approx(precision)
    assert dcg_at_5(top) == pytest.approx(dcg)
    assert ndcg_at_5(top, candidatas) == pytest.approx(ndcg)


@pytest.mark.parametrize(
    ("top", "candidatas", "codigo"),
    [
        ([2, 0, None, 0, 0], [2, 0, 1, 0, 0, 2], "ganancia_invalida"),
        ([2, 0, 1, 0], [2, 0, 1, 0, 0, 2], "ganancias_insuficientes"),
        ([2, 2, 1, 0, 0], [2, 0, 1, 0, 0], "ganancias_incompatibles"),
    ],
)
def test_ndcg_rechaza_entradas_invalidas(top, candidatas, codigo):
    with pytest.raises(ErrorValidacion) as error:
        ndcg_at_5(top, candidatas)
    assert error.value.codigo == codigo


@pytest.mark.parametrize(
    ("alteracion", "codigo"),
    [
        ("solicitud_ausente", "metodos_incompletos"),
        ("ranking_ausente", "rankings_incompletos"),
        ("version_candidata", "referencia_inexistente"),
        ("version_resultado", "referencia_inexistente"),
        ("candidatas_diferentes", "candidatas_distintas"),
        ("candidatas_reordenadas", "candidatas_distintas"),
        ("posicion_saltada", "posiciones_invalidas"),
        ("cuatro_resultados", "resultados_insuficientes"),
        ("filtro_activo", "solicitud_no_comparable"),
    ],
)
def test_diseno_comparativo_detecta_inconsistencias(diseno_prueba, alteracion, codigo):
    perfiles, vacantes, solicitudes, rankings, _, _ = diseno_prueba
    if alteracion == "solicitud_ausente":
        solicitudes.pop()
        rankings.pop()
    elif alteracion == "ranking_ausente":
        rankings.pop()
    elif alteracion == "version_candidata":
        solicitudes[0]["vacantes_candidatas"][0]["version_vacante"] = 9
    elif alteracion == "version_resultado":
        rankings[0]["resultados"][0]["version_vacante"] = 9
    elif alteracion == "candidatas_diferentes":
        solicitudes[1]["vacantes_candidatas"].pop()
        rankings[1]["vacantes_candidatas"].pop()
    elif alteracion == "candidatas_reordenadas":
        rankings[0]["vacantes_candidatas"].reverse()
    elif alteracion == "posicion_saltada":
        rankings[0]["resultados"][-1]["posicion"] = 6
    elif alteracion == "cuatro_resultados":
        rankings[0]["resultados"].pop()
    elif alteracion == "filtro_activo":
        solicitudes[0]["aplicar_filtros_excluyentes"] = True

    with pytest.raises(ErrorValidacion) as error:
        validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
    assert error.value.codigo == codigo


def test_cobertura_exige_dos_juicios_y_consenso_para_todas_las_candidatas(diseno_prueba):
    perfiles, vacantes, solicitudes, rankings, juicios, consenso = diseno_prueba
    candidatas = validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
    cobertura = medir_cobertura(candidatas, juicios[:-1], consenso[:-1])
    assert cobertura["esperados"] == 6
    assert cobertura["con_dos_juicios"] == 5
    assert cobertura["con_consenso"] == 5
    assert cobertura["faltantes_consenso"] == [(("perfil_prueba_01", 2), ("vacante_prueba_06", 3))]
    assert not cobertura["completa"]
    with pytest.raises(ErrorValidacion, match="dos juicios y consenso"):
        comparar_metricas(perfiles, vacantes, solicitudes, rankings, juicios, consenso[:-1])
    with pytest.raises(ErrorValidacion, match="dos juicios y consenso"):
        comparar_metricas(perfiles, vacantes, solicitudes, rankings, juicios[:-1], consenso)


def test_cobertura_rechaza_etiquetas_duplicadas_y_versiones_ajenas(diseno_prueba):
    perfiles, vacantes, solicitudes, rankings, juicios, consenso = diseno_prueba
    candidatas = validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
    with pytest.raises(ErrorValidacion) as error:
        medir_cobertura(candidatas, juicios + [juicios[0]], consenso)
    assert error.value.codigo == "duplicado"
    with pytest.raises(ErrorValidacion) as error:
        medir_cobertura(candidatas, juicios, consenso + [consenso[0]])
    assert error.value.codigo == "duplicado"
    consenso[-1]["version_perfil"] = 1
    with pytest.raises(ErrorValidacion) as error:
        medir_cobertura(candidatas, juicios, consenso)
    assert error.value.codigo == "etiqueta_fuera_del_diseno"


def test_cargar_etiquetas_valida_relevancia_y_version(diseno_prueba, tmp_path):
    perfiles, vacantes, _, _, _, consenso = diseno_prueba
    ruta = tmp_path / "consenso_prueba.json"
    ruta.write_text(json.dumps(lote(consenso)), encoding="utf-8")
    assert cargar_etiquetas(ruta, perfiles, vacantes, consenso=True) == consenso
    with pytest.raises(ErrorValidacion) as error:
        cargar_etiquetas(ruta, perfiles, vacantes)
    assert error.value.codigo == "evaluador_invalido"
    consenso[0].pop("relevancia")
    ruta.write_text(json.dumps(lote(consenso)), encoding="utf-8")
    with pytest.raises(ErrorValidacion, match="relevancia"):
        cargar_etiquetas(ruta, perfiles, vacantes, consenso=True)
    consenso[0].update(relevancia=2, version_vacante=1)
    ruta.write_text(json.dumps(lote(consenso)), encoding="utf-8")
    with pytest.raises(ErrorValidacion) as error:
        cargar_etiquetas(ruta, perfiles, vacantes, consenso=True)
    assert error.value.codigo == "referencia_inexistente"


def test_cargar_rankings_comprueba_el_metodo_de_cada_archivo(diseno_prueba, tmp_path):
    rankings = diseno_prueba[3]
    for ranking in rankings:
        ruta = tmp_path / ARCHIVOS_RANKINGS[ranking["metodo"]]
        ruta.write_text(json.dumps(lote([ranking])), encoding="utf-8")
    assert cargar_rankings(tmp_path) == rankings
    ruta = tmp_path / ARCHIVOS_RANKINGS["tfidf"]
    ruta.write_text(json.dumps(lote([rankings[1]])), encoding="utf-8")
    with pytest.raises(ErrorValidacion) as error:
        cargar_rankings(tmp_path)
    assert error.value.codigo == "metodo_incompatible"


def test_comparar_metricas_y_resumir_por_metodo(diseno_prueba):
    perfiles, vacantes, solicitudes, rankings, juicios, consenso = diseno_prueba
    candidatas = validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
    assert medir_cobertura(candidatas, juicios, consenso)["completa"]
    metricas = comparar_metricas(*diseno_prueba)
    assert [fila["metodo"] for fila in metricas] == list(METODOS)
    assert [fila["precision_at_5"] for fila in metricas] == [0.2, 0.2, 0.4]
    assert metricas[2]["ndcg_at_5"] > metricas[0]["ndcg_at_5"]
    resumen = resumir_metricas(metricas, candidatas, "conjunto_prueba")
    assert len(resumen) == 3
    assert resumen[0]["numero_pares_etiquetados"] == 6
    assert resumen[0]["numero_perfiles_evaluados"] == 1
    assert resumen[0]["politica_ganancia"] == "lineal_0_1_2"
    for registro in juicios + consenso:
        registro["relevancia"] = 0
    metricas_cero = comparar_metricas(*diseno_prueba)
    assert all(fila["sin_ganancia_ideal"] and fila["ndcg_at_5"] == 0 for fila in metricas_cero)


def test_consenso_respeta_coincidencias_y_admite_adjudicacion(diseno_prueba):
    juicios, consenso = diseno_prueba[-2:]
    consenso[0]["relevancia"] = 1
    with pytest.raises(ErrorValidacion) as error:
        comparar_metricas(*diseno_prueba)
    assert error.value.codigo == "consenso_incompatible"
    juicios[0]["relevancia"] = 0
    assert len(comparar_metricas(*diseno_prueba)) == 3


def test_cambios_semanticos_distinguen_movimientos_y_evidencia(diseno_prueba):
    _, _, _, rankings, _, consenso = diseno_prueba
    incumplimiento = {
        "requisito": "experiencia_meses", "estado": "no_cumple", "valor_perfil": 1, "valor_requerido": 2,
    }
    desconocido = {
        "requisito": "habilidad_prueba", "estado": "sin_evidencia", "valor_perfil": None, "valor_requerido": True,
    }
    rankings[1]["resultados"][-1]["comprobaciones_requisitos"] = [incumplimiento]
    rankings[2]["resultados"][1]["comprobaciones_requisitos"] = [desconocido]

    cambios = {fila["vacante_id"]: fila for fila in analizar_cambios(rankings)}
    assert cambios["vacante_prueba_01"]["delta_posicion"] == 2
    assert cambios["vacante_prueba_02"]["movimiento"] == "sube"
    sale = cambios["vacante_prueba_05"]
    assert sale["movimiento"] == "sale"
    assert sale["posicion_con_requisitos"] is None
    assert sale["incumplimientos"] == [incumplimiento]
    entra = cambios["vacante_prueba_06"]
    assert entra["movimiento"] == "entra"
    assert entra["posicion_embeddings"] is None
    assert entra["sin_evidencia"] == [desconocido]
    assert entra["incumplimientos"] == []
    assert entra["relevancia_consenso"] is None
    assert registros_errores_requisitos(list(cambios.values())) == []

    consenso[4]["relevancia"] = 2
    consenso[5]["relevancia"] = 0
    errores = registros_errores_requisitos(analizar_cambios(rankings, consenso))
    assert [fila["tipo_error"] for fila in errores] == [
        "vacante_relevante_desplazada", "vacante_poco_pertinente_favorecida",
    ]


def test_plantilla_ciega_reproducible_e_importacion_csv(diseno_prueba, tmp_path):
    perfiles, vacantes, solicitudes, rankings, _, _ = diseno_prueba
    candidatas = validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
    una, otra = tmp_path / "plantilla_a.csv", tmp_path / "plantilla_b.csv"
    exportar_plantilla_etiquetado(una, perfiles, vacantes, candidatas)
    exportar_plantilla_etiquetado(otra, perfiles, vacantes, candidatas)
    assert una.read_bytes() == otra.read_bytes()

    with una.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        filas = list(lector)
        campos = lector.fieldnames
    assert len(filas) == 6
    assert {fila["vacante_id"] for fila in filas} == {vacante["vacante_id"] for vacante in vacantes}
    assert all(fila["version_perfil"] == "2" and fila["version_vacante"] == "3" for fila in filas)
    assert all(fila["experiencia_meses"] == "no declarado" and fila["experiencia_minima_meses"] == "0" for fila in filas)
    assert not {"metodo", "posicion", "puntaje_similitud", "comprobaciones_requisitos"} & set(campos)
    assert all(not (fila["evaluador_id"] or fila["relevancia"] or fila["justificacion"]) for fila in filas)
    destino = tmp_path / "etiquetas_prueba.json"
    with pytest.raises(ErrorValidacion) as error:
        importar_juicios_csv([una], destino, perfiles, vacantes)
    assert error.value.codigo == "juicios_ausentes"
    assert not destino.exists()

    filas[0].update(evaluador_id="evaluador_prueba_a", relevancia="0", justificacion="Caso de prueba, con coma.")
    with una.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, campos)
        escritor.writeheader()
        escritor.writerows(filas)
    (registro,) = importar_juicios_csv([una], destino, perfiles, vacantes)
    assert registro["relevancia"] == 0
    assert registro["justificacion"] == "Caso de prueba, con coma."
    assert cargar_etiquetas(destino, perfiles, vacantes) == [registro]
    with pytest.raises(FileExistsError):
        importar_juicios_csv([una], destino, perfiles, vacantes)


def test_csv_rechaza_juicios_parciales_sin_crear_json(diseno_prueba, tmp_path):
    perfiles, vacantes, _, _, _, _ = diseno_prueba
    ruta = tmp_path / "juicio_parcial.csv"
    ruta.write_text(
        "perfil_id,version_perfil,vacante_id,version_vacante,evaluador_id,relevancia,justificacion\n"
        "perfil_prueba_01,2,vacante_prueba_01,3,evaluador_prueba_a,,\n",
        encoding="utf-8",
    )
    destino = tmp_path / "etiquetas_prueba.json"
    with pytest.raises(ErrorValidacion) as error:
        importar_juicios_csv([ruta], destino, perfiles, vacantes)
    assert error.value.codigo == "juicio_incompleto"
    assert not destino.exists()
