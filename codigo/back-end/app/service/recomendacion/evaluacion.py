"""Validación y evaluación de rankings versionados de CVertex."""

from collections import Counter
from math import log2
from pathlib import Path
from statistics import mean

from app.domain.evaluacion_dto import CambioRankingDTO, MetricaPerfilDTO, ResumenMetricasDTO

from .contratos import (
    METODOS,
    VERSION_ESQUEMA,
    ErrorValidacion,
    Registro,
    leer_json,
    validar_etiquetas,
    validar_perfiles,
    validar_rankings,
    validar_solicitudes,
    validar_vacantes,
)
from .referencias import (
    validar_referencias_etiquetas,
    validar_referencias_rankings,
    validar_referencias_solicitudes,
)

K = 5
ARCHIVOS_RANKINGS = {
    "tfidf": "rankings_tfidf.json",
    "embeddings": "rankings_semanticos.json",
    "embeddings_con_requisitos": "rankings_con_requisitos.json",
}
Clave = tuple[str, int]
Par = tuple[Clave, Clave]
Candidatas = dict[Clave, tuple[Clave, ...]]


def lote(registros: list[Registro]) -> Registro:
    """Envuelve registros conforme al esquema vigente."""
    return {"version_esquema": VERSION_ESQUEMA, "registros": registros}


def clave_perfil(registro: Registro) -> Clave:
    return registro["perfil_id"], registro["version_perfil"]


def clave_vacante(registro: Registro) -> Clave:
    return registro["vacante_id"], registro["version_vacante"]


def _par(registro: Registro) -> Par:
    return clave_perfil(registro), clave_vacante(registro)


def cargar_rankings(directorio: str | Path) -> list[Registro]:
    """Carga los archivos de los tres métodos y verifica su método declarado."""
    raiz = Path(directorio)
    rankings = []
    for metodo, nombre in ARCHIVOS_RANKINGS.items():
        archivo = raiz / nombre
        registros = validar_rankings(leer_json(archivo))
        if any(registro["metodo"] != metodo for registro in registros):
            raise ErrorValidacion("metodo_incompatible", str(archivo), f"Se esperaba el método {metodo}.")
        rankings.extend(registros)
    return rankings


def cargar_etiquetas(
    ruta: str | Path, perfiles: list[Registro], vacantes: list[Registro], *, consenso: bool = False
) -> list[Registro]:
    """Carga juicios humanos y comprueba la estructura y las referencias exactas."""
    registros = validar_etiquetas(leer_json(ruta), consenso=consenso)
    validar_referencias_etiquetas(perfiles, vacantes, registros)
    return registros


def validar_diseno_comparativo(
    perfiles: list[Registro],
    vacantes: list[Registro],
    solicitudes: list[Registro],
    rankings: list[Registro],
) -> Candidatas:
    """Comprueba igualdad de candidatas, cobertura de métodos y top 5 válido."""
    validar_perfiles(lote(perfiles))
    validar_vacantes(lote(vacantes))
    validar_solicitudes(lote(solicitudes))
    validar_rankings(lote(rankings))
    validar_referencias_solicitudes(perfiles, vacantes, solicitudes)
    validar_referencias_rankings(rankings, solicitudes)
    perfiles_esperados = {clave_perfil(perfil) for perfil in perfiles}
    if not perfiles_esperados:
        raise ErrorValidacion("perfiles_insuficientes", "evaluacion.perfiles", "Se necesita al menos un perfil.")

    esperadas = {(perfil, metodo) for perfil in perfiles_esperados for metodo in METODOS}
    solicitudes_vistas = set()
    candidatas = {}
    por_solicitud = {}
    for solicitud in solicitudes:
        perfil = clave_perfil(solicitud)
        clave = perfil, solicitud["metodo"]
        ruta = f"solicitudes.{solicitud['solicitud_id']}"
        if clave in solicitudes_vistas:
            raise ErrorValidacion("solicitud_duplicada", ruta, "Se requiere una solicitud por perfil y método.")
        solicitudes_vistas.add(clave)
        if solicitud["limite"] != K or solicitud["aplicar_filtros_excluyentes"]:
            raise ErrorValidacion("solicitud_no_comparable", ruta, "Se requiere límite 5 y filtros desactivados.")
        referencias = tuple(clave_vacante(v) for v in solicitud["vacantes_candidatas"])
        if len(referencias) < K:
            raise ErrorValidacion("candidatas_insuficientes", ruta, "Se requieren al menos cinco candidatas.")
        if candidatas.setdefault(perfil, referencias) != referencias:
            raise ErrorValidacion("candidatas_distintas", ruta, "Los métodos deben compartir candidatas y orden.")
        por_solicitud[solicitud["solicitud_id"]] = referencias
    ausentes = esperadas - solicitudes_vistas
    if ausentes:
        raise ErrorValidacion("metodos_incompletos", "solicitudes", f"Falta la combinación {min(ausentes)}.")

    ranking_visto = set()
    for ranking in rankings:
        solicitud_id = ranking["solicitud_id"]
        ruta = f"rankings.{ranking['ejecucion_id']}"
        if solicitud_id in ranking_visto:
            raise ErrorValidacion("ranking_duplicado", ruta, "Se requiere un ranking por solicitud.")
        ranking_visto.add(solicitud_id)
        if tuple(clave_vacante(v) for v in ranking["vacantes_candidatas"]) != por_solicitud[solicitud_id]:
            raise ErrorValidacion("candidatas_distintas", ruta, "El orden de candidatas debe coincidir con la solicitud.")
        resultados = ranking["resultados"]
        if len(resultados) != K:
            raise ErrorValidacion("resultados_insuficientes", ruta, "Se requieren exactamente cinco resultados.")
        if [resultado["posicion"] for resultado in resultados] != list(range(1, K + 1)):
            raise ErrorValidacion("posiciones_invalidas", ruta, "Se requieren las posiciones consecutivas 1 a 5.")
    faltantes = por_solicitud.keys() - ranking_visto
    if faltantes:
        raise ErrorValidacion("rankings_incompletos", "rankings", f"Falta el ranking de {min(faltantes)}.")

    return candidatas


def medir_cobertura(
    candidatas: Candidatas, juicios: list[Registro], consenso: list[Registro]
) -> Registro:
    """Mide cobertura global y por perfil, incluidos pares pendientes."""
    validar_etiquetas(lote(juicios))
    validar_etiquetas(lote(consenso), consenso=True)
    esperados = {(perfil, vacante) for perfil, referencias in candidatas.items() for vacante in referencias}
    conteos = Counter(_par(registro) for registro in juicios)
    resueltos = {_par(registro) for registro in consenso}
    fuera = (conteos.keys() | resueltos) - esperados
    if fuera:
        raise ErrorValidacion("etiqueta_fuera_del_diseno", "etiquetas", f"El par {min(fuera)} no pertenece al diseño.")
    excedidos = [par for par, cantidad in conteos.items() if cantidad > 2]
    if excedidos:
        raise ErrorValidacion("juicios_excedidos", "juicios", f"El par {min(excedidos)} tiene más de dos juicios.")

    con_dos_juicios = {par for par, cantidad in conteos.items() if cantidad == 2}
    por_perfil = [
        {
            "perfil_id": perfil[0],
            "version_perfil": perfil[1],
            "esperados": len(referencias),
            "con_dos_juicios": sum((perfil, v) in con_dos_juicios for v in referencias),
            "con_consenso": sum((perfil, v) in resueltos for v in referencias),
        }
        for perfil, referencias in sorted(candidatas.items())
    ]
    return {
        "esperados": len(esperados),
        "con_dos_juicios": len(con_dos_juicios),
        "con_consenso": len(resueltos),
        "faltantes_juicios": sorted(esperados - con_dos_juicios),
        "faltantes_consenso": sorted(esperados - resueltos),
        "por_perfil": por_perfil,
        "completa": bool(esperados) and esperados == con_dos_juicios == resueltos,
    }


def _validar_ganancias(ganancias: list[int]) -> None:
    if len(ganancias) < K:
        raise ErrorValidacion("ganancias_insuficientes", "ganancias", "Se requieren cinco ganancias como mínimo.")
    if any(type(ganancia) is not int or ganancia not in (0, 1, 2) for ganancia in ganancias):
        raise ErrorValidacion("ganancia_invalida", "ganancias", "Se requieren etiquetas enteras 0, 1 y 2.")


def precision_at_5(ganancias: list[int]) -> float:
    """Cuenta únicamente las ganancias 2 en las primeras cinco posiciones."""
    _validar_ganancias(ganancias)
    return sum(ganancia == 2 for ganancia in ganancias[:K]) / K


def dcg_at_5(ganancias: list[int]) -> float:
    """Aplica ganancia lineal y descuento logarítmico a las cinco posiciones."""
    _validar_ganancias(ganancias)
    return sum(ganancia / log2(posicion + 1) for posicion, ganancia in enumerate(ganancias[:K], start=1))


def ndcg_at_5(ganancias: list[int], ganancias_candidatas: list[int]) -> float:
    """Normaliza con el ideal obtenido de todas las candidatas."""
    dcg = dcg_at_5(ganancias)
    _validar_ganancias(ganancias_candidatas)
    if Counter(ganancias[:K]) - Counter(ganancias_candidatas):
        raise ErrorValidacion("ganancias_incompatibles", "ganancias", "El ranking debe usar ganancias de sus candidatas.")
    ideal = dcg_at_5(sorted(ganancias_candidatas, reverse=True))
    return dcg / ideal if ideal else 0.0


def comparar_metricas(
    perfiles: list[Registro],
    vacantes: list[Registro],
    solicitudes: list[Registro],
    rankings: list[Registro],
    juicios: list[Registro],
    consenso: list[Registro],
) -> list[Registro]:
    """Calcula métricas por perfil y método solamente con el etiquetado completo."""
    candidatas = validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
    cobertura = medir_cobertura(candidatas, juicios, consenso)
    if not cobertura["completa"]:
        raise ErrorValidacion("cobertura_incompleta", "etiquetas", "Cada par necesita dos juicios y consenso.")

    relevancias = {_par(registro): registro["relevancia"] for registro in consenso}
    votos: dict[Par, set[int]] = {}
    for juicio in juicios:
        votos.setdefault(_par(juicio), set()).add(juicio["relevancia"])
    for par, valores in votos.items():
        if len(valores) == 1 and relevancias[par] not in valores:
            raise ErrorValidacion("consenso_incompatible", "consenso", f"El par {par} tiene dos juicios coincidentes.")

    metricas = []
    for ranking in rankings:
        perfil = clave_perfil(ranking)
        top = [relevancias[(perfil, clave_vacante(r))] for r in ranking["resultados"]]
        todas = [relevancias[(perfil, vacante)] for vacante in candidatas[perfil]]
        metricas.append(MetricaPerfilDTO(
            perfil_id=perfil[0],
            version_perfil=perfil[1],
            metodo=ranking["metodo"],
            precision_at_5=precision_at_5(top),
            ndcg_at_5=ndcg_at_5(top, todas),
            sin_ganancia_ideal=not any(todas),
        ).model_dump(mode="json"))
    return metricas


def resumir_metricas(
    metricas: list[Registro], candidatas: Candidatas, conjunto_evaluacion_id: str
) -> list[Registro]:
    """Construye el resumen por método con los campos acordados en el plan."""
    return [
        ResumenMetricasDTO(
            metodo=metodo,
            k=K,
            precision_at_5=mean(fila["precision_at_5"] for fila in filas),
            ndcg_at_5=mean(fila["ndcg_at_5"] for fila in filas),
            numero_perfiles_evaluados=len(candidatas),
            numero_pares_etiquetados=sum(len(referencias) for referencias in candidatas.values()),
            politica_ganancia="lineal_0_1_2",
            politica_sin_relevantes="ndcg_cero",
            conjunto_evaluacion_id=conjunto_evaluacion_id,
        ).model_dump(mode="json")
        for metodo in METODOS
        if (filas := [fila for fila in metricas if fila["metodo"] == metodo])
    ]


def analizar_cambios(rankings: list[Registro], consenso: list[Registro] | None = None) -> list[Registro]:
    """Compara ambos rankings semánticos de un diseño previamente validado."""
    por_perfil = {
        (clave_perfil(ranking), ranking["metodo"]): ranking["resultados"] for ranking in rankings
    }
    relevancias = {_par(etiqueta): etiqueta["relevancia"] for etiqueta in consenso or []}
    cambios = []
    for perfil, metodo in sorted(por_perfil):
        if metodo != "embeddings":
            continue
        originales = {clave_vacante(r): r for r in por_perfil[(perfil, metodo)]}
        ajustados = {
            clave_vacante(r): r for r in por_perfil[(perfil, "embeddings_con_requisitos")]
        }
        for vacante in sorted(originales.keys() | ajustados.keys()):
            antes = originales.get(vacante)
            despues = ajustados.get(vacante)
            origen = antes["posicion"] if antes is not None else None
            destino = despues["posicion"] if despues is not None else None
            if origen == destino:
                continue

            delta = None
            if origen is None:
                movimiento = "entra"
            elif destino is None:
                movimiento = "sale"
            else:
                delta = destino - origen
                movimiento = "sube" if delta < 0 else "baja"

            observado = despues if despues is not None else antes
            comprobaciones = observado["comprobaciones_requisitos"]
            relevancia = relevancias.get((perfil, vacante))
            cambios.append(CambioRankingDTO(
                perfil_id=perfil[0],
                version_perfil=perfil[1],
                vacante_id=vacante[0],
                version_vacante=vacante[1],
                posicion_embeddings=origen,
                posicion_con_requisitos=destino,
                movimiento=movimiento,
                delta_posicion=delta,
                puntaje_similitud=observado["puntaje_similitud"],
                incumplimientos=[fila for fila in comprobaciones if fila["estado"] == "no_cumple"],
                sin_evidencia=[fila for fila in comprobaciones if fila["estado"] == "sin_evidencia"],
                relevancia_consenso=relevancia,
            ).model_dump(mode="json"))
    return cambios


def registros_errores_requisitos(cambios: list[Registro]) -> list[Registro]:
    """Genera casos cualitativos respaldados por las etiquetas de consenso."""
    errores = []
    for cambio in cambios:
        tipo = cambio["movimiento"]
        relevancia = cambio["relevancia_consenso"]
        if tipo == "sale" and relevancia == 2 and cambio["incumplimientos"]:
            categoria = "vacante_relevante_desplazada"
            descripcion = "Una vacante muy pertinente salió del top 5 y registra incumplimientos comprobados."
            accion = "Revisar la influencia del incumplimiento en este caso."
        elif tipo == "entra" and relevancia == 0 and not cambio["incumplimientos"]:
            categoria = "vacante_poco_pertinente_favorecida"
            descripcion = "Una vacante sin pertinencia según el consenso entró al top 5 con cero incumplimientos comprobados."
            accion = "Revisar la interacción entre la pertinencia profesional y la evidencia de requisitos."
        else:
            continue
        errores.append({
            "caso_id": f"caso_requisitos_{len(errores) + 1:03d}",
            **{k: cambio[k] for k in ("perfil_id", "version_perfil", "vacante_id", "version_vacante")},
            "metodo": "embeddings_con_requisitos",
            "tipo_error": categoria,
            "descripcion": descripcion,
            "accion_propuesta": accion,
        })
    return errores
