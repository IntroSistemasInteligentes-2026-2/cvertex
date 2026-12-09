from pathlib import Path

import pytest

from app.service.recomendacion import cargar_entradas_recomendacion
from app.service.recomendacion.contratos import (
    METODOS,
    VERSION_ESQUEMA,
    ErrorValidacion,
    leer_json,
    validar_documentos_entrada,
    validar_etiquetas,
    validar_perfiles,
    validar_rankings,
    validar_solicitudes,
    validar_vacantes,
)
from app.service.recomendacion.referencias import (
    validar_cobertura_evaluacion,
    validar_origen_perfiles,
    validar_referencias_etiquetas,
    validar_referencias_rankings,
    validar_referencias_solicitudes,
)

DATOS = Path(__file__).resolve().parents[1] / "datos" / "sinteticos" / "recomendadores"


def lote(*registros):
    return {"version_esquema": VERSION_ESQUEMA, "registros": list(registros)}


@pytest.fixture
def entradas():
    return cargar_entradas_recomendacion(DATOS)


def test_paquete_sintetico(entradas):
    perfiles, vacantes, solicitudes = entradas
    assert (len(perfiles), len(vacantes), len(solicitudes)) == (5, 30, 15)
    assert all(registro["tipo_dato"] == "ficticio" for registro in perfiles + vacantes)
    assert all(vacante["fuente_url"] is None for vacante in vacantes)

    catalogo = [(v["vacante_id"], v["version_vacante"]) for v in vacantes]
    combinaciones = {
        (p["perfil_id"], p["version_perfil"], metodo) for p in perfiles for metodo in METODOS
    }
    assert {(s["perfil_id"], s["version_perfil"], s["metodo"]) for s in solicitudes} == combinaciones
    for solicitud in solicitudes:
        candidatas = [
            (referencia["vacante_id"], referencia["version_vacante"])
            for referencia in solicitud["vacantes_candidatas"]
        ]
        assert candidatas == catalogo
        assert solicitud["limite"] == 5
        assert solicitud["aplicar_filtros_excluyentes"] is False


def test_carga_solo_necesita_los_tres_archivos_principales(tmp_path, entradas):
    for nombre in ("perfiles.json", "vacantes.json", "solicitudes_recomendacion.json"):
        (tmp_path / nombre).write_bytes((DATOS / nombre).read_bytes())
    assert not (tmp_path / "documentos_entrada.json").exists()
    assert cargar_entradas_recomendacion(tmp_path) == entradas


def test_integridad_de_origen_opcional(entradas):
    perfiles, _, _ = entradas
    documentos = validar_documentos_entrada(leer_json(DATOS / "documentos_entrada.json"))
    assert len(documentos) == 5
    assert all(d["origen"] == "texto" and d["archivo_uri"] is None for d in documentos)
    validar_origen_perfiles(perfiles, documentos)

    with pytest.raises(ErrorValidacion, match=r"registros\[0\]\.documento_id") as error:
        validar_origen_perfiles(perfiles, documentos[1:])
    assert error.value.codigo == "referencia_inexistente"
    assert perfiles[0]["documento_id"] in error.value.detalle


def test_lectura_utf8(tmp_path):
    archivo = tmp_path / "valido.json"
    archivo.write_text('{"texto": "Logística en Bogotá"}', encoding="utf-8")
    assert leer_json(archivo) == {"texto": "Logística en Bogotá"}


@pytest.mark.parametrize(
    ("contenido", "codigo"),
    [(b"{\n  ?", "json_invalido"), (b'{"texto": "\xff"}', "codificacion_invalida"),
     (b'{"puntaje": NaN}', "json_invalido")],
)
def test_errores_de_lectura(tmp_path, contenido, codigo):
    archivo = tmp_path / "entrada.json"
    archivo.write_bytes(contenido)
    with pytest.raises(ErrorValidacion, match="entrada.json") as error:
        leer_json(archivo)
    assert error.value.codigo == codigo
    if contenido.startswith(b"{\n"):
        assert "línea 2, columna 3" in error.value.ruta


def test_archivo_inexistente(tmp_path):
    with pytest.raises(ErrorValidacion, match="ausente.json") as error:
        leer_json(tmp_path / "ausente.json")
    assert error.value.codigo == "lectura_fallida"


@pytest.mark.parametrize(
    ("documento", "codigo", "ruta"),
    [
        ([], "tipo_invalido", "$"),
        ({"registros": []}, "campo_ausente", "$.version_esquema"),
        ({"version_esquema": VERSION_ESQUEMA}, "campo_ausente", "$.registros"),
        ({"version_esquema": "2.0.0", "registros": []}, "version_esquema_no_admitida", "$.version_esquema"),
        ({"version_esquema": VERSION_ESQUEMA, "registros": {}}, "tipo_invalido", "$.registros"),
    ],
)
def test_estructura_del_contenedor(documento, codigo, ruta):
    with pytest.raises(ErrorValidacion) as error:
        validar_perfiles(documento)
    assert (error.value.codigo, error.value.ruta) == (codigo, ruta)


@pytest.mark.parametrize(
    ("campo", "valor", "codigo", "sufijo"),
    [
        ("perfil_id", "", "texto_vacio", ""),
        ("texto_perfil", "  ", "texto_vacio", ""),
        ("habilidades", "python", "tipo_invalido", ""),
        ("habilidades", [1], "tipo_invalido", "[0]"),
        ("experiencia_meses", True, "tipo_invalido", ""),
        ("experiencia_meses", -1, "fuera_de_rango", ""),
        ("version_perfil", 0, "fuera_de_rango", ""),
        ("modalidades_preferidas", ["a_distancia"], "categoria_invalida", "[0]"),
        ("tipo_dato", "sintetico", "categoria_invalida", ""),
    ],
)
def test_campos_de_perfil(entradas, campo, valor, codigo, sufijo):
    perfiles, _, _ = entradas
    perfil = {**perfiles[0], campo: valor}
    with pytest.raises(ErrorValidacion) as error:
        validar_perfiles(lote(perfil))
    assert error.value.codigo == codigo
    assert error.value.ruta == f"$.registros[0].{campo}{sufijo}"


def test_clave_definida_es_obligatoria_incluso_con_null(entradas):
    perfiles, _, _ = entradas
    perfil = perfiles[-1].copy()
    assert perfil.pop("experiencia_meses") is None
    with pytest.raises(ErrorValidacion) as error:
        validar_perfiles(lote(perfil))
    assert (error.value.codigo, error.value.ruta) == ("campo_ausente", "$.registros[0].experiencia_meses")


@pytest.mark.parametrize(
    ("campo", "valor", "codigo"),
    [
        ("modalidad", "virtual", "categoria_invalida"),
        ("fecha_consulta", "2026-02-30", "fecha_invalida"),
        ("fecha_consulta", "20261101", "fecha_invalida"),
        ("experiencia_minima_meses", False, "tipo_invalido"),
        ("habilidades_requeridas", None, "tipo_invalido"),
    ],
)
def test_campos_de_vacante(entradas, campo, valor, codigo):
    _, vacantes, _ = entradas
    with pytest.raises(ErrorValidacion) as error:
        validar_vacantes(lote({**vacantes[0], campo: valor}))
    assert (error.value.codigo, error.value.ruta) == (codigo, f"$.registros[0].{campo}")


def test_vacante_real_requiere_fuente(entradas):
    _, vacantes, _ = entradas
    with pytest.raises(ErrorValidacion, match="fuente_url") as error:
        validar_vacantes(lote({**vacantes[0], "tipo_dato": "real"}))
    assert error.value.codigo == "valor_invalido"


def test_nulos_listas_vacias_y_minimo_cero(entradas):
    perfiles, vacantes, _ = entradas
    perfil_ux = perfiles[-1]
    assert perfil_ux["experiencia_meses"] is None
    assert perfil_ux["ubicaciones_preferidas"] == perfil_ux["modalidades_preferidas"] == []
    assert vacantes[5]["experiencia_minima_meses"] is None
    assert vacantes[3]["experiencia_minima_meses"] == 0
    assert vacantes[23]["habilidades_requeridas"] == []
    assert vacantes[23]["modalidad"] == "no_especificado"


def test_versiones_distintas_coexisten_y_se_resuelven(entradas):
    perfiles, vacantes, solicitudes = entradas
    perfil = perfiles[0]
    vacante = vacantes[0]
    perfiles = validar_perfiles(lote(perfil, {**perfil, "version_perfil": 2}))
    vacantes = validar_vacantes(lote(vacante, {**vacante, "version_vacante": 3}))
    candidata = solicitudes[0]["vacantes_candidatas"][0]
    solicitud = {
        **solicitudes[0],
        "version_perfil": 2,
        "vacantes_candidatas": [candidata, {**candidata, "version_vacante": 3}],
    }
    validar_referencias_solicitudes(perfiles, vacantes, validar_solicitudes(lote(solicitud)))


@pytest.mark.parametrize(("indice", "validar"), [(0, validar_perfiles), (1, validar_vacantes), (2, validar_solicitudes)])
def test_identificadores_duplicados(entradas, indice, validar):
    registro = entradas[indice][0]
    with pytest.raises(ErrorValidacion, match=r"\.registros\[1\]") as error:
        validar(lote(registro, registro.copy()))
    assert error.value.codigo == "duplicado"


@pytest.mark.parametrize(
    ("campo", "valor", "codigo"),
    [
        ("limite", 0, "fuera_de_rango"),
        ("limite", 6, "fuera_de_rango"),
        ("limite", 1.0, "tipo_invalido"),
        ("limite", True, "tipo_invalido"),
        ("vacantes_candidatas", None, "tipo_invalido"),
        ("metodo", "semantico", "categoria_invalida"),
        ("aplicar_filtros_excluyentes", 0, "tipo_invalido"),
    ],
)
def test_campos_de_solicitud(entradas, campo, valor, codigo):
    _, _, solicitudes = entradas
    with pytest.raises(ErrorValidacion) as error:
        validar_solicitudes(lote({**solicitudes[0], campo: valor}))
    assert (error.value.codigo, error.value.ruta) == (codigo, f"$.registros[0].{campo}")


def test_candidatas_repetidas_o_ausentes(entradas):
    _, _, solicitudes = entradas
    solicitud = solicitudes[0].copy()
    candidata = solicitud["vacantes_candidatas"][0]
    solicitud["vacantes_candidatas"] = [candidata, candidata.copy()]
    with pytest.raises(ErrorValidacion, match=r"vacantes_candidatas\[1\]") as error:
        validar_solicitudes(lote(solicitud))
    assert error.value.codigo == "duplicado"

    del solicitud["vacantes_candidatas"]
    with pytest.raises(ErrorValidacion, match="vacantes_candidatas") as error:
        validar_solicitudes(lote(solicitud))
    assert error.value.codigo == "campo_ausente"


@pytest.mark.parametrize("limite", [1, 5])
def test_lista_vacia_de_candidatas_es_valida(entradas, limite):
    perfiles, vacantes, solicitudes = entradas
    solicitud = {**solicitudes[0], "vacantes_candidatas": [], "limite": limite}
    validar_referencias_solicitudes(perfiles, vacantes, validar_solicitudes(lote(solicitud)))


@pytest.mark.parametrize(
    ("campo", "valor", "es_vacante"),
    [
        ("perfil_id", "perfil_ausente", False),
        ("version_perfil", 2, False),
        ("vacante_id", "vacante_ausente", True),
        ("version_vacante", 2, True),
    ],
)
def test_referencias_exigen_id_y_version_exactos(entradas, campo, valor, es_vacante):
    perfiles, vacantes, solicitudes = entradas
    solicitud = solicitudes[0].copy()
    candidata = solicitud["vacantes_candidatas"][0].copy()
    solicitud["vacantes_candidatas"] = [candidata]
    destino = candidata if es_vacante else solicitud
    destino[campo] = valor
    solicitudes = validar_solicitudes(lote(solicitud))

    with pytest.raises(ErrorValidacion) as error:
        validar_referencias_solicitudes(perfiles, vacantes, solicitudes)
    assert error.value.codigo == "referencia_inexistente"
    assert str(valor) in error.value.detalle
    sufijo = ".vacantes_candidatas[0]" if es_vacante else ".perfil_id"
    assert error.value.ruta.endswith(sufijo)


@pytest.fixture
def ranking(entradas):
    _, _, solicitudes = entradas
    solicitud = solicitudes[0]
    candidata = solicitud["vacantes_candidatas"][0]
    return {
        "ejecucion_id": "ejecucion_prueba",
        "solicitud_id": solicitud["solicitud_id"],
        "perfil_id": solicitud["perfil_id"],
        "version_perfil": solicitud["version_perfil"],
        "metodo": solicitud["metodo"],
        "version_modelo": "tfidf_v1",
        "version_politica": "requisitos_v1",
        "fecha_ejecucion": "2026-11-01T12:00:00-05:00",
        "vacantes_candidatas": [c.copy() for c in solicitud["vacantes_candidatas"]],
        "resultados": [
            {
                **candidata,
                "posicion": 1,
                "puntaje_similitud": 0.5,
                "comprobaciones_requisitos": [
                    {
                        "requisito": "experiencia_minima_meses",
                        "estado": "sin_evidencia",
                        "valor_perfil": None,
                        "valor_requerido": 6,
                    },
                ],
            },
        ],
    }


def test_ranking_y_comprobacion_sin_evidencia(entradas, ranking):
    _, _, solicitudes = entradas
    rankings = validar_rankings(lote(ranking))
    validar_referencias_rankings(rankings, solicitudes)
    comprobacion = rankings[0]["resultados"][0]["comprobaciones_requisitos"][0]
    assert comprobacion["estado"] == "sin_evidencia"
    assert comprobacion["valor_perfil"] is None


def test_ranking_vacio_para_solicitud_sin_candidatas(entradas, ranking):
    _, _, solicitudes = entradas
    solicitudes = validar_solicitudes(lote({**solicitudes[0], "vacantes_candidatas": []}))
    rankings = validar_rankings(lote({**ranking, "vacantes_candidatas": [], "resultados": []}))
    validar_referencias_rankings(rankings, solicitudes)


@pytest.mark.parametrize(
    "fecha_invalida", ["2026-11-01", "2026-11-01T12:00:00", "2026-02-30T12:00:00Z", "2026-11-01X12:00:00Z"]
)
def test_ranking_exige_fecha_con_zona(ranking, fecha_invalida):
    with pytest.raises(ErrorValidacion, match="fecha_ejecucion") as error:
        validar_rankings(lote({**ranking, "fecha_ejecucion": fecha_invalida}))
    assert error.value.codigo == "fecha_invalida"


@pytest.mark.parametrize(
    ("puntaje", "codigo"),
    [(1.1, "fuera_de_rango"), (-1.1, "fuera_de_rango"), (float("inf"), "tipo_invalido"), (True, "tipo_invalido")],
)
def test_puntaje_en_rango_y_finito(ranking, puntaje, codigo):
    ranking["resultados"][0]["puntaje_similitud"] = puntaje
    with pytest.raises(ErrorValidacion, match="puntaje_similitud") as error:
        validar_rankings(lote(ranking))
    assert error.value.codigo == codigo


def test_estado_de_comprobacion_invalido(ranking):
    ranking["resultados"][0]["comprobaciones_requisitos"][0]["estado"] = "desconocido"
    with pytest.raises(ErrorValidacion, match=r"comprobaciones_requisitos\[0\]\.estado") as error:
        validar_rankings(lote(ranking))
    assert error.value.codigo == "categoria_invalida"


def test_posiciones_no_se_repiten_y_comienzan_en_uno(ranking):
    resultado = ranking["resultados"][0]
    ranking["resultados"].append({**resultado, **ranking["vacantes_candidatas"][1]})
    with pytest.raises(ErrorValidacion, match="posicion") as error:
        validar_rankings(lote(ranking))
    assert error.value.codigo == "duplicado"

    ranking["resultados"][0]["posicion"] = 2
    ranking["resultados"][1]["posicion"] = 3
    with pytest.raises(ErrorValidacion, match="comienzan en 1") as error:
        validar_rankings(lote(ranking))
    assert error.value.codigo == "posicion_inicial_invalida"


def test_resultado_debe_ser_candidato_en_la_version_exacta(entradas, ranking):
    _, _, solicitudes = entradas
    ranking["resultados"][0]["version_vacante"] = 2
    with pytest.raises(ErrorValidacion, match=r"resultados\[0\].*versión 2") as error:
        validar_referencias_rankings(validar_rankings(lote(ranking)), solicitudes)
    assert error.value.codigo == "referencia_inexistente"


def test_ranking_respeta_limite_de_solicitud(entradas, ranking):
    _, _, solicitudes = entradas
    solicitud = {**solicitudes[0], "limite": 1}
    resultado = ranking["resultados"][0]
    ranking["resultados"].append({**resultado, **ranking["vacantes_candidatas"][1], "posicion": 2})
    with pytest.raises(ErrorValidacion, match="límite de la solicitud") as error:
        validar_referencias_rankings(validar_rankings(lote(ranking)), validar_solicitudes(lote(solicitud)))
    assert error.value.codigo == "fuera_de_rango"


@pytest.mark.parametrize("campo", ["version_perfil", "metodo", "vacantes_candidatas", "solicitud_id"])
def test_ranking_corresponde_a_la_solicitud(entradas, ranking, campo):
    _, _, solicitudes = entradas
    cambios = {
        "version_perfil": 2,
        "metodo": "embeddings",
        "vacantes_candidatas": ranking["vacantes_candidatas"][1:],
        "solicitud_id": "solicitud_ausente",
    }
    ranking[campo] = cambios[campo]
    with pytest.raises(ErrorValidacion) as error:
        validar_referencias_rankings(validar_rankings(lote(ranking)), solicitudes)
    codigo = "referencia_inexistente" if campo == "solicitud_id" else "solicitud_incompatible"
    assert error.value.codigo == codigo


@pytest.fixture
def etiqueta(entradas):
    _, _, solicitudes = entradas
    solicitud = solicitudes[0]
    return {
        "perfil_id": solicitud["perfil_id"],
        "version_perfil": solicitud["version_perfil"],
        **solicitud["vacantes_candidatas"][0],
        "evaluador_id": "evaluador_prueba",
        "relevancia": 1,
        "justificacion": "Registro artificial de prueba.",
    }


@pytest.mark.parametrize("relevancia", [0, 1, 2])
def test_etiquetas_individuales_y_consenso(entradas, etiqueta, relevancia):
    perfiles, vacantes, _ = entradas
    etiqueta["relevancia"] = relevancia
    juicios = validar_etiquetas(lote(etiqueta, {**etiqueta, "evaluador_id": "otro_evaluador_prueba"}))
    consenso = validar_etiquetas(lote({**etiqueta, "evaluador_id": "consenso"}), consenso=True)
    validar_referencias_etiquetas(perfiles, vacantes, juicios + consenso)
    assert [e["relevancia"] for e in juicios + consenso] == [relevancia] * 3


@pytest.mark.parametrize(("relevancia", "codigo"), [(3, "fuera_de_rango"), (True, "tipo_invalido")])
def test_relevancia_invalida(etiqueta, relevancia, codigo):
    with pytest.raises(ErrorValidacion, match="relevancia") as error:
        validar_etiquetas(lote({**etiqueta, "relevancia": relevancia}))
    assert error.value.codigo == codigo


def test_duplicado_del_mismo_evaluador(etiqueta):
    with pytest.raises(ErrorValidacion, match="evaluador_id") as error:
        validar_etiquetas(lote(etiqueta, etiqueta.copy()))
    assert error.value.codigo == "duplicado"


@pytest.mark.parametrize(("evaluador_id", "consenso"), [("consenso", False), ("evaluador_prueba", True)])
def test_consenso_va_separado(etiqueta, evaluador_id, consenso):
    with pytest.raises(ErrorValidacion, match="evaluador_id") as error:
        validar_etiquetas(lote({**etiqueta, "evaluador_id": evaluador_id}), consenso=consenso)
    assert error.value.codigo == "evaluador_invalido"


def test_etiqueta_con_vacante_ausente(entradas, etiqueta):
    perfiles, vacantes, _ = entradas
    etiquetas = validar_etiquetas(lote({**etiqueta, "vacante_id": "vacante_ausente"}))
    with pytest.raises(ErrorValidacion, match=r"\.vacante_id.*vacante_ausente") as error:
        validar_referencias_etiquetas(perfiles, vacantes, etiquetas)
    assert error.value.codigo == "referencia_inexistente"


@pytest.fixture
def muestra_evaluacion(entradas, etiqueta):
    _, _, solicitudes = entradas
    candidatas = solicitudes[0]["vacantes_candidatas"][:5]
    solicitudes = validar_solicitudes(lote(
        *({**solicitud, "vacantes_candidatas": candidatas} for solicitud in solicitudes[:3])
    ))
    etiquetas = validar_etiquetas(lote(
        *({**etiqueta, **candidata, "evaluador_id": "consenso"} for candidata in candidatas)
    ), consenso=True)
    return solicitudes, etiquetas


def test_cobertura_de_evaluacion_completa(muestra_evaluacion):
    solicitudes, etiquetas = muestra_evaluacion
    validar_cobertura_evaluacion(solicitudes, etiquetas)


@pytest.mark.parametrize(
    ("caso", "codigo"),
    [
        ("etiqueta_faltante", "etiquetas_incompletas"),
        ("candidatas_distintas", "candidatas_distintas"),
        ("menos_de_cinco", "candidatas_insuficientes"),
    ],
)
def test_cobertura_de_evaluacion_incompleta(muestra_evaluacion, entradas, caso, codigo):
    solicitudes, etiquetas = muestra_evaluacion
    if caso == "etiqueta_faltante":
        etiquetas = etiquetas[1:]
    elif caso == "candidatas_distintas":
        nueva = entradas[2][0]["vacantes_candidatas"][5]
        solicitudes[1]["vacantes_candidatas"] = solicitudes[1]["vacantes_candidatas"][1:] + [nueva]
    else:
        solicitudes[0]["vacantes_candidatas"] = solicitudes[0]["vacantes_candidatas"][:4]

    with pytest.raises(ErrorValidacion, match="evaluacion.solicitudes") as error:
        validar_cobertura_evaluacion(solicitudes, etiquetas)
    assert error.value.codigo == codigo
