"""Baseline léxica de CVertex con un ajuste de TF-IDF por catálogo."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from types import MappingProxyType
from unicodedata import normalize
from uuid import uuid4

from sklearn.feature_extraction.text import TfidfVectorizer

from app.domain.enums_recomendacion import MetodoRecomendacion
from app.domain.recomendacion_dto import RankingDTO, ResultadoRankingDTO, VacanteRefDTO

from .contratos import (
    VERSION_ESQUEMA,
    ErrorValidacion,
    Registro,
    validar_perfiles,
    validar_rankings,
    validar_solicitudes,
    validar_vacantes,
)
from .referencias import validar_referencias_rankings
from .requisitos import VERSION_POLITICA, comprobar_requisitos

VERSION_MODELO = "tfidf_v1"
PATRON_TOKENS = r"(?u)(?<!\w)(?:c\+\+|c#|\.net|node\.js)(?!\w)|\b\w\w+\b"
CONFIGURACION_TFIDF = MappingProxyType({
    "analyzer": "word",
    "token_pattern": PATRON_TOKENS,
    "ngram_range": (1, 1),
    "lowercase": True,
    "strip_accents": None,
    "stop_words": None,
    "min_df": 1,
    "max_df": 1.0,
    "norm": "l2",
    "use_idf": True,
    "smooth_idf": True,
    "sublinear_tf": False,
    "binary": False,
})


def _normalizar_texto(texto: str) -> str:
    return " ".join(normalize("NFC", texto).split())


def texto_para_perfil(perfil: Registro) -> str:
    """Prepara la consulta antes de la conversión a minúsculas del vectorizador."""
    return _normalizar_texto(perfil["texto_perfil"])


def texto_para_vacante(vacante: Registro) -> str:
    """Prepara una vacante concatenando cargo y descripción."""
    return _normalizar_texto(f"{vacante['cargo']} {vacante['texto_vacante']}")


def _contenedor(registros: list[Registro]) -> Registro:
    return {"version_esquema": VERSION_ESQUEMA, "registros": registros}


def _clave_vacante(registro: Registro) -> tuple[str, int]:
    return registro["vacante_id"], registro["version_vacante"]


class RecomendadorTfidf:
    """Ajusta un catálogo una sola vez y atiende solicitudes versionadas."""

    def __init__(self, vacantes: list[Registro]) -> None:
        validar_vacantes(_contenedor(vacantes))
        self._catalogo = sorted(deepcopy(vacantes), key=_clave_vacante)
        self._indice = {_clave_vacante(vacante): fila for fila, vacante in enumerate(self._catalogo)}
        self._vectorizador = TfidfVectorizer(**CONFIGURACION_TFIDF)
        self._matriz = None
        if self._catalogo:
            try:
                self._matriz = self._vectorizador.fit_transform(
                    texto_para_vacante(vacante) for vacante in self._catalogo
                )
            except ValueError as error:
                raise ErrorValidacion(
                    "vocabulario_vacio", "vacantes.json", "El catálogo no contiene términos vectorizables."
                ) from error

    def _similitudes(self, perfil: Registro, filas: list[int]) -> dict[int, float]:
        if self._matriz is None or not filas:
            return {}
        consulta = self._vectorizador.transform([texto_para_perfil(perfil)])
        # Con norma L2, el coseno es el producto escalar. Las celdas ausentes valen cero.
        producto = (self._matriz[filas] @ consulta.T).tocoo()
        return {
            int(posicion): max(0.0, min(1.0, float(puntaje)))
            for posicion, puntaje in zip(producto.row, producto.data, strict=True)
        }

    def recomendar(
        self,
        perfil: Registro,
        solicitud: Registro,
        *,
        ejecucion_id: str | None = None,
        fecha_ejecucion: datetime | None = None,
    ) -> Registro:
        """Devuelve una ejecución TF-IDF para el perfil y la solicitud indicados."""
        validar_perfiles(_contenedor([perfil]))
        validar_solicitudes(_contenedor([solicitud]))
        if solicitud["metodo"] != "tfidf":
            raise ErrorValidacion("metodo_incompatible", "solicitud.metodo", "Se esperaba el método tfidf.")
        if solicitud["aplicar_filtros_excluyentes"]:
            raise ErrorValidacion(
                "filtros_no_soportados", "solicitud.aplicar_filtros_excluyentes", "TF-IDF admite el valor false."
            )
        clave_perfil = solicitud["perfil_id"], solicitud["version_perfil"]
        if clave_perfil != (perfil["perfil_id"], perfil["version_perfil"]):
            raise ErrorValidacion("referencia_inexistente", "solicitud.perfil_id", f"Se esperaba el perfil {clave_perfil}.")

        fecha = fecha_ejecucion if fecha_ejecucion is not None else datetime.now(UTC)
        if fecha.utcoffset() is None:
            raise ErrorValidacion("fecha_invalida", "fecha_ejecucion", "Se necesita una zona horaria.")
        candidatas = [_clave_vacante(candidata) for candidata in solicitud["vacantes_candidatas"]]
        filas = []
        for posicion, clave in enumerate(candidatas):
            fila = self._indice.get(clave)
            if fila is None:
                raise ErrorValidacion(
                    "referencia_inexistente", f"solicitud.vacantes_candidatas[{posicion}]", f"No existe la vacante {clave}."
                )
            filas.append(fila)

        puntajes = self._similitudes(perfil, filas)
        orden = sorted(
            range(len(candidatas)),
            key=lambda indice: (-puntajes.get(indice, 0.0), *candidatas[indice]),
        )
        resultados = []
        for posicion, indice in enumerate(orden[:solicitud["limite"]], start=1):
            vacante_id, version = candidatas[indice]
            resultados.append(ResultadoRankingDTO(
                vacante_id=vacante_id,
                version_vacante=version,
                posicion=posicion,
                puntaje_similitud=puntajes.get(indice, 0.0),
                comprobaciones_requisitos=comprobar_requisitos(perfil, self._catalogo[filas[indice]]),
            ))

        ranking = RankingDTO(
            ejecucion_id=ejecucion_id if ejecucion_id is not None else f"ejecucion_{uuid4().hex}",
            solicitud_id=solicitud["solicitud_id"],
            perfil_id=perfil["perfil_id"],
            version_perfil=perfil["version_perfil"],
            metodo=MetodoRecomendacion.TFIDF,
            version_modelo=VERSION_MODELO,
            version_politica=VERSION_POLITICA,
            fecha_ejecucion=fecha,
            vacantes_candidatas=[
                VacanteRefDTO(vacante_id=identificador, version_vacante=version)
                for identificador, version in candidatas
            ],
            resultados=resultados,
        )
        return ranking.model_dump(mode="json")

    def generar_rankings(
        self,
        perfiles: list[Registro],
        solicitudes: list[Registro],
        *,
        fecha_ejecucion: datetime | None = None,
    ) -> list[Registro]:
        """Procesa las solicitudes TF-IDF en su orden original con el catálogo ajustado."""
        validar_perfiles(_contenedor(perfiles))
        validar_solicitudes(_contenedor(solicitudes))
        perfiles_por_clave = {(perfil["perfil_id"], perfil["version_perfil"]): perfil for perfil in perfiles}
        fecha = fecha_ejecucion if fecha_ejecucion is not None else datetime.now(UTC)
        rankings = []
        for indice, solicitud in enumerate(solicitudes):
            if solicitud["metodo"] != "tfidf":
                continue
            clave = solicitud["perfil_id"], solicitud["version_perfil"]
            perfil = perfiles_por_clave.get(clave)
            if perfil is None:
                raise ErrorValidacion(
                    "referencia_inexistente", f"solicitudes[{indice}].perfil_id", f"No existe el perfil {clave}."
                )
            rankings.append(self.recomendar(perfil, solicitud, fecha_ejecucion=fecha))
        return rankings


def exportar_rankings_tfidf(
    ruta: str | Path,
    rankings: list[Registro],
    solicitudes: list[Registro],
) -> Path:
    """Valida el lote y escribe JSON UTF-8 mediante reemplazo en el mismo directorio."""
    lote = _contenedor(rankings)
    validar_rankings(lote)
    validar_solicitudes(_contenedor(solicitudes))
    validar_referencias_rankings(rankings, solicitudes)
    if any(ranking["metodo"] != "tfidf" for ranking in rankings):
        raise ErrorValidacion("metodo_incompatible", "$.registros", "La exportación solo admite TF-IDF.")

    contenido = json.dumps(lote, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    archivo = NamedTemporaryFile(
        dir=destino.parent, mode="w", encoding="utf-8", newline="\n", suffix=".tmp", delete=False
    )
    temporal = Path(archivo.name)
    try:
        with archivo:
            archivo.write(contenido)
        temporal.replace(destino)
    finally:
        temporal.unlink(missing_ok=True)
    return destino
