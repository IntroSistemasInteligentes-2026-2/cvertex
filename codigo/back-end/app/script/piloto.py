"""Orquesta una ejecución comparativa sobre un conjunto previamente revisado."""

import argparse
import json
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from platform import python_version
from sys import prefix
from time import perf_counter

from app.domain.contratos_lote import (
    METODOS,
    VERSION_ESQUEMA,
    Registro,
    leer_json,
    validar_documentos_entrada,
    validar_perfiles,
    validar_solicitudes,
    validar_vacantes,
)
from app.service.recomendacion.etiquetado_lote import exportar_plantilla_etiquetado
from app.service.recomendacion.evaluacion_lote import (
    ARCHIVOS_RANKINGS,
    K,
    clave_perfil,
    clave_vacante,
    lote,
    medir_cobertura,
    validar_diseno_comparativo,
)
from app.service.recomendacion.referencias_lote import validar_origen_perfiles
from app.service.recomendacion.requisitos_lote import VERSION_POLITICA
from app.service.recomendacion.semantico_lote import (
    CodificadorE5,
    RecomendadorSemantico,
    exportar_rankings_semanticos,
    huella_catalogo,
    preparar_consulta,
    preparar_documento,
)
from app.service.recomendacion.tfidf_lote import (
    CONFIGURACION_TFIDF,
    RecomendadorTfidf,
    exportar_rankings_tfidf,
)

ENTRADAS = ("perfiles.json", "vacantes.json", "documentos_entrada.json")
SEMILLA = 2026


def _solicitudes(perfiles: list[Registro], vacantes: list[Registro]) -> list[Registro]:
    candidatas = [dict(zip(("vacante_id", "version_vacante"), clave_vacante(v), strict=True)) for v in vacantes]
    return validar_solicitudes(lote([
        {
            "solicitud_id": f"solicitud_piloto_{indice:04d}_{metodo}",
            "perfil_id": perfil["perfil_id"], "version_perfil": perfil["version_perfil"],
            "vacantes_candidatas": candidatas, "metodo": metodo,
            "limite": K, "aplicar_filtros_excluyentes": False,
        }
        for indice, perfil in enumerate(perfiles, start=1) for metodo in METODOS
    ]))


def _verificar_orden_y_coseno(rankings: list[Registro]) -> None:
    def puntajes(ranking):
        return {clave_vacante(r): r["puntaje_similitud"] for r in ranking["resultados"]}

    base = {clave_perfil(r): puntajes(r) for r in rankings if r["metodo"] == "embeddings"}
    for ranking in rankings:
        con_requisitos = ranking["metodo"] == "embeddings_con_requisitos"
        claves_orden = []
        for resultado in ranking["resultados"]:
            incumplimientos = 0
            if con_requisitos:
                incumplimientos = sum(c["estado"] == "no_cumple" for c in resultado["comprobaciones_requisitos"])
            claves_orden.append((incumplimientos, -resultado["puntaje_similitud"], *clave_vacante(resultado)))
        if claves_orden != sorted(claves_orden):
            raise ValueError("El ranking incumple el orden esperado o su desempate versionado.")
        if con_requisitos:
            actual = puntajes(ranking)
            referencia = base[clave_perfil(ranking)]
            if any(actual[v] != referencia[v] for v in actual.keys() & referencia.keys()):
                raise ValueError("Las variantes semánticas devolvieron puntajes distintos para un mismo par.")


def _resumir_tokens(textos: list[str], codificador: CodificadorE5) -> Registro:
    longitudes = codificador.longitudes_tokens(textos)
    return {
        "maximo_observado": max(longitudes),
        "exceden_limite": sum(n > codificador.configuracion.maximo_tokens for n in longitudes),
    }


def ejecutar(datos: Path, salida: Path, *, conjunto: str, uso: str, cache_e5: Path, medir: bool = False) -> Registro:
    """Exporta rankings, solicitudes y plantilla a un directorio nuevo."""
    if salida.exists():
        raise FileExistsError(f"El directorio de salida ya existe: {salida}")
    huellas = {nombre: sha256((datos / nombre).read_bytes()).hexdigest() for nombre in ENTRADAS}
    perfiles = sorted(validar_perfiles(leer_json(datos / "perfiles.json")), key=clave_perfil)
    vacantes = sorted(validar_vacantes(leer_json(datos / "vacantes.json")), key=clave_vacante)
    documentos = validar_documentos_entrada(leer_json(datos / "documentos_entrada.json"))
    validar_origen_perfiles(perfiles, documentos)
    if not perfiles or len(vacantes) < K:
        raise ValueError("El protocolo requiere al menos un perfil y cinco vacantes.")
    if any(sha256((datos / nombre).read_bytes()).hexdigest() != huella for nombre, huella in huellas.items()):
        raise ValueError("Los archivos de entrada cambiaron durante la lectura.")
    solicitudes = _solicitudes(perfiles, vacantes)

    mediciones = {}
    proceso = None
    if medir:
        from psutil import Process

        proceso = Process()

    def observar(etapa, operacion):
        inicio = perf_counter()
        resultado = operacion()
        if proceso is not None:
            mediciones[etapa] = {
                "segundos": perf_counter() - inicio,
                "rss_bytes_al_final": proceso.memory_info().rss,
            }
        return resultado

    tfidf = observar("ajuste_tfidf", lambda: RecomendadorTfidf(vacantes))
    lexicos = observar("consultas_tfidf", lambda: tfidf.generar_rankings(perfiles, solicitudes))
    codificador = observar("carga_e5", lambda: CodificadorE5(cache_e5))
    indice = observar("indice_e5", lambda: RecomendadorSemantico(vacantes, codificador))
    semanticos = observar("consultas_e5_iniciales", lambda: indice.generar_rankings(perfiles, solicitudes))
    if medir:
        calientes = observar("consultas_e5_con_perfiles_en_cache", lambda: indice.generar_rankings(perfiles, solicitudes))
        if [r["resultados"] for r in calientes] != [r["resultados"] for r in semanticos]:
            raise ValueError("Los resultados semánticos cambiaron al repetir las consultas.")

    rankings = lexicos + semanticos
    candidatas = validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
    _verificar_orden_y_coseno(rankings)
    cobertura = medir_cobertura(candidatas, [], [])
    config = codificador.configuracion
    resumen = {
        "conjunto": conjunto, "uso": uso, "version_esquema_insumos": VERSION_ESQUEMA,
        "sha256_archivos_entrada": huellas, "sha256_catalogo_canonico": huella_catalogo(vacantes),
        "perfiles": len(perfiles), "vacantes": len(vacantes),
        "configuracion": {"tfidf": dict(CONFIGURACION_TFIDF), "e5": asdict(config), "politica": VERSION_POLITICA},
        "software": {"python": python_version(), "scikit_learn": version("scikit-learn")},
        "ejecuciones_por_metodo": {m: sum(r["metodo"] == m for r in rankings) for m in METODOS},
        "tokens_e5": {
            "perfiles": _resumir_tokens([preparar_consulta(p, config) for p in perfiles], codificador),
            "vacantes": _resumir_tokens([preparar_documento(v, config) for v in vacantes], codificador),
        },
        "mediciones": mediciones,
        "etiquetado_al_exportar": {
            "semilla": SEMILLA, "pares": cobertura["esperados"],
            "con_dos_juicios": cobertura["con_dos_juicios"], "con_consenso": cobertura["con_consenso"],
        },
    }
    salida.mkdir(parents=True)
    exportar_rankings_tfidf(salida / ARCHIVOS_RANKINGS["tfidf"], lexicos, solicitudes)
    exportar_rankings_semanticos(salida, semanticos, solicitudes)
    exportar_plantilla_etiquetado(salida / "plantilla_etiquetado.csv", perfiles, vacantes, candidatas, semilla=SEMILLA)
    for nombre, contenido in (("solicitudes_recomendacion.json", lote(solicitudes)), ("manifiesto.json", resumen)):
        (salida / nombre).write_text(
            json.dumps(contenido, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n",
        )
    return resumen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", required=True, type=Path, help="Directorio de insumos revisados.")
    parser.add_argument("--salida", required=True, type=Path, help="Directorio nuevo para la ejecución.")
    parser.add_argument("--conjunto", required=True, help="Identificador del conjunto sin datos personales.")
    parser.add_argument("--uso", required=True, choices=("desarrollo", "piloto_independiente"))
    parser.add_argument("--cache-e5", type=Path, default=Path(prefix) / "hf" / "hub")
    parser.add_argument("--medir", action="store_true", help="Mide tiempos y RSS en un conjunto autorizado.")
    args = parser.parse_args()
    try:
        resumen = ejecutar(args.datos, args.salida, conjunto=args.conjunto, uso=args.uso,
                           cache_e5=args.cache_e5, medir=args.medir)
    except (ValueError, OSError, ImportError, RuntimeError) as error:
        parser.exit(1, f"No se completó la ejecución: {error}\n")
    print(json.dumps(resumen, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
