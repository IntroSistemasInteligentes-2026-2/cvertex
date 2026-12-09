"""Codificación E5, similitud de pares y ranking de recomendaciones semánticas."""

from app.domain.similitud_semantica_dto import CodificadorConLongitudes, SimilitudPar

from app.domain.configuracion_semantica import ConfiguracionSemantica, CONFIGURACION_E5, Vectores, CacheCatalogo, Codificador

import json
from collections.abc import Sequence
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

import numpy as np

from app.domain.contratos_lote import (
    VERSION_ESQUEMA,
    Registro,
    validar_perfiles,
    validar_rankings,
    validar_solicitudes,
    validar_vacantes,
)
from app.exceptions.recomendacion import ErrorValidacion
from app.service.recomendacion.referencias_lote import validar_referencias_rankings
from app.service.recomendacion.requisitos_lote import VERSION_POLITICA, comprobar_requisitos
from app.service.recomendacion.tfidf_lote import texto_para_perfil, texto_para_vacante

SALIDAS_SEMANTICAS = {
    "embeddings": "rankings_semanticos.json",
    "embeddings_con_requisitos": "rankings_con_requisitos.json",
}


class CodificadorE5:
    """Carga la revisión aprobada de la caché local con PyTorch CPU."""

    configuracion = CONFIGURACION_E5

    def __init__(self, ruta_cache: str | Path) -> None:
        import torch
        from sentence_transformers import SentenceTransformer

        config = self.configuracion
        torch.set_num_threads(config.hilos)
        self._modelo = SentenceTransformer(
            config.modelo,
            revision=config.revision,
            cache_folder=str(ruta_cache),
            device=config.dispositivo,
            local_files_only=True,
            model_kwargs={"dtype": torch.float32, "use_safetensors": True},
        )
        self._modelo.max_seq_length = config.maximo_tokens

    def codificar(self, textos: Sequence[str]) -> Vectores:
        return self._modelo.encode(
            list(textos),
            batch_size=self.configuracion.lote,
            convert_to_numpy=True,
            precision=self.configuracion.precision,
            normalize_embeddings=False,
            show_progress_bar=False,
        )

    def longitudes_tokens(self, textos: Sequence[str]) -> list[int]:
        """Cuenta tokens con prefijo y tokens especiales antes de truncar."""
        entradas = self._modelo.tokenizer(
            list(textos), padding=False, truncation=False, add_special_tokens=True, verbose=False,
        )
        return [len(ids) for ids in entradas["input_ids"]]


def preparar_consulta(perfil: Registro, config: ConfiguracionSemantica = CONFIGURACION_E5) -> str:
    return config.prefijo_perfil + texto_para_perfil(perfil)


def preparar_documento(vacante: Registro, config: ConfiguracionSemantica = CONFIGURACION_E5) -> str:
    return config.prefijo_vacante + texto_para_vacante(vacante)


def _lote(registros: list[Registro]) -> Registro:
    return {"version_esquema": VERSION_ESQUEMA, "registros": registros}


def _vacante(registro: Registro) -> tuple[str, int]:
    return registro["vacante_id"], registro["version_vacante"]


def _perfil(registro: Registro) -> tuple[str, int]:
    return registro["perfil_id"], registro["version_perfil"]


def huella_catalogo(vacantes: list[Registro]) -> str:
    """Calcula SHA-256 sobre JSON canónico de los registros completos y versionados."""
    canonico = json.dumps(
        _lote(sorted(vacantes, key=_vacante)), ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    )
    return sha256(canonico.encode("utf-8")).hexdigest()


def _normalizar(vectores: Vectores, cantidad: int, dimension: int) -> Vectores:
    matriz = np.asarray(vectores, dtype=np.float32)
    if matriz.shape != (cantidad, dimension):
        raise ErrorValidacion(
            "forma_embedding_invalida", "embeddings",
            f"Se esperaba {(cantidad, dimension)} y se obtuvo {matriz.shape}.",
        )
    if not np.isfinite(matriz).all():
        raise ErrorValidacion("embedding_invalido", "embeddings", "Los vectores deben tener valores finitos.")
    normas = np.linalg.norm(matriz, axis=1, keepdims=True)
    if not np.isfinite(normas).all() or np.any(normas == 0):
        raise ErrorValidacion("norma_embedding_invalida", "embeddings", "Se requiere una norma L2 positiva y finita.")
    resultado = matriz / normas
    resultado.setflags(write=False)
    return resultado


def _cosenos(documentos: Vectores, consulta: Vectores) -> Vectores:
    return np.clip(documentos @ consulta, -1, 1)


def comparar_par(codificador: CodificadorConLongitudes, perfil: Registro, oferta: Registro) -> SimilitudPar:
    """Compara dos textos preparados con E5 sin crear ni consultar un índice."""
    config = codificador.configuracion
    textos = (preparar_consulta(perfil, config), preparar_documento(oferta, config))
    tokens_perfil, tokens_oferta = codificador.longitudes_tokens(textos)
    vectores = _normalizar(codificador.codificar(textos), len(textos), config.dimension)
    puntaje = float(_cosenos(vectores[1:], vectores[0])[0])
    return SimilitudPar(config, puntaje, tokens_perfil, tokens_oferta)


def _orden_coseno(resultado: Registro) -> tuple[float, str, int]:
    return -resultado["puntaje_similitud"], *_vacante(resultado)


def _orden_requisitos(resultado: Registro) -> tuple[int, float, str, int]:
    incumplimientos = sum(c["estado"] == "no_cumple" for c in resultado["comprobaciones_requisitos"])
    return incumplimientos, *_orden_coseno(resultado)


class RecomendadorSemantico:
    """Reutiliza vectores normalizados para las dos políticas de orden."""

    def __init__(
        self,
        vacantes: list[Registro],
        codificador: Codificador,
        *,
        cache: CacheCatalogo | None = None,
    ) -> None:
        validar_vacantes(_lote(vacantes))
        self._codificador = codificador
        self.configuracion = codificador.configuracion
        self._catalogo = sorted(deepcopy(vacantes), key=_vacante)
        self._filas = {_vacante(vacante): fila for fila, vacante in enumerate(self._catalogo)}
        self.huella = huella_catalogo(self._catalogo)
        self._vectores_perfil: dict[tuple[str, int, str], Vectores] = {}
        cache = cache if cache is not None else {}
        clave = (self.configuracion, self.huella)
        if clave not in cache:
            textos = [preparar_documento(v, self.configuracion) for v in self._catalogo]
            vectores = codificador.codificar(textos) if textos else np.empty((0, self.configuracion.dimension))
            cache[clave] = _normalizar(vectores, len(textos), self.configuracion.dimension)
        self._vectores_vacantes = cache[clave]

    def _vector_perfil(self, perfil: Registro) -> Vectores:
        texto = preparar_consulta(perfil, self.configuracion)
        clave = (*_perfil(perfil), texto)
        if clave not in self._vectores_perfil:
            vectores = self._codificador.codificar([texto])
            self._vectores_perfil[clave] = _normalizar(vectores, 1, self.configuracion.dimension)[0]
        return self._vectores_perfil[clave]

    def _recomendar(self, perfil: Registro, solicitud: Registro, fecha: datetime) -> Registro:
        if solicitud["aplicar_filtros_excluyentes"]:
            raise ErrorValidacion(
                "filtros_no_soportados", "solicitud.aplicar_filtros_excluyentes", "Se esperaba el valor false."
            )
        candidatas = []
        filas = []
        for indice, candidata in enumerate(solicitud["vacantes_candidatas"]):
            clave = _vacante(candidata)
            if clave not in self._filas:
                raise ErrorValidacion(
                    "referencia_inexistente", f"solicitud.vacantes_candidatas[{indice}]", f"No existe la vacante {clave}."
                )
            candidatas.append({"vacante_id": clave[0], "version_vacante": clave[1]})
            filas.append(self._filas[clave])

        resultados = []
        if filas:
            puntajes = _cosenos(self._vectores_vacantes[filas], self._vector_perfil(perfil))
            resultados = [
                {
                    **candidata,
                    "puntaje_similitud": float(puntaje),
                    "comprobaciones_requisitos": comprobar_requisitos(perfil, self._catalogo[fila]),
                }
                for candidata, fila, puntaje in zip(candidatas, filas, puntajes, strict=True)
            ]
            ordenar = _orden_requisitos if solicitud["metodo"] == "embeddings_con_requisitos" else _orden_coseno
            resultados.sort(key=ordenar)
            resultados = resultados[:solicitud["limite"]]
            for posicion, resultado in enumerate(resultados, start=1):
                resultado["posicion"] = posicion

        return {
            "ejecucion_id": f"ejecucion_{uuid4().hex}",
            "solicitud_id": solicitud["solicitud_id"],
            "perfil_id": perfil["perfil_id"],
            "version_perfil": perfil["version_perfil"],
            "metodo": solicitud["metodo"],
            "version_modelo": self.configuracion.version_modelo,
            "version_politica": VERSION_POLITICA,
            "fecha_ejecucion": fecha.isoformat(),
            "vacantes_candidatas": candidatas,
            "resultados": resultados,
        }

    def generar_rankings(
        self,
        perfiles: list[Registro],
        solicitudes: list[Registro],
        *,
        fecha_ejecucion: datetime | None = None,
    ) -> list[Registro]:
        """Resuelve las referencias de las solicitudes de embeddings del lote."""
        validar_perfiles(_lote(perfiles))
        validar_solicitudes(_lote(solicitudes))
        por_clave = {_perfil(perfil): perfil for perfil in perfiles}
        fecha = fecha_ejecucion if fecha_ejecucion is not None else datetime.now(UTC)
        if fecha.utcoffset() is None:
            raise ErrorValidacion("fecha_invalida", "fecha_ejecucion", "Se necesita una zona horaria.")

        rankings = []
        for indice, solicitud in enumerate(solicitudes):
            if solicitud["metodo"] not in SALIDAS_SEMANTICAS:
                continue
            clave = _perfil(solicitud)
            if clave not in por_clave:
                raise ErrorValidacion(
                    "referencia_inexistente", f"solicitudes[{indice}].perfil_id", f"No existe el perfil {clave}."
                )
            rankings.append(self._recomendar(por_clave[clave], solicitud, fecha))
        return rankings


def exportar_rankings_semanticos(
    directorio: str | Path, rankings: list[Registro], solicitudes: list[Registro]
) -> dict[str, Path]:
    """Valida estructura y referencias antes de escribir un JSON por método."""
    validar_rankings(_lote(rankings))
    validar_solicitudes(_lote(solicitudes))
    validar_referencias_rankings(rankings, solicitudes)
    if any(ranking["metodo"] not in SALIDAS_SEMANTICAS for ranking in rankings):
        raise ErrorValidacion("metodo_incompatible", "$.registros", "Se esperaban rankings de embeddings.")

    archivos = {}
    for metodo, nombre in SALIDAS_SEMANTICAS.items():
        lote = _lote([ranking for ranking in rankings if ranking["metodo"] == metodo])
        archivos[metodo] = (Path(directorio) / nombre, json.dumps(lote, ensure_ascii=False, indent=2, allow_nan=False))

    Path(directorio).mkdir(parents=True, exist_ok=True)
    for ruta, contenido in archivos.values():
        archivo = NamedTemporaryFile(
            dir=ruta.parent, mode="w", encoding="utf-8", newline="\n", suffix=".tmp", delete=False
        )
        temporal = Path(archivo.name)
        try:
            with archivo:
                archivo.write(contenido + "\n")
            temporal.replace(ruta)
        finally:
            temporal.unlink(missing_ok=True)
    return {metodo: ruta for metodo, (ruta, _) in archivos.items()}
