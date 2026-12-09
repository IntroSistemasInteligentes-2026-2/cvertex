import json
from copy import deepcopy
from dataclasses import asdict

import pytest

from app.service.recomendacion.contratos import VERSION_ESQUEMA
from app.service.recomendacion.entradas_externas import diagnosticar_archivo, diagnosticar_documento


def lote(*registros):
    return {"version_esquema": VERSION_ESQUEMA, "registros": list(registros)}


@pytest.fixture
def perfil():
    return {
        "perfil_id": "perfil_prueba_01",
        "version_perfil": 1,
        "documento_id": "fuente_prueba_01",
        "texto_perfil": "Diseña procesos repetibles con Python.",
        "habilidades": ["python"],
        "experiencia_meses": None,
        "ubicaciones_preferidas": [],
        "modalidades_preferidas": [],
        "tipo_dato": "ficticio",
    }


@pytest.fixture
def vacante():
    return {
        "vacante_id": "vacante_prueba_01",
        "version_vacante": 1,
        "cargo": "Analista de prueba",
        "texto_vacante": "Automatiza reportes con Python.",
        "habilidades_requeridas": ["python"],
        "experiencia_minima_meses": 0,
        "ubicacion": None,
        "modalidad": "no_especificado",
        "fuente_url": None,
        "fecha_consulta": "2026-01-01",
        "tipo_dato": "ficticio",
    }


def hallazgos(informe):
    return {(i.indice, i.campo, i.codigo, i.severidad) for i in informe.incidencias}


def test_lote_conforme_y_referencia_de_origen_verificada(perfil):
    documentos = lote({
        "documento_id": perfil["documento_id"],
        "origen": "texto",
        "archivo_uri": None,
        "texto_entrada": "Evidencia sintética.",
        "tipo_dato": "ficticio",
    })
    informe = diagnosticar_documento(lote(perfil), "perfiles", documentos_entrada=documentos)
    assert informe.formato == "contenedor"
    assert informe.contrato_conforme
    assert informe.incidencias == ()
    assert informe.resumen()["experiencia"] == {"desconocida": 1}


@pytest.mark.parametrize("tipo", ["perfiles", "vacantes"])
def test_listas_externas_permiten_diagnostico_sin_ser_conformes(tipo, perfil, vacante):
    informe = diagnosticar_documento([perfil if tipo == "perfiles" else vacante], tipo)
    assert informe.formato == "lista_externa"
    assert informe.cantidad_registros == 1
    assert not informe.contrato_conforme
    assert (None, "$", "contenedor_ausente", "error") in hallazgos(informe)


def test_perfil_externo_acumula_errores_y_alertas_en_la_misma_fila():
    entrada = {
        "perfil_id": "perfil_prueba_externa",
        "habilidades": ["Implementé una tarea", "python", 4],
        "experiencia_meses": 0,
        "tipo_dato": None,
        "ubicaciones_preferidas": [],
        "modalidades_preferidas": ["no_admitida"],
        "educacion_texto": "Degree required, any accredited university.",
        "experiencia_texto": "At least five years of experience.",
    }
    informe = diagnosticar_documento(entrada, "perfiles", conjunto="muestra_prueba")
    assert informe.formato == "objeto_individual"
    assert informe.cantidad_registros == 1
    assert informe.estados_experiencia == {"cero": 1}
    assert hallazgos(informe) == {
        (None, "$", "contenedor_ausente", "error"),
        (0, "version_perfil", "campo_ausente", "error"),
        (0, "documento_id", "campo_ausente", "error"),
        (0, "texto_perfil", "campo_ausente", "error"),
        (0, "habilidades[2]", "tipo_invalido", "error"),
        (0, "modalidades_preferidas[0]", "categoria_invalida", "error"),
        (0, "tipo_dato", "tipo_invalido", "error"),
        (0, "educacion_texto", "posible_requisito_vacante", "advertencia"),
        (0, "experiencia_texto", "posible_requisito_vacante", "advertencia"),
        (0, "experiencia_meses", "experiencia_sin_periodos", "revision"),
        (0, "habilidades[0]", "habilidad_posible_frase", "advertencia"),
    }
    registros = [i for i in informe.incidencias if i.indice == 0]
    assert {i.identificador for i in registros} == {"registro_00001"}
    assert all(i.conjunto == "muestra_prueba" and i.version is None for i in registros)


@pytest.mark.parametrize(
    ("entrada", "formato", "esperados"),
    [
        (None, "raiz_invalida", {"$": "tipo_invalido"}),
        ({"version_esquema": "2.0.0"}, "contenedor",
         {"version_esquema": "version_esquema_no_admitida", "registros": "campo_ausente"}),
        ({"registros": None}, "contenedor", {"version_esquema": "campo_ausente", "registros": "tipo_invalido"}),
    ],
)
def test_contenedores_malformados(entrada, formato, esperados):
    informe = diagnosticar_documento(entrada, "perfiles")
    assert informe.formato == formato
    assert not informe.contrato_conforme
    assert informe.cantidad_registros == 0
    assert {i.campo: i.codigo for i in informe.incidencias} == esperados


def test_contenedor_de_version_incompatible_conserva_diagnostico_de_las_filas(perfil):
    informe = diagnosticar_documento({"version_esquema": "2.0.0", "registros": [perfil, None]}, "perfiles")
    assert informe.cantidad_registros == 2
    assert (None, "version_esquema", "version_esquema_no_admitida", "error") in hallazgos(informe)
    assert (1, "$", "tipo_invalido", "error") in hallazgos(informe)


@pytest.mark.parametrize(("tipo", "version"), [("perfiles", "version_perfil"), ("vacantes", "version_vacante")])
def test_versiones_coexisten_y_solo_se_rechaza_la_clave_repetida(tipo, version, perfil, vacante):
    original = perfil if tipo == "perfiles" else vacante
    nueva = {**original, version: 2}
    informe = diagnosticar_documento(lote(original, nueva), tipo)
    assert informe.contrato_conforme
    informe = diagnosticar_documento(lote(original, nueva, original), tipo)
    (duplicado,) = [i for i in informe.incidencias if i.codigo == "duplicado"]
    assert (duplicado.indice, duplicado.identificador, duplicado.version) == (2, "registro_00001", 1)
    assert not informe.contrato_conforme


def test_referencia_faltante_cuando_se_proporciona_lote_de_origen(perfil):
    sin_lote = diagnosticar_documento(lote(perfil), "perfiles")
    assert sin_lote.contrato_conforme
    assert (0, "documento_id", "origen_no_verificado", "revision") in hallazgos(sin_lote)
    con_lote = diagnosticar_documento(lote(perfil), "perfiles", documentos_entrada=lote())
    assert not con_lote.contrato_conforme
    assert (0, "documento_id", "referencia_inexistente", "error") in hallazgos(con_lote)
    lote_invalido = diagnosticar_documento(lote(perfil), "perfiles", documentos_entrada=[])
    assert (None, "documentos_entrada", "tipo_invalido", "error") in hallazgos(lote_invalido)


def test_vacantes_reportan_fecha_invalida_y_procedencia_ausente(vacante):
    casos = [
        {**vacante, "version_vacante": 1, "tipo_dato": "real"},
        {**vacante, "version_vacante": 2, "tipo_dato": "real", "fecha_consulta": None},
        {**vacante, "version_vacante": 3, "tipo_dato": "dataset", "fecha_consulta": None},
        {**vacante, "version_vacante": 4, "tipo_dato": "real", "fecha_consulta": "2026-02-30",
         "fuente_url": "https://example.invalid/prueba"},
    ]
    informe = diagnosticar_documento(lote(*casos), "vacantes")
    assert hallazgos(informe) == {
        (0, "fuente_url", "valor_invalido", "error"),
        (1, "fecha_consulta", "tipo_invalido", "error"),
        (1, "fuente_url", "valor_invalido", "error"),
        (2, "fecha_consulta", "tipo_invalido", "error"),
        (2, "tipo_dato", "categoria_invalida", "error"),
        (2, "fuente_url", "procedencia_por_confirmar", "revision"),
        (3, "fecha_consulta", "fecha_invalida", "error"),
    }


def test_meses_ausentes_nulos_cero_invalidos_y_atipicos(vacante):
    variantes = [
        {**vacante, "experiencia_minima_meses": None},
        {**vacante, "texto_vacante": "At least two years of experience are required."},
        {**vacante, "experiencia_minima_meses": 240},
        {**vacante, "experiencia_minima_meses": False},
        {k: v for k, v in vacante.items() if k != "experiencia_minima_meses"},
    ]
    registros = [{**v, "version_vacante": i + 1} for i, v in enumerate(variantes)]
    informe = diagnosticar_documento(lote(*registros), "vacantes")
    assert informe.resumen()["experiencia"] == {
        "ausente": 1, "desconocida": 1, "cero": 1, "positiva": 1, "invalida": 1,
    }
    assert hallazgos(informe) == {
        (1, "experiencia_minima_meses", "cero_frente_a_minimo_textual", "advertencia"),
        (2, "experiencia_minima_meses", "experiencia_atipica", "advertencia"),
        (3, "experiencia_minima_meses", "tipo_invalido", "error"),
        (4, "experiencia_minima_meses", "campo_ausente", "error"),
    }
    assert diagnosticar_documento(lote(registros[2]), "vacantes").contrato_conforme


def test_cero_distingue_un_rango_obligatorio_de_un_minimo_explicito_de_cero(vacante):
    exige = {**vacante, "texto_vacante": "Three to five years of relevant professional experience are required."}
    sin_minimo = {**vacante, "version_vacante": 2, "texto_vacante": "Minimum of 0 years of experience."}
    informe = diagnosticar_documento(lote(exige, sin_minimo), "vacantes")
    assert informe.contrato_conforme
    assert hallazgos(informe) == {
        (0, "experiencia_minima_meses", "cero_frente_a_minimo_textual", "advertencia"),
    }


def test_periodos_solapados_y_periodo_abierto_sin_inferir_meses(perfil):
    perfil["periodos_laborales"] = [
        {"inicio": "2023-01", "fin": "2024-01"},
        {"inicio": "2023-07", "fin": "2024-03"},
        {"inicio": "2023-11", "fin": "presente"},
        {"inicio": "2024-04", "fin": "2024-08"},
    ]
    original = deepcopy(perfil)
    informe = diagnosticar_documento(lote(perfil), "perfiles")
    assert informe.contrato_conforme
    assert (0, "periodos_laborales[1]", "periodos_solapados", "advertencia") in hallazgos(informe)
    assert (0, "periodos_laborales[2].fin", "periodo_abierto_sin_corte", "revision") in hallazgos(informe)
    assert (0, "periodos_laborales[2]", "posible_solapamiento_abierto", "advertencia") in hallazgos(informe)
    assert informe.estados_experiencia == {"desconocida": 1}
    assert perfil == original


def test_periodos_contiguos_con_corte_explicito_no_se_solapan(perfil):
    perfil.update(
        periodos_laborales=[
            {"inicio": "2024-01-01", "fin": "2024-07-01"},
            {"inicio": "2024-07-01", "fin": None},
        ],
        fecha_corte="2025-02-01",
    )
    informe = diagnosticar_documento(lote(perfil), "perfiles")
    assert [i.codigo for i in informe.incidencias] == ["origen_no_verificado"]
    assert informe.estados_experiencia == {"desconocida": 1}


def test_periodos_invalidos_y_corte_invalido_se_senalan_para_revision(perfil):
    perfil.update(
        periodos_laborales=[
            {"inicio": "2024-03"},
            {"inicio": "2024-03", "fin": "2024-02"},
            {"inicio": "2024-02-30", "fin": None},
            {"inicio": "2024-03", "fin": {}},
        ],
        fecha_corte="desconocida",
    )
    informe = diagnosticar_documento(lote(perfil), "perfiles")
    assert informe.contrato_conforme
    assert hallazgos(informe) == {
        (0, "fecha_corte", "fecha_corte_invalida", "revision"),
        (0, "periodos_laborales[0]", "periodo_incompleto", "revision"),
        (0, "periodos_laborales[1]", "periodo_invalido", "revision"),
        (0, "periodos_laborales[2].fin", "periodo_abierto_sin_corte", "revision"),
        (0, "periodos_laborales[2]", "periodo_invalido", "revision"),
        (0, "periodos_laborales[3]", "periodo_invalido", "revision"),
        (0, "documento_id", "origen_no_verificado", "revision"),
    }


def test_heuristicas_de_texto_no_rechazan_ni_reescriben_perfil(perfil):
    perfil.update(
        educacion_texto="A degree required by the vacancy must be verified.",
        experiencia_texto="Al menos tres años en tareas de análisis.",
        habilidades=["Administración de herramientas de seguimiento para tareas con varios equipos técnicos"],
    )
    original = deepcopy(perfil)
    informe = diagnosticar_documento(lote(perfil), "perfiles")
    assert informe.contrato_conforme
    assert informe.resumen()["por_severidad"] == {"advertencia": 3, "revision": 1}
    assert perfil == original
    assert informe.estados_experiencia == {"desconocida": 1}


@pytest.mark.parametrize(
    ("contenido", "codigo"),
    [(b"{", "json_invalido"), (b"\xff", "codificacion_invalida"), (None, "lectura_fallida")],
)
def test_error_de_lectura_oculta_ruta_y_contenido(tmp_path, contenido, codigo):
    ruta = tmp_path / "IDENTIFICADOR_PRIVADO.json"
    if contenido is not None:
        ruta.write_bytes(contenido)
    informe = diagnosticar_archivo(ruta, "perfiles")
    assert informe.formato == "no_legible"
    assert not informe.contrato_conforme
    assert informe.resumen()["por_codigo"] == {codigo: 1}
    assert "IDENTIFICADOR_PRIVADO" not in repr(informe)


def test_archivo_determinista_sin_datos_personales_y_sin_escritura(tmp_path, perfil):
    datos_privados = ("NOMBRE_PRIVADO_PRUEBA", "contacto@example.invalid", "TEXTO_PRIVADO_PRUEBA", "DOCUMENTO_PRIVADO")
    perfil.update(
        perfil_id=datos_privados[0],
        documento_id=datos_privados[3],
        texto_perfil=datos_privados[2],
        habilidades=[f"Implemented {datos_privados[1]}"],
    )
    ruta = tmp_path / f"{datos_privados[0]}.json"
    original = json.dumps(lote(perfil, perfil), ensure_ascii=False).encode("utf-8")
    ruta.write_bytes(original)
    kwargs = {"conjunto": "muestra_local", "documentos_entrada": lote()}
    primero = diagnosticar_archivo(ruta, "perfiles", **kwargs)
    segundo = diagnosticar_archivo(ruta, "perfiles", **kwargs)
    serializado = json.dumps(asdict(primero), ensure_ascii=False)
    assert primero == segundo
    assert primero.resumen()["por_codigo"] == {
        "habilidad_posible_frase": 2, "referencia_inexistente": 2, "duplicado": 1,
    }
    assert all(valor not in serializado for valor in datos_privados)
    assert {i.identificador for i in primero.incidencias} == {"registro_00001"}
    assert ruta.read_bytes() == original
