import json

import pytest

from app.domain.contratos_lote import ErrorValidacion, VERSION_ESQUEMA, validar_perfiles, validar_vacantes
from app.service.recomendacion.evaluacion_lote import lote
from app.script.muestra_externa import preparar_revision

FUENTE = "fuente-de-prueba"
TEXTO_PERFIL = (
    "Diseño tableros operativos para áreas de negocio, reviso incidencias de datos y preparo reportes. "
    "Documenté procesos de consolidación de indicadores para equipos de operaciones y mantuve consultas analíticas."
)
TEXTO_VACANTE = (
    "El equipo analiza inventarios y controla la operación de pedidos. La vacante incluye el seguimiento "
    "de entregas, la documentación del catálogo y la comunicación de resultados al equipo de compras."
)


def perfil(indice, **cambios):
    return {
        "perfil_id": f"cand_{indice:05d}", "version_perfil": 2, "fila_origen": indice, "fuente_dataset": FUENTE,
        "categoria_perfil": "INFORMATION-TECHNOLOGY", "cargo_objetivo": "Analista de operaciones",
        "texto_perfil": TEXTO_PERFIL, "habilidades": [" Python ", "python", "SQL"],
        "experiencia_meses": 0, "tipo_dato": "dataset", **cambios,
    }


def vacante():
    return {
        "vacante_id": "100", "version_vacante": 3, "fuente_dataset": FUENTE, "categoria_vacante": "SALES",
        "cargo": "Analista de compras", "texto_vacante": TEXTO_VACANTE, "modalidad": "no_especificado",
        "habilidades_requeridas": ["Compras", "Excel"], "experiencia_minima_meses": 24,
        "fecha_consulta": None, "fuente_url": None, "ubicacion": None, "tipo_dato": "dataset",
    }


def escribir(ruta, *filas):
    ruta.write_text(json.dumps({**lote(list(filas)), "fuente_dataset": FUENTE}), encoding="utf-8")
    return ruta


def test_propuestas_reproducibles_preservan_referencias_sin_inventar_campos(tmp_path):
    perfiles = escribir(tmp_path / "perfiles.json", perfil(1))
    vacantes = escribir(tmp_path / "vacantes.json", vacante())
    bytes_entrada = perfiles.read_bytes(), vacantes.read_bytes()
    salida = tmp_path / "primera"
    copia = tmp_path / "segunda"
    informe = preparar_revision(perfiles, vacantes, salida)
    assert informe == preparar_revision(perfiles, vacantes, copia)
    assert (perfiles.read_bytes(), vacantes.read_bytes()) == bytes_entrada
    for archivo in salida.iterdir():
        assert archivo.read_bytes() == (copia / archivo.name).read_bytes()

    manifiesto = (salida / "manifiesto_revision.json").read_text(encoding="utf-8")
    registros = json.loads(manifiesto)["lotes"]
    p = registros["perfiles"]["candidatos"][0]
    v = registros["vacantes"]["candidatos"][0]
    assert p["origen"] == {"indice_en_json": 0, "id_original": "cand_00001", "version_original": 2, "fila_origen": 1}
    assert p["habilidades_distintas_en_fuente"] == 2
    assert p["propuesta_parcial"]["version_perfil"] == 2
    assert v["propuesta_parcial"]["version_vacante"] == 3
    assert p["propuesta_parcial"]["experiencia_meses"] is None
    assert p["propuesta_parcial"]["ubicaciones_preferidas"] == []
    assert v["propuesta_parcial"]["experiencia_minima_meses"] is None
    assert v["propuesta_parcial"]["fuente_url"] is None and v["propuesta_parcial"]["fecha_consulta"] is None
    assert TEXTO_PERFIL not in manifiesto and TEXTO_VACANTE not in manifiesto
    for tipo, candidato, validar in (("perfiles", p, validar_perfiles), ("vacantes", v, validar_vacantes)):
        propuesto = candidato["propuesta_parcial"]
        assert "tipo_dato" not in propuesto and "documento_id" not in propuesto
        assert candidato["aprobado_por_persona"] is False
        assert informe["lotes"][tipo]["aptos_para_recomendacion"] == 0
        with pytest.raises(ErrorValidacion):
            validar(lote([propuesto]))
    assert set(p.name for p in salida.iterdir()) == {"manifiesto_revision.json", "informe_agregado.json"}
    with pytest.raises(FileExistsError):
        preparar_revision(perfiles, vacantes, salida)


def test_descarta_contacto_contaminacion_y_duplicados_sin_exponer_el_texto(tmp_path):
    perfiles = escribir(
        tmp_path / "perfiles.json", perfil(1), perfil(2, texto_perfil=TEXTO_PERFIL + " mensual"), perfil(3),
        perfil(4, texto_perfil=TEXTO_PERFIL + " contacto@example.invalid"),
        perfil(5, experiencia_texto="Minimum qualifications: must have a degree."),
        perfil(6, habilidades=["SQL", " sql "]),
    )
    vacantes = escribir(tmp_path / "vacantes.json", vacante())
    salida = tmp_path / "salida"
    informe = preparar_revision(perfiles, vacantes, salida)["lotes"]["perfiles"]
    assert informe["seleccionados_para_revision"] == 1
    assert informe["exclusiones"] == {
        "duplicado_exacto_o_id": 1, "posible_identificador_personal": 1,
        "posible_contaminacion_perfil": 1, "habilidades_insuficientes": 1, "casi_duplicado": 1,
    }
    for archivo in salida.iterdir():
        assert "contacto@example.invalid" not in archivo.read_text(encoding="utf-8")


@pytest.mark.parametrize("datos", [[], {"version_esquema": "0.9", "registros": []}, {"version_esquema": VERSION_ESQUEMA}])
def test_rechaza_contenedores_incompatibles(datos, tmp_path):
    perfiles = tmp_path / "perfiles.json"
    perfiles.write_text(json.dumps(datos), encoding="utf-8")
    salida = tmp_path / "salida"
    with pytest.raises(ValueError, match="contenedor histórico"):
        preparar_revision(perfiles, tmp_path / "vacantes.json", salida)
    assert not salida.exists()
